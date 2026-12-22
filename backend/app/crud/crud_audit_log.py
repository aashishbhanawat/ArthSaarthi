import uuid
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from app.crud.base import CRUDBase
from app.models.audit_log import AuditLog
from app.schemas.audit_log import AuditLogCreate


class CRUDAuditLog(CRUDBase[AuditLog, AuditLogCreate, AuditLogCreate]):
    def get_filtered(
        self,
        db: Session,
        *,
        user_id: Optional[uuid.UUID] = None,
        event_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[AuditLog], int, List[str]]:
        query = db.query(AuditLog).options(joinedload(AuditLog.user))

        if user_id is not None:
            query = query.filter(AuditLog.user_id == user_id)
        if event_type:
            query = query.filter(AuditLog.event_type == event_type)
        if start_date is not None:
            query = query.filter(AuditLog.timestamp >= start_date)
        if end_date is not None:
            query = query.filter(AuditLog.timestamp <= end_date)

        event_types = [
            row[0]
            for row in db.query(AuditLog.event_type)
            .distinct()
            .order_by(AuditLog.event_type.asc())
            .all()
            if row[0]
        ]

        if search:
            term = search.strip().lower()
            all_rows = query.order_by(AuditLog.timestamp.desc()).all()
            matched = [
                row
                for row in all_rows
                if term in (row.event_type or "").lower()
                or term in (row.ip_address or "").lower()
                or (row.user and term in (row.user.email or "").lower())
            ]
            return matched[skip : skip + limit], len(matched), event_types

        total = query.count()
        items = (
            query.order_by(AuditLog.timestamp.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total, event_types


audit_log = CRUDAuditLog(AuditLog)
