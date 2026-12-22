import logging
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_credential

logger = logging.getLogger(__name__)

SMTP_PROVIDER_PRESETS: Dict[str, Dict[str, Any]] = {
    "gmail": {"host": "smtp.gmail.com", "port": 587, "tls": True, "ssl": False},
    "yahoo": {"host": "smtp.mail.yahoo.com", "port": 587, "tls": True, "ssl": False},
    "outlook": {"host": "smtp.office365.com", "port": 587, "tls": True, "ssl": False},
    "icloud": {"host": "smtp.mail.me.com", "port": 587, "tls": True, "ssl": False},
    "zoho": {"host": "smtp.zoho.in", "port": 587, "tls": True, "ssl": False},
}


def resolve_smtp_config(db: Optional[Session] = None) -> Optional[Dict[str, Any]]:
    """
    Resolve active SMTP configuration:
    1. Encrypted DB SmtpConfig row (configured from Admin UI)
    2. Fallback to environment settings (SMTP_HOST, etc.)
    """
    if db is not None:
        try:
            from app.models.auth_token import SmtpConfig

            db_cfg = db.query(SmtpConfig).first()
            if db_cfg and db_cfg.host:
                password = (
                    decrypt_credential(db_cfg.encrypted_password)
                    if db_cfg.encrypted_password
                    else None
                )
                return {
                    "provider": db_cfg.provider,
                    "host": db_cfg.host,
                    "port": db_cfg.port,
                    "username": db_cfg.username,
                    "password": password,
                    "use_tls": db_cfg.use_tls,
                    "use_ssl": db_cfg.use_ssl,
                    "from_email": db_cfg.from_email
                    or db_cfg.username
                    or "noreply@arthsaarthi.local",
                    "from_name": db_cfg.from_name or settings.EMAILS_FROM_NAME,
                    "frontend_url": db_cfg.frontend_url or settings.FRONTEND_URL,
                    "source": "database",
                }
        except Exception as exc:
            logger.warning("Could not load SmtpConfig from DB: %s", exc)

    if settings.SMTP_HOST:
        return {
            "provider": "env",
            "host": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
            "username": settings.SMTP_USER,
            "password": settings.SMTP_PASSWORD,
            "use_tls": settings.SMTP_TLS,
            "use_ssl": settings.SMTP_SSL,
            "from_email": settings.EMAILS_FROM_EMAIL
            or settings.SMTP_USER
            or "noreply@arthsaarthi.local",
            "from_name": settings.EMAILS_FROM_NAME,
            "frontend_url": settings.FRONTEND_URL,
            "source": "env",
        }
    return None


def _deliver_via_smtp(
    cfg: Dict[str, Any],
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> Tuple[bool, Optional[str]]:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{cfg['from_name']} <{cfg['from_email']}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if cfg["use_ssl"]:
            with smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=15) as server:
                if cfg.get("username") and cfg.get("password"):
                    server.login(cfg["username"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=15) as server:
                if cfg.get("use_tls"):
                    server.starttls()
                if cfg.get("username") and cfg.get("password"):
                    server.login(cfg["username"], cfg["password"])
                server.send_message(msg)
        return True, None
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed when sending to %s.", to_email)
        return False, "SMTP authentication failed. Check username and App Password."
    except smtplib.SMTPException as exc:
        logger.error("SMTP error when sending to %s: %s", to_email, type(exc).__name__)
        return False, "SMTP protocol error. Check host, port, and TLS/SSL settings."
    except OSError as exc:
        logger.error("SMTP network error when sending to %s: %s", to_email, type(exc).__name__)
        return False, "Could not connect to SMTP server. Check host and port."
    except Exception as exc:
        logger.error("Unexpected error sending email to %s: %s", to_email, type(exc).__name__)
        return False, "SMTP delivery failed. Check server logs for details."


def send_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    db: Optional[Session] = None,
) -> bool:
    """
    Send an email via configured SMTP (DB or env) in production,
    or log a mock email in dev/test modes when no DB SMTP config is saved.
    """
    cfg = resolve_smtp_config(db)
    if settings.ENVIRONMENT.lower() != "production" and (
        cfg is None or cfg.get("source") != "database"
    ):
        logger.info(
            "[MOCK EMAIL] Simulated email dispatch in non-production mode (body_len=%d).",
            len(text_body),
        )
        return True

    if not cfg:
        logger.warning(
            "SMTP is not configured in production; cannot send email to %s.",
            to_email,
        )
        return False

    ok, _ = _deliver_via_smtp(
        cfg,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
    return ok


def test_smtp_delivery(db: Session, *, to_email: str) -> Tuple[bool, str]:
    cfg = resolve_smtp_config(db)
    if not cfg:
        return False, "No SMTP configuration found. Save SMTP settings first."
    ok, err = _deliver_via_smtp(
        cfg,
        to_email=to_email,
        subject=f"{cfg['from_name']} - SMTP Test Email",
        html_body="<p>Your ArthSaarthi SMTP configuration is working correctly.</p>",
        text_body="Your ArthSaarthi SMTP configuration is working correctly.",
    )
    if ok:
        return True, f"Test email sent successfully to {to_email}."
    return False, err or "SMTP connection failed."


def send_password_reset_email(
    *, email_to: str, token: str, db: Optional[Session] = None
) -> bool:
    cfg = resolve_smtp_config(db)
    base_url = (cfg["frontend_url"] if cfg else settings.FRONTEND_URL).rstrip("/")
    from_name = cfg["from_name"] if cfg else settings.EMAILS_FROM_NAME
    reset_link = f"{base_url}/#/reset-password?token={token}"
    subject = f"{from_name} - Password Reset Request"
    text_body = (
        f"You requested a password reset for your {from_name} account.\n\n"
        f"Reset link (valid for {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes): {reset_link}\n\n"
        "If you did not request this, you can safely ignore this email."
    )
    html_body = (
        f"<p>You requested a password reset for your {from_name} account.</p>"
        f'<p><a href="{reset_link}">Click here to reset your password</a> '
        f"(valid for {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes).</p>"
        "<p>If you did not request this, you can safely ignore this email.</p>"
    )
    return send_email(
        to_email=email_to,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        db=db,
    )


def send_email_change_verification(
    *, email_to: str, token: str, db: Optional[Session] = None
) -> bool:
    cfg = resolve_smtp_config(db)
    base_url = (cfg["frontend_url"] if cfg else settings.FRONTEND_URL).rstrip("/")
    from_name = cfg["from_name"] if cfg else settings.EMAILS_FROM_NAME
    verify_link = f"{base_url}/#/verify-email-change?token={token}"
    subject = f"{from_name} - Verify Your New Login Email"
    text_body = (
        f"You requested to change your {from_name} login email to {email_to}.\n\n"
        f"Verification link (valid for {settings.EMAIL_CHANGE_TOKEN_EXPIRE_HOURS} hour): {verify_link}\n\n"
        "Your existing login email remains active until you verify this link."
    )
    html_body = (
        f"<p>You requested to change your {from_name} login email to <strong>{email_to}</strong>.</p>"
        f'<p><a href="{verify_link}">Click here to verify your new email</a> '
        f"(valid for {settings.EMAIL_CHANGE_TOKEN_EXPIRE_HOURS} hour).</p>"
        "<p>Your existing login email remains active until you verify this link.</p>"
    )
    return send_email(
        to_email=email_to,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        db=db,
    )
