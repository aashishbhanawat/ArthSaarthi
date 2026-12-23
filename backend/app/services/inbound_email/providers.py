import base64
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.schemas.email_connection import EmailProviderPreset

EMAIL_PROVIDER_PRESETS: List[EmailProviderPreset] = [
    EmailProviderPreset(
        provider="gmail",
        label="Gmail",
        imap_host="imap.gmail.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password", "oauth2"],
        recommended_auth_type="app_password",
        setup_url="https://myaccount.google.com/apppasswords",
        setup_url_label="Open Google App Passwords",
        steps=[
            "Enable 2-Step Verification on your Google Account if not already enabled.",
            "Click 'Open Google App Passwords', enter 'ArthSaarthi' as the app name, and copy the 16-character App Password.",
            "Ensure IMAP is enabled in Gmail Settings -> Forwarding and POP/IMAP.",
            "Optionally, switch Auth Type to OAuth2 and enter your own Google Cloud OAuth Client ID/Secret.",
        ],
    ),
    EmailProviderPreset(
        provider="yahoo",
        label="Yahoo Mail",
        imap_host="imap.mail.yahoo.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password", "oauth2"],
        recommended_auth_type="app_password",
        setup_url="https://login.yahoo.com/myaccount/security/",
        setup_url_label="Open Yahoo Account Security",
        warning=(
            "Yahoo may not show the 'Generate app password' option on some accounts "
            "or regions. If unavailable, switch Auth Type to OAuth2 (XOAUTH2) using a "
            "Yahoo Developer App (developer.yahoo.com/apps) with 'mail-r' scope, or "
            "use auto-forwarding to a Gmail/custom IMAP mailbox."
        ),
        steps=[
            "Enable 2-Step Verification in Yahoo Account Security.",
            "Under 'External connections' or 'App passwords', generate a password for ArthSaarthi.",
            "If App Passwords are unavailable, switch Auth Type to OAuth2 and enter your Yahoo Developer App Client ID, Client Secret, and Refresh Token.",
        ],
    ),
    EmailProviderPreset(
        provider="outlook",
        label="Outlook / Hotmail / Microsoft 365",
        imap_host="outlook.office365.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["oauth2"],
        recommended_auth_type="oauth2",
        setup_url="https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade",
        setup_url_label="Open Microsoft Entra App Registrations",
        warning=(
            "Microsoft deprecated basic IMAP password authentication for personal "
            "Outlook/Hotmail accounts. OAuth2 (XOAUTH2) with your own App Registration "
            "Client ID is required."
        ),
        steps=[
            "Create a free App Registration in Microsoft Entra (Azure Portal) with 'Personal Microsoft accounts' supported.",
            "Add a Redirect URI matching this app's callback URL and grant Microsoft Graph / IMAP.AccessAsUser.All permission.",
            "Enter your Client ID (and Client Secret if web app), then click 'Connect with Microsoft OAuth2'.",
        ],
    ),
    EmailProviderPreset(
        provider="icloud",
        label="iCloud Mail",
        imap_host="imap.mail.me.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        setup_url="https://account.apple.com/account/manage",
        setup_url_label="Open Apple Account Security",
        steps=[
            "Sign in to your Apple Account and ensure Two-Factor Authentication is enabled.",
            "Under Sign-In and Security -> App-Specific Passwords, generate a password for ArthSaarthi.",
            "Use your full @icloud.com / @me.com email address and the generated App-Specific Password.",
        ],
    ),
    EmailProviderPreset(
        provider="zoho",
        label="Zoho Mail (India / Global)",
        imap_host="imap.zoho.in",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        setup_url="https://accounts.zoho.in/home#security/app_password",
        setup_url_label="Open Zoho App Passwords",
        steps=[
            "Enable IMAP Access in Zoho Mail Settings -> Mail Accounts -> IMAP.",
            "Generate an App-Specific Password in Zoho Accounts -> Security -> App Passwords.",
            "If your Zoho account is hosted globally (.com instead of .in), change IMAP Host to imap.zoho.com.",
        ],
    ),
    EmailProviderPreset(
        provider="fastmail",
        label="Fastmail",
        imap_host="imap.fastmail.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        setup_url="https://app.fastmail.com/settings/security/devicekeys",
        setup_url_label="Open Fastmail App Passwords",
        steps=[
            "Open Fastmail Settings -> Privacy & Security -> Integrations -> New App Password.",
            "Select IMAP access and paste the generated password below.",
        ],
    ),
    EmailProviderPreset(
        provider="rediffmail",
        label="Rediffmail",
        imap_host="imap.rediffmail.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        steps=[
            "Ensure IMAP access is enabled in your Rediffmail Pro/account settings.",
            "Enter your Rediffmail address and password below.",
        ],
    ),
    EmailProviderPreset(
        provider="proton_bridge",
        label="Proton Mail Bridge (Local)",
        imap_host="127.0.0.1",
        imap_port=1143,
        use_ssl=False,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        setup_url="https://proton.me/mail/bridge",
        setup_url_label="Proton Mail Bridge Info",
        steps=[
            "Install and sign in to Proton Mail Bridge on the same host running ArthSaarthi.",
            "Copy the Bridge IMAP hostname, port (default 1143), and Bridge-generated password.",
        ],
    ),
    EmailProviderPreset(
        provider="forwarding",
        label="Privacy-First Auto-Forwarding Mailbox",
        imap_host="imap.gmail.com",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password", "oauth2"],
        recommended_auth_type="app_password",
        steps=[
            "Create a dedicated secondary email inbox (e.g., myname.arthsaarthi@gmail.com) strictly for statements and alerts.",
            "In your primary inbox, create auto-forward filters for bank alerts, credit card statements, CAMS/KFintech/MFCentral CAS, and broker contract notes.",
            "Connect only that dedicated secondary inbox here so ArthSaarthi never sees your personal emails.",
        ],
    ),
    EmailProviderPreset(
        provider="custom_imap",
        label="Custom IMAP Server",
        imap_host="",
        imap_port=993,
        use_ssl=True,
        supported_auth_types=["app_password"],
        recommended_auth_type="app_password",
        steps=[
            "Enter your mail server's IMAP host, port (usually 993 with SSL), username/email, and password.",
        ],
    ),
]

