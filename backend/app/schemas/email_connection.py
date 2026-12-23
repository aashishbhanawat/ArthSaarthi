import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EmailProviderPreset(BaseModel):
    provider: str
    label: str
    imap_host: str
    imap_port: int
    use_ssl: bool
    supported_auth_types: List[str]
    recommended_auth_type: str
    setup_url: Optional[str] = None
    setup_url_label: Optional[str] = None
    warning: Optional[str] = None
    steps: List[str]


class EmailConnectionBase(BaseModel):
    provider: str = Field(default="gmail", max_length=50)
    auth_type: str = Field(default="app_password", max_length=30)
    imap_host: str = Field(..., max_length=255)
    imap_port: int = Field(default=993, ge=1, le=65535)
    use_ssl: bool = True
    folder: str = Field(default="INBOX", max_length=120)
    email_address: str = Field(..., max_length=255)
    portfolio_id: Optional[uuid.UUID] = None
    sender_filter: Optional[str] = None
    lookback_days: int = Field(default=30, ge=1, le=365)
    is_active: bool = True


class EmailConnectionCreate(EmailConnectionBase):
    password: Optional[str] = None
    oauth_client_id: Optional[str] = None
    oauth_client_secret: Optional[str] = None
    oauth_refresh_token: Optional[str] = None
    pdf_passwords: List[str] = Field(default_factory=list)


class EmailConnectionUpdate(BaseModel):
    provider: Optional[str] = Field(default=None, max_length=50)
    auth_type: Optional[str] = Field(default=None, max_length=30)
    imap_host: Optional[str] = Field(default=None, max_length=255)
    imap_port: Optional[int] = Field(default=None, ge=1, le=65535)
    use_ssl: Optional[bool] = None
    folder: Optional[str] = Field(default=None, max_length=120)
    email_address: Optional[str] = Field(default=None, max_length=255)
    portfolio_id: Optional[uuid.UUID] = None
    sender_filter: Optional[str] = None
    lookback_days: Optional[int] = Field(default=None, ge=1, le=365)
    reset_watermark: bool = False
    is_active: Optional[bool] = None
    password: Optional[str] = None
    oauth_client_id: Optional[str] = None
    oauth_client_secret: Optional[str] = None
    oauth_refresh_token: Optional[str] = None
    pdf_passwords: Optional[List[str]] = None


class EmailConnectionResponse(EmailConnectionBase):
    id: uuid.UUID
    user_id: uuid.UUID
    has_password: bool
    has_oauth_credentials: bool
    oauth_client_id: Optional[str] = None
    pdf_password_count: int = 0
    last_seen_uid: int = 0
    last_synced_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class EmailConnectionTestResult(BaseModel):
    ok: bool
    message: str
    mailbox_messages: Optional[int] = None


class EmailSyncResult(BaseModel):
    connection_id: uuid.UUID
    fetched_count: int = 0
    staged_count: int = 0
    alert_count: int = 0
    needs_password_count: int = 0
    ignored_count: int = 0
    failed_count: int = 0
    last_seen_uid: int = 0


class OAuthAuthorizeUrlResponse(BaseModel):
    provider: str
    authorize_url: str
    state: str


class OAuthCallbackRequest(BaseModel):
    code: str
    redirect_uri: str
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    connection_id: Optional[uuid.UUID] = None


class OAuthTokenResult(BaseModel):
    ok: bool
    refresh_token_stored: bool
    expires_at: Optional[datetime] = None
    message: str


class InboundEmailEventResponse(BaseModel):
    id: uuid.UUID
    connection_id: uuid.UUID
    message_uid: Optional[int] = None
    message_id_header: str
    sender: Optional[str] = None
    subject: Optional[str] = None
    received_at: Optional[datetime] = None
    category: str
    status: str
    import_session_id: Optional[uuid.UUID] = None
    parsed_summary: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class InboundEmailEventPage(BaseModel):
    items: List[InboundEmailEventResponse]
    total: int


class RetryPdfRequest(BaseModel):
    pdf_password: str = Field(..., min_length=1, max_length=128)
    save_password: bool = True
