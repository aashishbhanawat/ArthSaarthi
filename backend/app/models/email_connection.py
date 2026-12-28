import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.base_class import Base
from app.db.custom_types import GUID


class EmailConnection(Base):
    """Stores encrypted IMAP / OAuth2 credentials and sync state per user."""

    __tablename__ = "email_connections"

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    portfolio_id = Column(
        GUID, ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True
    )
    provider = Column(String(50), nullable=False, default="gmail")
    auth_type = Column(String(30), nullable=False, default="app_password")
    imap_host = Column(String(255), nullable=False)
    imap_port = Column(Integer, nullable=False, default=993)
    use_ssl = Column(Boolean, nullable=False, default=True)
    folder = Column(String(120), nullable=False, default="INBOX")
    email_address = Column(String(255), nullable=False)

    # Encrypted secrets (Fernet via encrypt_credential)
    encrypted_password = Column(Text, nullable=True)
    oauth_client_id = Column(String(255), nullable=True)
    encrypted_oauth_client_secret = Column(Text, nullable=True)
    encrypted_oauth_refresh_token = Column(Text, nullable=True)
    oauth_token_expires_at = Column(DateTime(timezone=True), nullable=True)
    encrypted_pdf_passwords = Column(Text, nullable=True)

    sender_filter = Column(Text, nullable=True)
    lookback_days = Column(Integer, nullable=False, default=30)
    last_seen_uid = Column(BigInteger, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    events = relationship(
        "InboundEmailEvent",
        back_populates="connection",
        cascade="all, delete-orphan",
    )


class InboundEmailEvent(Base):
    """Tracks processed financial emails, parsed alerts, and staged import sessions."""

    __tablename__ = "inbound_email_events"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "message_id_header",
            name="uq_inbound_email_conn_msg_id",
        ),
    )

    id = Column(GUID, primary_key=True, default=uuid.uuid4)
    connection_id = Column(
        GUID,
        ForeignKey("email_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_uid = Column(BigInteger, nullable=True)
    message_id_header = Column(String(255), nullable=False)
    sender = Column(String(255), nullable=True)
    subject = Column(String(500), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    category = Column(String(50), nullable=False, default="IGNORED")
    status = Column(String(30), nullable=False, default="PARSED")
    import_session_id = Column(
        GUID, ForeignKey("import_sessions.id", ondelete="SET NULL"), nullable=True
    )
    parsed_summary = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    connection = relationship("EmailConnection", back_populates="events")
