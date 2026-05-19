"""
Email Sender
Sends the generated PDF report to the prospect.
Supports SendGrid (preferred), SMTP fallback, and local dev outbox.
"""

import os
import re
import json
import shutil
import logging
import smtplib
import base64
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication

logger = logging.getLogger(__name__)

OUTBOX_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outbox")


def _html_body(lead: dict) -> str:
    name = lead["name"].split()[0]
    company = lead["company"]
    return f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: 'Segoe UI', Arial, sans-serif; background:#f4f7fb; margin:0; padding:0; }}
    .wrap {{ max-width:580px; margin:32px auto; background:#fff; border-radius:12px; overflow:hidden; box-shadow:0 2px 16px rgba(0,0,0,.08); }}
    .header {{ background:#0A1628; padding:32px 36px 24px; }}
    .header h1 {{ color:#00C2A8; font-size:22px; margin:0 0 4px; }}
    .header p {{ color:#A8C0D6; font-size:13px; margin:0; }}
    .body {{ padding:32px 36px; color:#2D3748; font-size:15px; line-height:1.7; }}
    .body h2 {{ color:#1E3A5F; font-size:17px; margin-top:0; }}
    .cta {{ display:block; margin:24px 0; background:#00C2A8; color:#fff; text-decoration:none;
            padding:13px 28px; border-radius:8px; font-weight:700; font-size:15px; text-align:center; }}
    .footer {{ background:#f4f7fb; padding:16px 36px; color:#6B7C93; font-size:12px; text-align:center; }}
    .bullet {{ margin:6px 0; padding-left:16px; }}
    .bullet::before {{ content:"▸  "; color:#00C2A8; font-weight:bold; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <h1>SimplifIQ</h1>
      <p>Your AI Intelligence Report is ready</p>
    </div>
    <div class="body">
      <h2>Hi {name},</h2>
      <p>
        Thank you for reaching out to SimplifIQ! We've prepared a personalized 
        <strong>AI &amp; Automation Intelligence Report</strong> for <strong>{company}</strong> — 
        tailored specifically to your industry, business model, and growth stage.
      </p>
      <p>Your report covers:</p>
      <p class="bullet">Company profile &amp; competitive landscape analysis</p>
      <p class="bullet">Key operational challenges we identified</p>
      <p class="bullet">Concrete AI automation opportunities with expected ROI</p>
      <p class="bullet">Recommended next steps to get started</p>
      <p>
        The full report is attached to this email as a PDF. We'd love to walk you 
        through the findings and discuss how SimplifIQ can help {company} automate 
        the workflows that matter most.
      </p>
      <a href="mailto:hello@simplifiq.ai?subject=Let's talk — {company} Report" class="cta">
        Schedule a Discovery Call →
      </a>
      <p style="font-size:13px; color:#6B7C93;">
        Questions? Just reply to this email and someone from our team will be in touch within one business day.
      </p>
    </div>
    <div class="footer">
      SimplifIQ · AI-Powered Business Automation · hello@simplifiq.ai<br>
      You're receiving this because you submitted a request via simplifiq.ai
    </div>
  </div>
</body>
</html>
"""


def _email_configured() -> bool:
    if os.environ.get("SENDGRID_API_KEY", "").strip():
        return True
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "").strip()
    return bool(user and password)


def _dev_outbox_enabled() -> bool:
    flag = os.environ.get("EMAIL_DEV_MODE", "auto").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    return not _email_configured()


def _send_dev_outbox(lead: dict, pdf_path: str) -> str:
    """Save email + PDF locally so the pipeline completes without SMTP/SendGrid."""
    os.makedirs(OUTBOX_DIR, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_email = re.sub(r"[^a-zA-Z0-9._-]", "_", lead["email"])
    folder = os.path.join(OUTBOX_DIR, f"{ts}_{safe_email}")
    os.makedirs(folder, exist_ok=True)

    shutil.copy2(pdf_path, os.path.join(folder, os.path.basename(pdf_path)))
    with open(os.path.join(folder, "message.html"), "w", encoding="utf-8") as f:
        f.write(_html_body(lead))

    meta = {
        "to": lead["email"],
        "name": lead["name"],
        "company": lead["company"],
        "subject": f"Your AI Automation Report — {lead['company']}",
        "pdf": os.path.basename(pdf_path),
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "note": "Dev outbox — set SENDGRID_API_KEY or SMTP_* to send real email.",
    }
    with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    logger.info(f"Dev outbox: saved delivery package to {folder}")
    return folder


def send_report_email(lead: dict, pdf_path: str) -> str | None:
    """
    Send the PDF report. Uses SendGrid if SENDGRID_API_KEY is set,
    otherwise SMTP, otherwise local dev outbox when enabled.
    Returns outbox path when using dev mode, else None.
    """
    if _dev_outbox_enabled() and not _email_configured():
        return _send_dev_outbox(lead, pdf_path)

    sg_key = os.environ.get("SENDGRID_API_KEY", "").strip()
    if sg_key:
        _send_sendgrid(lead, pdf_path, sg_key)
        return None
    _send_smtp(lead, pdf_path)
    return None


def _send_sendgrid(lead: dict, pdf_path: str, api_key: str):
    import urllib.request

    with open(pdf_path, "rb") as f:
        pdf_b64 = base64.b64encode(f.read()).decode()

    payload = {
        "personalizations": [{"to": [{"email": lead["email"], "name": lead["name"]}]}],
        "from": {
            "email": os.environ.get("FROM_EMAIL", "reports@simplifiq.ai"),
            "name": "SimplifIQ Intelligence",
        },
        "subject": f"Your AI Automation Report — {lead['company']}",
        "content": [
            {"type": "text/plain", "value": f"Hi {lead['name']},\n\nPlease find your SimplifIQ report attached.\n\nBest,\nSimplif IQ Team"},
            {"type": "text/html", "value": _html_body(lead)},
        ],
        "attachments": [{
            "content": pdf_b64,
            "type": "application/pdf",
            "filename": os.path.basename(pdf_path),
            "disposition": "attachment",
        }],
    }

    req = urllib.request.Request(
        "https://api.sendgrid.com/v3/mail/send",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        if resp.status not in (200, 202):
            raise RuntimeError(f"SendGrid returned {resp.status}")
    logger.info(f"Email sent via SendGrid to {lead['email']}")


def _send_smtp(lead: dict, pdf_path: str):
    host     = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port     = int(os.environ.get("SMTP_PORT", 587))
    user     = os.environ.get("SMTP_USER", "")
    password = os.environ.get("SMTP_PASS", "")
    from_email = os.environ.get("FROM_EMAIL", user)

    if not user or not password:
        raise RuntimeError(
            "Email not configured. Set SENDGRID_API_KEY or SMTP_USER / SMTP_PASS env vars."
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Your AI Automation Report — {lead['company']}"
    msg["From"]    = from_email
    msg["To"]      = lead["email"]

    msg.attach(MIMEText("Please find your SimplifIQ report attached.", "plain"))
    msg.attach(MIMEText(_html_body(lead), "html"))

    with open(pdf_path, "rb") as f:
        attachment = MIMEApplication(f.read(), _subtype="pdf")
    attachment.add_header(
        "Content-Disposition", "attachment",
        filename=os.path.basename(pdf_path),
    )
    msg.attach(attachment)

    with smtplib.SMTP(host, port) as server:
        server.starttls()
        server.login(user, password)
        server.sendmail(from_email, [lead["email"]], msg.as_string())
    logger.info(f"Email sent via SMTP to {lead['email']}")
