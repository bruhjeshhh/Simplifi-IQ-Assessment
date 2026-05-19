"""
Google Sheets Logger (BONUS)
Appends each processed lead to a Google Sheet for live tracking.
Requires: GOOGLE_SERVICE_ACCOUNT_JSON env var (JSON string of service account credentials)
          SHEETS_ID env var (the spreadsheet ID from the URL)
"""

import os
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def log_to_sheets(lead: dict, pipeline_result: dict):
    """Append lead data to Google Sheet. Skips gracefully if not configured."""
    sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    sheet_id = os.environ.get("SHEETS_ID")

    if not sa_json or not sheet_id:
        raise RuntimeError(
            "Google Sheets not configured. Set GOOGLE_SERVICE_ACCOUNT_JSON and SHEETS_ID."
        )

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError:
        raise RuntimeError(
            "google-auth and google-api-python-client not installed. "
            "Run: pip install google-auth google-auth-httplib2 google-api-python-client"
        )

    sa_info = json.loads(sa_json)
    creds = Credentials.from_service_account_info(
        sa_info,
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    service = build("sheets", "v4", credentials=creds, cache_discovery=False)

    stages = pipeline_result.get("stages", {})
    row = [
        lead["name"],
        lead["email"],
        lead["company"],
        lead.get("website", ""),
        lead.get("industry", ""),
        lead.get("role", ""),
        datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        stages.get("enrichment", ""),
        stages.get("pdf_generation", ""),
        stages.get("email", ""),
        pipeline_result.get("drive_url", ""),
    ]

    # Ensure header row exists
    header = [
        "Name", "Email", "Company", "Website", "Industry", "Role",
        "Timestamp", "Enrichment", "PDF", "Email Sent", "Drive URL",
    ]

    sheet = service.spreadsheets()

    # Check if sheet is empty; add header if needed
    existing = sheet.values().get(
        spreadsheetId=sheet_id, range="Sheet1!A1:K1"
    ).execute()
    if not existing.get("values"):
        sheet.values().append(
            spreadsheetId=sheet_id,
            range="Sheet1!A1",
            valueInputOption="RAW",
            body={"values": [header]},
        ).execute()

    sheet.values().append(
        spreadsheetId=sheet_id,
        range="Sheet1!A:K",
        valueInputOption="RAW",
        body={"values": [row]},
    ).execute()

    logger.info(f"Logged lead to Google Sheets: {lead['company']}")
