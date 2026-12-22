import logging
import smtplib
from email.message import EmailMessage
from typing import Dict

from app.core.config import settings

logger = logging.getLogger(__name__)

SMTP_PROVIDER_PRESETS: Dict[str, Dict[str, object]] = {
    "gmail": {"host": "smtp.gmail.com", "port": 587, "tls": True, "ssl": False},
    "yahoo": {"host": "smtp.mail.yahoo.com", "port": 587, "tls": True, "ssl": False},
    "outlook": {"host": "smtp.office365.com", "port": 587, "tls": True, "ssl": False},
    "icloud": {"host": "smtp.mail.me.com", "port": 587, "tls": True, "ssl": False},
    "zoho": {"host": "smtp.zoho.in", "port": 587, "tls": True, "ssl": False},
}


def send_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    """
    Send an email via SMTP in production, or log a mock email in dev/test modes.
    """
    if settings.ENVIRONMENT.lower() != "production":
        logger.info(
            "[MOCK EMAIL] To: %s | Subject: %s | Body: %s",
            to_email,
            subject,
            text_body,
        )
        return True

    if not settings.SMTP_HOST:
        logger.warning(
            "SMTP_HOST is not configured in production; cannot send email to %s.",
            to_email,
        )
        return False

    from_email = settings.EMAILS_FROM_EMAIL or settings.SMTP_USER or "noreply@arthsaarthi.local"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.EMAILS_FROM_NAME} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if settings.SMTP_SSL:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_TLS:
                    server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send email to %s: %s", to_email, exc, exc_info=True)
        return False


def send_password_reset_email(*, email_to: str, token: str) -> bool:
    base_url = settings.FRONTEND_URL.rstrip("/")
    reset_link = f"{base_url}/#/reset-password?token={token}"
    subject = f"{settings.EMAILS_FROM_NAME} - Password Reset Request"
    text_body = (
        f"You requested a password reset for your {settings.EMAILS_FROM_NAME} account.\n\n"
        f"Reset link (valid for {settings.PASSWORD_RESET_TOKEN_EXPIRE_HOURS} hour): {reset_link}\n\n"
        "If you did not request this, you can safely ignore this email."
    )
    html_body = (
        f"<p>You requested a password reset for your {settings.EMAILS_FROM_NAME} account.</p>"
        f'<p><a href="{reset_link}">Click here to reset your password</a> '
        f"(valid for {settings.PASSWORD_RESET_TOKEN_EXPIRE_HOURS} hour).</p>"
        "<p>If you did not request this, you can safely ignore this email.</p>"
    )
    return send_email(
        to_email=email_to,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )


def send_email_change_verification(*, email_to: str, token: str) -> bool:
    base_url = settings.FRONTEND_URL.rstrip("/")
    verify_link = f"{base_url}/#/verify-email-change?token={token}"
    subject = f"{settings.EMAILS_FROM_NAME} - Verify Your New Login Email"
    text_body = (
        f"You requested to change your {settings.EMAILS_FROM_NAME} login email to {email_to}.\n\n"
        f"Verification link (valid for {settings.EMAIL_CHANGE_TOKEN_EXPIRE_HOURS} hour): {verify_link}\n\n"
        "Your existing login email remains active until you verify this link."
    )
    html_body = (
        f"<p>You requested to change your {settings.EMAILS_FROM_NAME} login email to <strong>{email_to}</strong>.</p>"
        f'<p><a href="{verify_link}">Click here to verify your new email</a> '
        f"(valid for {settings.EMAIL_CHANGE_TOKEN_EXPIRE_HOURS} hour).</p>"
        "<p>Your existing login email remains active until you verify this link.</p>"
    )
    return send_email(
        to_email=email_to,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
