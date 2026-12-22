"""
System endpoints for desktop app operations like seeding status.
"""

import logging
import subprocess
import sys
import threading
from datetime import date
from enum import Enum
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models, schemas
from app.core.config import settings
from app.core.dependencies import get_current_admin_user, get_current_user
from app.db.session import get_db
from app.services.snapshot_service import take_daily_snapshots_for_all

logger = logging.getLogger(__name__)

router = APIRouter()

_optional_oauth2 = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False
)


def _require_admin_in_non_android(
    request: Request,
    db: Session = Depends(get_db),
    token: Optional[str] = Depends(_optional_oauth2),
) -> Optional[models.User]:
    """Requires admin JWT in server/desktop modes; allows local calls in single-user Android mode."""
    if settings.DEPLOYMENT_MODE == "android":
        return None
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = get_current_user(request=request, db=db, token=token)
    return get_current_admin_user(current_user=user)


class SeedingStatus(str, Enum):
    IDLE = "idle"
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    FAILED = "failed"
    NEEDS_SEEDING = "needs_seeding"


class SeedingStatusResponse(BaseModel):
    status: SeedingStatus
    progress: int = 0
    message: str = ""
    asset_count: int = 0
    error: Optional[str] = None


# Global state for seeding progress tracking
# In desktop mode, this is shared across requests
_seeding_state = {
    "status": SeedingStatus.IDLE,
    "progress": 0,
    "message": "",
    "error": None,
    "seeding_started": False,
}


# Minimum asset count to consider seeding complete
MIN_ASSETS_FOR_COMPLETE = 10000


def _run_seeding_subprocess():
    """Run seeding as a subprocess."""
    global _seeding_state

    try:
        _seeding_state["status"] = SeedingStatus.IN_PROGRESS
        _seeding_state["progress"] = 10
        _seeding_state["message"] = "Starting asset seeding..."

        logger.info("Starting background asset seeding subprocess...")

        # Run the seed-assets command
        result = subprocess.run(
            [sys.executable, "db", "seed-assets"],
            capture_output=True,
            text=True,
            cwd=None,  # Use current working directory
        )

        if result.returncode == 0:
            _seeding_state["status"] = SeedingStatus.COMPLETE
            _seeding_state["progress"] = 100
            _seeding_state["message"] = "Seeding complete!"
            logger.info("Asset seeding completed successfully.")
        else:
            _seeding_state["status"] = SeedingStatus.FAILED
            _seeding_state["error"] = "Seeding failed due to an internal error."
            _seeding_state["message"] = "Seeding failed"
            logger.error(f"Asset seeding failed: {result.stderr}")

    except Exception as e:
        logger.error(f"Seeding subprocess error: {e}", exc_info=True)
        _seeding_state["status"] = SeedingStatus.FAILED
        _seeding_state["error"] = "An internal error occurred during seeding."
        _seeding_state["message"] = "Seeding failed"


