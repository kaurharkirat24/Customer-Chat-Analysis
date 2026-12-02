"""One-time Gmail OAuth setup: opens a browser consent flow and writes token.json.

Usage (from the backend/ folder):
    python -m scripts.setup_gmail_auth

Paths come from GMAIL_CREDENTIALS_PATH / GMAIL_TOKEN_PATH (see app/core/config.py).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from app.core.config import settings
from services.gmail_service import SCOPES


def main() -> None:
    credentials_path = settings.gmail_credentials_path
    token_path = settings.gmail_token_path

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not credentials_path.exists():
                print(f"ERROR: OAuth client file not found at {credentials_path}")
                print("Download it from Google Cloud Console (OAuth client, Desktop app).")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
            creds = flow.run_local_server(port=0)

        token_path.write_text(creds.to_json(), encoding="utf-8")

    print(f"Success: Gmail token written to {token_path}")


if __name__ == "__main__":
    main()
