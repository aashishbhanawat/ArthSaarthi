import uuid
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core import dependencies as deps
from app.core.security import decrypt_credential, encrypt_credential
from app.models.email_connection import EmailConnection, InboundEmailEvent
from app.models.portfolio import Portfolio
from app.models.user import User
from app.schemas.email_connection import (
    EmailConnectionCreate,
    EmailConnectionResponse,
    EmailConnectionTestResult,
    EmailConnectionUpdate,
    EmailProviderPreset,
    EmailSyncResult,
    InboundEmailEventPage,
    InboundEmailEventResponse,
    OAuthAuthorizeUrlResponse,
    OAuthCallbackRequest,
    OAuthTokenResult,
    RetryPdfRequest,
)
from app.services.inbound_email.imap_poller import (
    encrypt_pdf_passwords,
    get_decrypted_pdf_passwords,
    scrub_log_text,
    sync_email_connection,
    test_email_connection,
)
from app.services.inbound_email.providers import (
    EMAIL_PROVIDER_PRESETS,
    build_oauth_authorize_url,
    exchange_oauth_code,
)

router = APIRouter()


def _to_response(conn: EmailConnection) -> EmailConnectionResponse:
    pdf_count = len(get_decrypted_pdf_passwords(conn))
    return EmailConnectionResponse(
        id=conn.id,
        user_id=conn.user_id,
        portfolio_id=conn.portfolio_id,
        provider=conn.provider,
        auth_type=conn.auth_type,
        imap_host=conn.imap_host,
        imap_port=conn.imap_port,
        use_ssl=conn.use_ssl,
        folder=conn.folder,
        email_address=conn.email_address,
        sender_filter=conn.sender_filter,
        lookback_days=int(conn.lookback_days or 30),
        is_active=conn.is_active,
        has_password=bool(conn.encrypted_password),
        has_oauth_credentials=bool(
            conn.oauth_client_id and conn.encrypted_oauth_refresh_token
        ),
        oauth_client_id=conn.oauth_client_id,
        pdf_password_count=pdf_count,
        last_seen_uid=int(conn.last_seen_uid or 0),
        last_synced_at=conn.last_synced_at,
        last_error=conn.last_error,
        created_at=conn.created_at,
        updated_at=conn.updated_at,
    )


def _get_user_connection(
    db: Session, connection_id: uuid.UUID, user_id: uuid.UUID
) -> EmailConnection:
    conn = (
        db.query(EmailConnection)
        .filter(
            EmailConnection.id == connection_id,
            EmailConnection.user_id == user_id,
        )
        .first()
    )
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email connection not found.",
        )
    return conn


def _validate_portfolio_ownership(
    db: Session, portfolio_id: Optional[uuid.UUID], user_id: uuid.UUID
) -> None:
    if portfolio_id is None:
        return
    portfolio = (
        db.query(Portfolio)
        .filter(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
        .first()
    )
    if not portfolio:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target portfolio not found.",
        )


@router.get("/presets", response_model=List[EmailProviderPreset])
def list_email_provider_presets(
    current_user: User = Depends(deps.get_current_active_user),
) -> List[EmailProviderPreset]:
    return EMAIL_PROVIDER_PRESETS