@router.get("/seeding-status", response_model=SeedingStatusResponse)
def get_seeding_status(db: Session = Depends(get_db)):
    """
    Get the current status of asset seeding.

    Used by desktop splash screen to determine if seeding is needed
    and to show progress.

    Returns:
        - NEEDS_SEEDING: No assets or very few assets in DB
        - IN_PROGRESS: Seeding is currently running
        - COMPLETE: Sufficient assets exist in DB
        - FAILED: Seeding failed (check error field)
    """
    global _seeding_state

    # If seeding is in progress, return current progress with live asset count
    if _seeding_state["status"] == SeedingStatus.IN_PROGRESS:
        try:
            asset_count = db.query(models.Asset).count()
        except Exception:
            asset_count = 0

        # Estimate progress based on asset count (target ~40000 assets)
        estimated_progress = min(95, 10 + int((asset_count / 40000) * 85))

        return SeedingStatusResponse(
            status=SeedingStatus.IN_PROGRESS,
            progress=estimated_progress,
            message=f"Loading assets... ({asset_count:,} loaded)",
            asset_count=asset_count,
        )

    # If seeding failed, return error
    if _seeding_state["status"] == SeedingStatus.FAILED:
        return SeedingStatusResponse(
            status=SeedingStatus.FAILED,
            progress=0,
            message=_seeding_state["message"],
            error=_seeding_state["error"],
            asset_count=0,
        )

    # Check asset count in database
    try:
        asset_count = db.query(models.Asset).count()

        if settings.ENVIRONMENT == "test" or settings.DEPLOYMENT_MODE == "server":
            return SeedingStatusResponse(
                status=SeedingStatus.COMPLETE,
                progress=100,
                message="Asset database ready",
                asset_count=asset_count,
            )

        is_large_enough = asset_count >= MIN_ASSETS_FOR_COMPLETE
        is_idle = _seeding_state["status"] == SeedingStatus.IDLE
        if _seeding_state["status"] == SeedingStatus.COMPLETE or (
            is_large_enough and is_idle
        ):
            return SeedingStatusResponse(
                status=SeedingStatus.COMPLETE,
                progress=100,
                message="Asset database ready",
                asset_count=asset_count,
            )
        else:
            # If NEEDS_SEEDING and we have some assets, estimate progress
            # assuming background service is running
            estimated_progress = min(
                95, int((asset_count / MIN_ASSETS_FOR_COMPLETE) * 100)
            )

            return SeedingStatusResponse(
                status=SeedingStatus.NEEDS_SEEDING,
                progress=estimated_progress,
                message=f"Loading assets... ({asset_count:,} loaded)",
                asset_count=asset_count,
            )
    except Exception as e:
        logger.error(f"Error checking asset count: {e}")
        return SeedingStatusResponse(
            status=SeedingStatus.NEEDS_SEEDING,
            progress=0,
            message="Unable to check database",
            asset_count=0,
        )


@router.post("/trigger-seeding")
def trigger_seeding(db: Session = Depends(get_db)):
    """
    Trigger asset seeding process.

    Called by Electron splash screen on first run to start seeding
    before user login.
    """
    global _seeding_state

    # Don't start if already in progress
    if _seeding_state["seeding_started"]:
        return {"status": "already_started"}

    # Check if seeding is actually needed
    try:
        asset_count = db.query(models.Asset).count()
        if asset_count >= MIN_ASSETS_FOR_COMPLETE:
            return {"status": "not_needed", "asset_count": asset_count}
    except Exception:
        pass

    # Start seeding in background thread
    _seeding_state["seeding_started"] = True
    _seeding_state["status"] = SeedingStatus.IN_PROGRESS
    _seeding_state["progress"] = 5
    _seeding_state["message"] = "Initializing..."

    seed_thread = threading.Thread(target=_run_seeding_subprocess, daemon=True)
    seed_thread.start()

    return {"status": "started"}


@router.post("/seeding-progress")
def update_seeding_progress(progress: int, message: str):
    """Update seeding progress (called by backend during seeding)."""
    global _seeding_state
    _seeding_state["status"] = SeedingStatus.IN_PROGRESS
    _seeding_state["progress"] = progress
    _seeding_state["message"] = message
    return {"status": "updated"}


@router.post("/seeding-complete")
def mark_seeding_complete():
    """Mark seeding as complete."""
    global _seeding_state
    _seeding_state["status"] = SeedingStatus.COMPLETE
    _seeding_state["progress"] = 100
    _seeding_state["message"] = "Seeding complete"
    return {"status": "complete"}


@router.post("/seeding-failed")
def mark_seeding_failed(error: str):
    """Mark seeding as failed with error message."""
    global _seeding_state
    _seeding_state["status"] = SeedingStatus.FAILED
    _seeding_state["error"] = error
    _seeding_state["message"] = "Seeding failed"
    return {"status": "failed"}


@router.post("/seeding-reset")
def reset_seeding_status():
    """Reset seeding status to idle (for retry after failure)."""
    global _seeding_state
    _seeding_state = {
        "status": SeedingStatus.IDLE,
        "progress": 0,
        "message": "",
        "error": None,
        "seeding_started": False,
    }
    return {"status": "reset"}


# --- Update Check Endpoint ---


class UpdateCheckResponse(BaseModel):
    """Response model for update check."""

    available: bool
    version: Optional[str] = None
    url: Optional[str] = None
    name: Optional[str] = None
    error: Optional[str] = None