OAUTH_ENDPOINTS: Dict[str, Dict[str, str]] = {
    "gmail": {
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "scope": "https://mail.google.com/",
    },
    "yahoo": {
        "auth_url": "https://api.login.yahoo.com/oauth2/request_auth",
        "token_url": "https://api.login.yahoo.com/oauth2/get_token",
        "scope": "mail-r",
    },
    "outlook": {
        "auth_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "scope": "offline_access https://outlook.office.com/IMAP.AccessAsUser.All",
    },
}


def get_provider_preset(provider: str) -> Optional[EmailProviderPreset]:
    for preset in EMAIL_PROVIDER_PRESETS:
        if preset.provider == provider:
            return preset
    return None


def build_oauth_authorize_url(
    provider: str, client_id: str, redirect_uri: str, state: Optional[str] = None
) -> Tuple[str, str]:
    cfg = OAUTH_ENDPOINTS.get(provider)
    if not cfg:
        raise ValueError(f"OAuth2 is not supported for provider '{provider}'.")

    csrf_state = state or secrets.token_urlsafe(24)
    params: Dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": cfg["scope"],
        "state": csrf_state,
    }
    if provider == "gmail":
        params["access_type"] = "offline"
        params["prompt"] = "consent"
    return f"{cfg['auth_url']}?{urlencode(params)}", csrf_state


def exchange_oauth_code(
    provider: str,
    code: str,
    redirect_uri: str,
    client_id: str,
    client_secret: Optional[str] = None,
) -> Dict[str, Any]:
    cfg = OAUTH_ENDPOINTS.get(provider)
    if not cfg:
        raise ValueError(f"OAuth2 is not supported for provider '{provider}'.")

    data: Dict[str, str] = {
        "client_id": client_id,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if client_secret:
        data["client_secret"] = client_secret

    resp = httpx.post(cfg["token_url"], data=data, timeout=20.0)
    resp.raise_for_status()
    payload = resp.json()
    expires_in = int(payload.get("expires_in", 3600))
    payload["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    return payload


def refresh_oauth_access_token(
    provider: str,
    refresh_token: str,
    client_id: str,
    client_secret: Optional[str] = None,
) -> Dict[str, Any]:
    cfg = OAUTH_ENDPOINTS.get(provider)
    if not cfg:
        raise ValueError(f"OAuth2 is not supported for provider '{provider}'.")

    data: Dict[str, str] = {
        "client_id": client_id,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    if client_secret:
        data["client_secret"] = client_secret

    resp = httpx.post(cfg["token_url"], data=data, timeout=20.0)
    resp.raise_for_status()
    payload = resp.json()
    expires_in = int(payload.get("expires_in", 3600))
    payload["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    return payload


def build_xoauth2_sasl(email_address: str, access_token: str) -> bytes:
    """Build raw XOAUTH2 SASL response bytes for imaplib.IMAP4.authenticate."""
    auth_string = f"user={email_address}\x01auth=Bearer {access_token}\x01\x01"
    return auth_string.encode("utf-8")


def build_xoauth2_b64(email_address: str, access_token: str) -> str:
    return base64.b64encode(build_xoauth2_sasl(email_address, access_token)).decode("ascii")
