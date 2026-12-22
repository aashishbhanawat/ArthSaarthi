import logging

from app.core.key_manager import key_manager
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.email_connection import EmailConnection
from app.services.inbound_email.imap_poller import sync_email_connection

logger = logging.getLogger(__name__)


async def run_inbound_email_sync_job() -> None:
    """APScheduler job: polls all active EmailConnections incrementally."""
    if settings.DEPLOYMENT_MODE == "desktop" and not key_manager.is_key_loaded:
        logger.debug("Skipping inbound email sync: KeyManager not unlocked yet.")
        return

    db = SessionLocal()
    try:
        connections = (
            db.query(EmailConnection)
            .filter(EmailConnection.is_active.is_(True))
            .all()
        )
        for conn in connections:
            try:
                sync_email_connection(db, conn)
            except Exception as exc:
                logger.warning(
                    "Scheduled inbound email sync failed for connection %s: %s",
                    conn.id,
                    type(exc).__name__,
                )
    finally:
        db.close()
