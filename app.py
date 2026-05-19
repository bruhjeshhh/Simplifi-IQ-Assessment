"""
SimplifIQ Lead Automation System
Captures lead → enriches company data → generates PDF report → sends email
"""

import os
import json
import logging
from datetime import datetime, timezone
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

from utils.enrichment import enrich_company
from utils.pdf_generator import generate_report
from utils.email_sender import send_report_email, _email_configured, _dev_outbox_enabled
from utils.enrichment import _claude_client
from utils.sheets_logger import log_to_sheets
from utils.drive_uploader import upload_to_drive
from utils.validator import validate_lead

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

REPORTS_DIR = os.path.join(os.path.dirname(__file__), "reports")
os.makedirs(REPORTS_DIR, exist_ok=True)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/submit-lead", methods=["POST"])
def submit_lead():
    data = request.get_json(force=True)
    logger.info(f"Received lead submission: {data.get('company', 'unknown')}")

    errors = validate_lead(data)
    if errors:
        return jsonify({"success": False, "stage": "validation", "errors": errors}), 400

    lead = {
        "name": data["name"].strip(),
        "email": data["email"].strip().lower(),
        "company": data["company"].strip(),
        "website": data.get("website", "").strip(),
        "industry": data.get("industry", "").strip(),
        "role": data.get("role", "").strip(),
        "pain_points": data.get("pain_points", "").strip(),
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    pipeline_result = {
        "lead": lead["company"],
        "stages": {},
    }

    try:
        logger.info("Enriching company data...")
        enriched = enrich_company(lead)
        source = enriched.get("enrichment_source", "unknown")
        pipeline_result["stages"]["enrichment"] = f"success ({source})"
        pipeline_result["enrichment_source"] = source
    except Exception as e:
        logger.warning(f"Enrichment partial failure: {e}")
        enriched = {}
        pipeline_result["stages"]["enrichment"] = f"partial: {str(e)[:80]}"

    try:
        logger.info("Generating PDF report...")
        pdf_path = generate_report(lead, enriched, REPORTS_DIR)
        pipeline_result["stages"]["pdf_generation"] = "success"
        pipeline_result["pdf_path"] = pdf_path
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        return jsonify({
            "success": False,
            "stage": "pdf_generation",
            "error": str(e),
            "pipeline": pipeline_result,
        }), 500

    email_ok = False
    try:
        logger.info(f"Sending email to {lead['email']}...")
        outbox_path = send_report_email(lead, pdf_path)
        if outbox_path:
            pipeline_result["stages"]["email"] = "success (dev outbox)"
            pipeline_result["outbox_path"] = outbox_path
        else:
            pipeline_result["stages"]["email"] = "success"
        email_ok = True
    except Exception as e:
        logger.error(f"Email failed: {e}")
        pipeline_result["stages"]["email"] = f"failed: {str(e)[:120]}"

    try:
        log_to_sheets(lead, pipeline_result)
        pipeline_result["stages"]["sheets_log"] = "success"
    except Exception as e:
        logger.warning(f"Sheets logging skipped: {e}")
        pipeline_result["stages"]["sheets_log"] = f"skipped: {str(e)[:80]}"

    try:
        drive_url = upload_to_drive(pdf_path, lead["company"])
        pipeline_result["stages"]["drive_upload"] = "success"
        pipeline_result["drive_url"] = drive_url
    except Exception as e:
        logger.warning(f"Drive upload skipped: {e}")
        pipeline_result["stages"]["drive_upload"] = f"skipped: {str(e)[:80]}"

    logger.info(f"Pipeline complete for {lead['company']}: {pipeline_result['stages']}")
    return jsonify({
        "success": email_ok,
        "pipeline": pipeline_result,
    })


@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "config": {
            "anthropic": bool(_claude_client()),
            "email_sendgrid": bool(os.environ.get("SENDGRID_API_KEY", "").strip()),
            "email_smtp": _email_configured() and not os.environ.get("SENDGRID_API_KEY", "").strip(),
            "email_dev_outbox": _dev_outbox_enabled() and not _email_configured(),
            "google_sheets": bool(os.environ.get("SHEETS_ID") and os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")),
            "google_drive": bool(os.environ.get("DRIVE_FOLDER_ID") and os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")),
        },
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true", port=port)
