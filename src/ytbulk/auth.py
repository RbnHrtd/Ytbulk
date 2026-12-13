from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from . import config

SCOPES = ["https://www.googleapis.com/auth/youtube"]


def _save(creds: Credentials) -> None:
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config.TOKEN.touch(mode=0o600)
    config.TOKEN.write_text(creds.to_json())


def saved_credentials() -> Credentials | None:
    if not config.TOKEN.exists():
        return None
    creds = Credentials.from_authorized_user_file(str(config.TOKEN), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except RefreshError:
            return None
        _save(creds)
    return creds


def sign_in() -> Credentials:
    if creds := saved_credentials():
        return creds
    if not config.CLIENT_SECRET.exists():
        raise FileNotFoundError(f"Put your OAuth client file at {config.CLIENT_SECRET} (see README).")
    flow = InstalledAppFlow.from_client_secrets_file(str(config.CLIENT_SECRET), SCOPES)
    creds = flow.run_local_server(port=0, timeout_seconds=300)
    _save(creds)
    return creds
