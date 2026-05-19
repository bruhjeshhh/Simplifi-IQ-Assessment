"""
Google Drive Uploader (BONUS)
Saves a copy of each generated PDF to a designated Google Drive folder.
Requires: GOOGLE_SERVICE_ACCOUNT_JSON env var
          DRIVE_FOLDER_ID env var (the folder ID from the Drive URL)
"""

import os
import json
import logging

logger = logging.getLogger(__name__)


def upload_to_drive(pdf_path: str, company_name: str) -> str:
    """Upload PDF to Google Drive. Returns the shareable file URL."""
    sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    folder_id = os.environ.get("DRIVE_FOLDER_ID")

    if not sa_json or not folder_id:
        raise RuntimeError(
            "Google Drive not configured. Set GOOGLE_SERVICE_ACCOUNT_JSON and DRIVE_FOLDER_ID."
        )

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        raise RuntimeError(
            "google-api-python-client not installed. "
            "Run: pip install google-auth google-auth-httplib2 google-api-python-client"
        )

    sa_info = json.loads(sa_json)
    creds = Credentials.from_service_account_info(
        sa_info,
        scopes=["https://www.googleapis.com/auth/drive.file"],
    )
    service = build("drive", "v3", credentials=creds, cache_discovery=False)

    file_metadata = {
        "name": os.path.basename(pdf_path),
        "parents": [folder_id],
        "mimeType": "application/pdf",
    }
    media = MediaFileUpload(pdf_path, mimetype="application/pdf", resumable=False)
    file = service.files().create(
        body=file_metadata,
        media_body=media,
        fields="id,webViewLink",
    ).execute()

    link = file.get("webViewLink", "")
    logger.info(f"Uploaded to Drive: {link}")
    return link
