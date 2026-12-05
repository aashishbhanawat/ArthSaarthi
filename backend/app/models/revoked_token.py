import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, String

from app.db.base_class import Base
from app.db.custom_types import GUID


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    jti = Column(String(36), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