# Current app version (should match package.json)
APP_VERSION = "1.5.0"


@router.get("/check-updates", response_model=UpdateCheckResponse)
def check_for_updates():
    """
    Check GitHub Releases for newer version.

    Used by both desktop and server modes to show update notifications.
    """
    import requests

    try:
        url = "https://api.github.com/repos/aashishbhanawat/ArthSaarthi/releases/latest"
        response = requests.get(
            url,
            headers={
                "User-Agent": "ArthSaarthi-Server",
                "Accept": "application/vnd.github.v3+json",
            },
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

        latest_version = (data.get("tag_name") or "").lstrip("v")

        if latest_version and _is_newer_version(latest_version, APP_VERSION):
            return UpdateCheckResponse(
                available=True,
                version=latest_version,
                url=data.get("html_url"),
                name=data.get("name") or f"Version {latest_version}",
            )

        return UpdateCheckResponse(available=False)

    except Exception as e:
        logger.warning(f"Update check failed: {e}", exc_info=True)
        return UpdateCheckResponse(
            available=False, error="Failed to check for updates."
        )


def _is_newer_version(v1: str, v2: str) -> bool:
    """Compare version strings. Returns True if v1 > v2."""
    try:
        parts1 = [int(p) for p in v1.split(".")]
        parts2 = [int(p) for p in v2.split(".")]

        for i in range(max(len(parts1), len(parts2))):
            p1 = parts1[i] if i < len(parts1) else 0
            p2 = parts2[i] if i < len(parts2) else 0
            if p1 > p2:
                return True
            if p1 < p2:
                return False
        return False
    except ValueError:
        return False


@router.get("/logs", response_model=schemas.Msg)
def get_logs(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(_require_admin_in_non_android),
):
    """
    Get the last 1000 lines of system logs.
    Requires admin authentication in server/desktop modes; available locally in Android mode.
    """
    if not settings.LOG_FILE:
        return {"msg": "Logging to file is not enabled in this mode."}

    from pathlib import Path

    log_path = Path(settings.LOG_FILE)

    if not log_path.exists():
        return {"msg": f"Log file not found at {log_path}"}

    try:
        # Read last 1000 lines
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            # Simple tail implementation
            lines = f.readlines()
            last_lines = lines[-1000:]
            return {"msg": "".join(last_lines)}
    except Exception as e:
        logger.error(f"Error reading log file: {e}")


class LogLevelRequest(BaseModel):
    level: str  # DEBUG, INFO, WARNING, ERROR, CRITICAL


@router.post("/log-level")
def set_log_level(
    req: LogLevelRequest, current_user: models.User = Depends(get_current_admin_user)
):
    """
    Dynamically change the root logger log level at runtime (DEBUG, INFO, WARNING, ERROR).
    """
    level_str = req.level.upper().strip()
    valid_levels = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }
    if level_str not in valid_levels:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid log level: {req.level}. Must be one of {list(valid_levels.keys())}",
        )

    new_level = valid_levels[level_str]
    root_l = logging.getLogger()
    root_l.setLevel(new_level)
    for h in root_l.handlers:
        h.setLevel(new_level)

    logger.info(f"Dynamically set system log level to {level_str}")
    return {"message": f"Log level updated to {level_str}", "current_level": level_str}


# --- Android Background Snapshot Endpoint ---


class SnapshotResponse(BaseModel):
    """Response model for daily snapshot execution."""

    updated: int
    date: date


@router.post("/snapshots/run-daily", response_model=SnapshotResponse)
def run_daily_snapshots(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(_require_admin_in_non_android),
):
    """
    Run the daily portfolio snapshot process.
    Requires admin authentication in server/desktop modes; used by Android WorkManager in Android mode.
    """
    try:
        logger.info("Triggering daily portfolio snapshots via API...")
        count = take_daily_snapshots_for_all(db)
        logger.info(f"API daily snapshot completed. {count} portfolios updated.")
        return SnapshotResponse(updated=count, date=date.today())
    except Exception as e:
        logger.error(f"Failed to run daily snapshots from API: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Snapshot process failed")


