import uuid
from datetime import datetime, time, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import crud, models
from app.core.dependencies import get_current_admin_user
from app.db.session import get_db
from app.schemas.audit_log import AuditLogEntry, AuditLogPage

router = APIRouter()

_SENSITIVE_DETAIL_KEYS = ("password", "token", "secret", "api_key", "key")


def _sanitize_details(details: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(details, dict):
        return details
    sanitized: Dict[str, Any] = {}
    for k, v in details.items():
        if any(s in str(k).lower() for s in _SENSITIVE_DETAIL_KEYS):
            sanitized[k] = "***"
        elif isinstance(v, dict):
            sanitized[k] = _sanitize_details(v)
        else:
            sanitized[k] = v
    return sanitized


@router.get("/", response_model=AuditLogPage)
def list_audit_logs(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin_user),
    user_id: Optional[uuid.UUID] = Query(None),
    event_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    search: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> AuditLogPage:
    """
    Retrieve paginated security audit logs with optional filtering (Admin Only).
    """
    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None
    if start_date:
        start_dt = datetime.combine(
            datetime.strptime(start_date[:10], "%Y-%m-%d").date(),
            time.min,
            tzinfo=timezone.utc,
        )
    if end_date:
        end_dt = datetime.combine(
            datetime.strptime(end_date[:10], "%Y-%m-%d").date(),
            time.max,
            tzinfo=timezone.utc,
        )

    items, total, event_types = crud.audit_log.get_filtered(
        db,
        user_id=user_id,
        event_type=event_type or None,
        start_date=start_dt,
        end_date=end_dt,
        search=search,
        skip=skip,
        limit=limit,
    )

    entries = [
        AuditLogEntry(
            id=row.id,
            user_id=row.user_id,
            user_email=row.user.email if row.user else None,
            event_type=row.event_type,
            details=_sanitize_details(row.details),
            ip_address=row.ip_address,
            timestamp=row.timestamp,
        )
        for row in items
    ]
    return AuditLogPage(
        items=entries,
        total=total,
        skip=skip,
        limit=limit,
        event_types=event_types,
    )