@router.get("/", response_model=List[EmailConnectionResponse])
def list_email_connections(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> List[EmailConnectionResponse]:
    rows = (
        db.query(EmailConnection)
        .filter(EmailConnection.user_id == current_user.id)
        .order_by(EmailConnection.created_at.desc())
        .all()
    )
    return [_to_response(row) for row in rows]


@router.post(
    "/", response_model=EmailConnectionResponse, status_code=status.HTTP_201_CREATED
)
def create_email_connection(
    payload: EmailConnectionCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> EmailConnectionResponse:
    _validate_portfolio_ownership(db, payload.portfolio_id, current_user.id)

    conn = EmailConnection(
        user_id=current_user.id,
        portfolio_id=payload.portfolio_id,
        provider=payload.provider,
        auth_type=payload.auth_type,
        imap_host=payload.imap_host.strip(),
        imap_port=payload.imap_port,
        use_ssl=payload.use_ssl,
        folder=(payload.folder or "INBOX").strip(),
        email_address=payload.email_address.strip(),
        encrypted_password=(
            encrypt_credential(payload.password) if payload.password else None
        ),
        oauth_client_id=(
            payload.oauth_client_id.strip() if payload.oauth_client_id else None
        ),
        encrypted_oauth_client_secret=(
            encrypt_credential(payload.oauth_client_secret)
            if payload.oauth_client_secret
            else None
        ),
        encrypted_oauth_refresh_token=(
            encrypt_credential(payload.oauth_refresh_token)
            if payload.oauth_refresh_token
            else None
        ),
        encrypted_pdf_passwords=encrypt_pdf_passwords(payload.pdf_passwords),
        sender_filter=payload.sender_filter,
        lookback_days=payload.lookback_days,
        is_active=payload.is_active,
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return _to_response(conn)


@router.put("/{connection_id}", response_model=EmailConnectionResponse)
def update_email_connection(
    connection_id: uuid.UUID,
    payload: EmailConnectionUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> EmailConnectionResponse:
    conn = _get_user_connection(db, connection_id, current_user.id)
    if payload.portfolio_id is not None:
        _validate_portfolio_ownership(db, payload.portfolio_id, current_user.id)
        conn.portfolio_id = payload.portfolio_id

    if payload.lookback_days is not None and payload.lookback_days != conn.lookback_days:
        conn.last_seen_uid = 0
    if payload.reset_watermark:
        conn.last_seen_uid = 0

    for field in (
        "provider",
        "auth_type",
        "imap_host",
        "imap_port",
        "use_ssl",
        "folder",
        "email_address",
        "sender_filter",
        "lookback_days",
        "is_active",
        "oauth_client_id",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(conn, field, val.strip() if isinstance(val, str) else val)

    if payload.password is not None and payload.password != "":
        conn.encrypted_password = encrypt_credential(payload.password)
    if (
        payload.oauth_client_secret is not None
        and payload.oauth_client_secret != ""
    ):
        conn.encrypted_oauth_client_secret = encrypt_credential(
            payload.oauth_client_secret
        )
    if (
        payload.oauth_refresh_token is not None
        and payload.oauth_refresh_token != ""
    ):
        conn.encrypted_oauth_refresh_token = encrypt_credential(
            payload.oauth_refresh_token
        )
    if payload.pdf_passwords is not None:
        conn.encrypted_pdf_passwords = encrypt_pdf_passwords(payload.pdf_passwords)

    db.add(conn)
    db.commit()
    db.refresh(conn)
    return _to_response(conn)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_email_connection(
    connection_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> None:
    conn = _get_user_connection(db, connection_id, current_user.id)
    db.delete(conn)
    db.commit()


@router.post("/{connection_id}/test", response_model=EmailConnectionTestResult)
def test_connection_endpoint(
    connection_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> EmailConnectionTestResult:
    conn = _get_user_connection(db, connection_id, current_user.id)
    return test_email_connection(conn, db=db)


def _run_background_sync(connection_id: uuid.UUID, max_messages: int) -> None:
    from app.db.session import SessionLocal

    bg_db = SessionLocal()
    try:
        conn = (
            bg_db.query(EmailConnection)
            .filter(EmailConnection.id == connection_id)
            .first()
        )
        if conn:
            sync_email_connection(bg_db, conn, max_messages=max_messages)
    except Exception:
        pass
    finally:
        bg_db.close()


@router.post("/{connection_id}/sync", response_model=EmailSyncResult)
def sync_connection_endpoint(
    connection_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    max_messages: int = Query(50, ge=1, le=2000),
    background: bool = Query(False),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> EmailSyncResult:
    conn = _get_user_connection(db, connection_id, current_user.id)
    if background:
        background_tasks.add_task(_run_background_sync, conn.id, max_messages)
        return EmailSyncResult(
            connection_id=conn.id,
            last_seen_uid=int(conn.last_seen_uid or 0),
        )
    try:
        return sync_email_connection(db, conn, max_messages=max_messages)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Email sync failed: {scrub_log_text(str(exc))}",
        ) from exc


@router.get("/oauth/{provider}/authorize-url", response_model=OAuthAuthorizeUrlResponse)
def get_oauth_authorize_url(
    provider: str,
    client_id: str = Query(..., min_length=4),
    redirect_uri: str = Query(..., min_length=4),
    current_user: User = Depends(deps.get_current_active_user),
) -> OAuthAuthorizeUrlResponse:
    try:
        url, state = build_oauth_authorize_url(provider, client_id, redirect_uri)
        return OAuthAuthorizeUrlResponse(
            provider=provider, authorize_url=url, state=state
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/oauth/{provider}/callback", response_model=OAuthTokenResult)
def exchange_oauth_callback(
    provider: str,
    payload: OAuthCallbackRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> OAuthTokenResult:
    conn: Optional[EmailConnection] = None
    if payload.connection_id:
        conn = _get_user_connection(db, payload.connection_id, current_user.id)

    client_id = payload.client_id or (conn.oauth_client_id if conn else None)
    if not client_id:
        raise HTTPException(
            status_code=400, detail="OAuth2 client_id is required."
        )

    client_secret = payload.client_secret
    if (
        not client_secret
        and conn is not None
        and conn.encrypted_oauth_client_secret
    ):
        client_secret = decrypt_credential(conn.encrypted_oauth_client_secret)

    try:
        tokens = exchange_oauth_code(
            provider=provider,
            code=payload.code,
            redirect_uri=payload.redirect_uri,
            client_id=client_id,
            client_secret=client_secret,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"OAuth2 token exchange failed: {scrub_log_text(str(exc))}",
        ) from exc

    refresh_token = tokens.get("refresh_token")
    if conn is not None and refresh_token:
        conn.auth_type = "oauth2"
        conn.oauth_client_id = client_id
        if payload.client_secret:
            conn.encrypted_oauth_client_secret = encrypt_credential(
                payload.client_secret
            )
        conn.encrypted_oauth_refresh_token = encrypt_credential(refresh_token)
        conn.oauth_token_expires_at = tokens.get("expires_at")
        db.add(conn)
        db.commit()

    return OAuthTokenResult(
        ok=True,
        refresh_token_stored=bool(payload.connection_id and refresh_token),
        expires_at=tokens.get("expires_at"),
        message="OAuth2 authorization completed."
        if refresh_token
        else "Access token received, but no refresh_token was returned.",
    )


@router.get("/events", response_model=InboundEmailEventPage)
def list_inbound_email_events(
    connection_id: Optional[uuid.UUID] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> InboundEmailEventPage:
    query = db.query(InboundEmailEvent).filter(
        InboundEmailEvent.user_id == current_user.id
    )
    if connection_id:
        query = query.filter(InboundEmailEvent.connection_id == connection_id)
    if category:
        query = query.filter(InboundEmailEvent.category == category)
    if status_filter:
        query = query.filter(InboundEmailEvent.status == status_filter)

    total = query.count()
    rows = (
        query.order_by(InboundEmailEvent.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return InboundEmailEventPage(
        items=[InboundEmailEventResponse.model_validate(r) for r in rows],
        total=total,
    )


@router.post("/events/{event_id}/retry-pdf", response_model=EmailSyncResult)
def retry_locked_pdf_event(
    event_id: uuid.UUID,
    payload: RetryPdfRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> EmailSyncResult:
    event = (
        db.query(InboundEmailEvent)
        .filter(
            InboundEmailEvent.id == event_id,
            InboundEmailEvent.user_id == current_user.id,
        )
        .first()
    )
    if not event:
        raise HTTPException(status_code=404, detail="Inbound email event not found.")

    conn = _get_user_connection(db, event.connection_id, current_user.id)
    if payload.save_password:
        existing_pwds = get_decrypted_pdf_passwords(conn)
        if payload.pdf_password not in existing_pwds:
            existing_pwds.append(payload.pdf_password)
        conn.encrypted_pdf_passwords = encrypt_pdf_passwords(existing_pwds)

    if event.message_uid is not None:
        conn.last_seen_uid = min(
            int(conn.last_seen_uid or 0), max(0, int(event.message_uid) - 1)
        )
    db.delete(event)
    db.add(conn)
    db.commit()

    return sync_email_connection(db, conn)