# --- Admin SMTP Configuration Endpoints (Encrypted at Rest) ---


class SmtpConfigSchema(BaseModel):
    provider: str = "custom"
    host: str
    port: int = 587
    username: Optional[str] = None
    password: Optional[str] = None
    use_tls: bool = True
    use_ssl: bool = False
    from_email: Optional[str] = None
    from_name: str = "ArthSaarthi"
    frontend_url: Optional[str] = None


class SmtpConfigResponse(BaseModel):
    provider: str
    host: str
    port: int
    username: Optional[str] = None
    has_password: bool
    use_tls: bool
    use_ssl: bool
    from_email: Optional[str] = None
    from_name: str
    frontend_url: Optional[str] = None
    source: str


class SmtpTestRequest(BaseModel):
    to_email: Optional[str] = None


@router.get("/smtp", response_model=Optional[SmtpConfigResponse])
def get_smtp_config(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    from app.core.email import resolve_smtp_config
    from app.models.auth_token import SmtpConfig

    db_cfg = db.query(SmtpConfig).first()
    if db_cfg:
        return SmtpConfigResponse(
            provider=db_cfg.provider,
            host=db_cfg.host,
            port=db_cfg.port,
            username=db_cfg.username,
            has_password=bool(db_cfg.encrypted_password),
            use_tls=db_cfg.use_tls,
            use_ssl=db_cfg.use_ssl,
            from_email=db_cfg.from_email,
            from_name=db_cfg.from_name,
            frontend_url=db_cfg.frontend_url,
            source="database",
        )
    env_cfg = resolve_smtp_config(None)
    if env_cfg:
        return SmtpConfigResponse(
            provider=env_cfg["provider"],
            host=env_cfg["host"],
            port=int(env_cfg["port"]),
            username=env_cfg.get("username"),
            has_password=bool(env_cfg.get("password")),
            use_tls=bool(env_cfg.get("use_tls")),
            use_ssl=bool(env_cfg.get("use_ssl")),
            from_email=env_cfg.get("from_email"),
            from_name=str(env_cfg.get("from_name") or "ArthSaarthi"),
            frontend_url=env_cfg.get("frontend_url"),
            source="env",
        )
    return None


@router.put("/smtp", response_model=SmtpConfigResponse)
def upsert_smtp_config(
    payload: SmtpConfigSchema,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    from app.core.security import encrypt_credential
    from app.models.auth_token import SmtpConfig

    db_cfg = db.query(SmtpConfig).first()
    if not db_cfg:
        db_cfg = SmtpConfig(host=payload.host)

    db_cfg.provider = payload.provider
    db_cfg.host = payload.host.strip()
    db_cfg.port = payload.port
    db_cfg.username = payload.username.strip() if payload.username else None
    if payload.password:
        db_cfg.encrypted_password = encrypt_credential(payload.password)
    db_cfg.use_tls = payload.use_tls
    db_cfg.use_ssl = payload.use_ssl
    db_cfg.from_email = payload.from_email.strip() if payload.from_email else None
    db_cfg.from_name = payload.from_name.strip() or "ArthSaarthi"
    db_cfg.frontend_url = (
        payload.frontend_url.strip() if payload.frontend_url else None
    )

    db.add(db_cfg)
    db.commit()
    db.refresh(db_cfg)

    return SmtpConfigResponse(
        provider=db_cfg.provider,
        host=db_cfg.host,
        port=db_cfg.port,
        username=db_cfg.username,
        has_password=bool(db_cfg.encrypted_password),
        use_tls=db_cfg.use_tls,
        use_ssl=db_cfg.use_ssl,
        from_email=db_cfg.from_email,
        from_name=db_cfg.from_name,
        frontend_url=db_cfg.frontend_url,
        source="database",
    )


@router.post("/smtp/test")
def test_smtp_config(
    payload: SmtpTestRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin_user),
):
    from app.core.email import test_smtp_delivery

    target_email = (payload.to_email or current_user.email).strip()
    ok, message = test_smtp_delivery(db, to_email=target_email)
    if not ok:
        raise HTTPException(status_code=400, detail=message)
    return {"msg": message}
