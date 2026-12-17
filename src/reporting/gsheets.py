"""
src/reporting/gsheets.py
──────────────────────
Push cleaned enriched ETL output directly to a Google Sheet for live watchlist tracking
"""

import logging

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from src.core.config import PipelineConfig

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
GSHEET = "application/vnd.google-apps.spreadsheet"


def publish(
    config: PipelineConfig,
    xlsx,
    creds_path,
    file_id=None,
    name="Crypto Portfolio Dashboard",
    folder_id=None,
    share_with=None,
):
    if not xlsx.exists():
        log.error("%s.xlsx not found at: '%s'", xlsx.name, xlsx)
        raise FileExistsError(f"{xlsx} does not exists")

    if not creds_path.exists():
        log.error("Service account not found at: '%s'", creds_path)
        raise FileExistsError(f"{creds_path} does not exists")

    creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    media = MediaFileUpload(xlsx, mimetype=XLSX, resumable=True)

    STATE = config.gsheets.sheet_id
    file_id = (
        file_id or STATE if STATE != "" else None
    )  # STATE.read_text().strip() if STATE.exists() else None)
    if file_id:  # overwrite existing Sheet in place
        drive.files().update(
            fileId=file_id, media_body=media, supportsAllDrives=True
        ).execute()
    else:  # first run: create + convert
        meta = {"name": name, "mimeType": GSHEET}
        if folder_id:
            meta["parents"] = [folder_id]  # type: ignore
        file_id = (
            drive.files()
            .create(body=meta, media_body=media, fields="id", supportsAllDrives=True)
            .execute()["id"]
        )
        STATE = file_id  # STATE.write_text(file_id)

    for email in share_with or []:  # optional: give people read access
        drive.permissions().create(
            fileId=file_id,
            supportsAllDrives=True,
            body={"type": "user", "role": "reader", "emailAddress": email},
        ).execute()
    return f"https://docs.google.com/spreadsheets/d/{file_id}/edit"
