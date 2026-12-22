import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app import crud
from app.cache.factory import get_cache_client
from app.core import security
from app.core.config import settings
from app.core.dependencies import get_current_active_user, reusable_oauth2
from app.core.email import resolve_smtp_config, send_password_reset_email
from app.core.key_manager import key_manager
from app.db.session import get_db
from app.models import user as user_model
from app.models.asset import Asset
from app.models.auth_token import EmailChangeToken, PasswordResetToken
from app.models.extension_sync import UserSyncToken
from app.models.revoked_token import RevokedToken
from app.schemas import token as token_schema
from app.schemas.auth import Status
from app.schemas.extension_sync import (
    SyncTokenCreate,
    SyncTokenCreatedResponse,
    SyncTokenResponse,
)
from app.schemas.msg import Msg
from app.schemas.user import (
    EmailChangeConfirm,
    ResetPassword,
    User,
    UserCreate,
    UserPasswordChange,
)
from app.services.audit_logger import log_event
from app.utils.ip import get_client_ip

router = APIRouter()

logger = logging.getLogger(__name__)

# Rate limiting constants for login
LOGIN_RATE_LIMIT_KEY_PREFIX = "auth:login:attempts:"
LOGIN_RATE_LIMIT_SECONDS = 900  # 15 minutes
MAX_LOGIN_ATTEMPTS = 5


class InitStatus(BaseModel):
    setup_needed: bool
    assets_ready: bool
    asset_count: int


@router.get("/status", response_model=Status)
def get_setup_status(db: Session = Depends(get_db)):
    """Check if the initial admin user has been created."""
    user_count = db.query(user_model.User).count()
    return {"setup_needed": user_count == 0}


@router.get("/init-status", response_model=InitStatus)
def get_init_status(db: Session = Depends(get_db)):
    """
    Check initialization status for desktop mode.
    Returns setup_needed and assets_ready to help UI show appropriate state.
    """
    user_count = db.query(user_model.User).count()
    asset_count = db.query(Asset).count()
    return {
        "setup_needed": user_count == 0,
        "assets_ready": asset_count > 1000,  # Consider ready if > 1000 assets
        "asset_count": asset_count,
    }


@router.post("/setup", response_model=User)
def setup_admin_user(user: UserCreate, db: Session = Depends(get_db)):
    """
    Create the first admin user. This will fail if any user already exists.
    """
    logger.info(f"Attempting to setup admin user: {user.email}")
    user_count = db.query(user_model.User).count()
    if user_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An admin account already exists.",
        )
    if settings.DEPLOYMENT_MODE == "desktop":
        # In desktop mode, the creation of the first user also sets up
        # the master encryption key. This must be done *before* creating the
        # user, as the user creation will encrypt data.
        logger.info("Desktop mode: Generating and wrapping master key.")
        key_manager.generate_and_wrap_master_key(password=user.password)

    try:
        db_user = crud.user.create(db=db, obj_in=user, is_admin=True)
        db.commit()
    except Exception:
        logger.exception("Error during setup_admin_user:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Admin setup failed.",
        )

    # Note: Asset seeding is now triggered by the splash screen before login,
    # via the /api/v1/system/trigger-seeding endpoint

    return db_user


@router.post("/login", response_model=token_schema.Token)
def login_for_access_token(
    request: Request,
    db: Session = Depends(get_db),
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    logger.info(f"Login attempt for user: {form_data.username}")
    ip_address = get_client_ip(request)
    rate_limit_key = f"{LOGIN_RATE_LIMIT_KEY_PREFIX}{ip_address}"

    # Get cache client (works for both Redis and DiskCache)
    cache = get_cache_client()

    if cache:
        attempts = cache.get(rate_limit_key) or 0
        if int(attempts) >= MAX_LOGIN_ATTEMPTS:
            logger.warning(f"Rate limit exceeded for IP: {ip_address}")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please try again later.",
            )

    try:
        if settings.DEPLOYMENT_MODE == "desktop":
            if not key_manager.unlock_master_key(password=form_data.password):
                logger.warning(
                    f"Desktop mode login failed for user: {form_data.username} - "
                    "Master key unlock failed."
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Incorrect email or password",
                )

        user = crud.user.authenticate(
            db, email=form_data.username, password=form_data.password
        )
        if not user:
            logger.warning(f"Login failed for user: {form_data.username}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
            )

        log_event(
            db,
            user_id=user.id,
            event_type="USER_LOGIN_SUCCESS",
            ip_address=ip_address,
        )

        # Reset rate limit counter on successful login
        if cache:
            cache.delete(rate_limit_key)

        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = security.create_access_token(
            subject=user.email, expires_delta=access_token_expires
        )
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "deployment_mode": settings.DEPLOYMENT_MODE,
        }
    except HTTPException as e:
        if e.status_code == status.HTTP_401_UNAUTHORIZED:
            if cache:
                # Increment failed attempts counter
                cache.incr(rate_limit_key, expire=LOGIN_RATE_LIMIT_SECONDS)

        log_event(
            db,
            user_id=None,
            event_type="USER_LOGIN_FAILURE",
            ip_address=ip_address,
            details={"email": form_data.username, "reason": e.detail},
        )
        e.headers = {"WWW-Authenticate": "Bearer"}
        raise e


@router.post("/me/change-password", response_model=Msg)
def change_password(
    password_data: UserPasswordChange,
    db: Session = Depends(get_db),
    current_user: user_model.User = Depends(get_current_active_user),
):
    """
    Change the current user's password.
    In desktop mode, this also re-wraps the master encryption key.
    """
    # First, verify the old password is correct
    if not security.verify_password(
        password_data.old_password, current_user.hashed_password
    ):
        raise HTTPException(status_code=400, detail="Incorrect old password")

    # In desktop mode, re-wrap the master key
    if settings.DEPLOYMENT_MODE == "desktop":
        if not key_manager.change_password(
            password_data.old_password, password_data.new_password
        ):
            detail = "Failed to re-wrap master key. The old password may be incorrect."
            raise HTTPException(
                status_code=400,
                detail=detail,
            )

    # Update the password in the database
    new_hashed_password = security.get_password_hash(password_data.new_password)
    current_user.hashed_password = new_hashed_password
    db.add(current_user)
    db.commit()

    return {"msg": "Password updated successfully"}


@router.post("/logout", response_model=Msg)
def logout(
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(reusable_oauth2),
):
    """
    Revoke the current access token so it can no longer be used.
    """
    try:
        payload = security.decode_access_token(token)
        token_data = token_schema.TokenPayload(**payload)
    except (JWTError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    if token_data.jti:
        now = datetime.now(timezone.utc)
        # Clean up already-expired revoked tokens opportunistically
        db.query(RevokedToken).filter(RevokedToken.expires_at < now).delete(
            synchronize_session=False
        )
        existing = (
            db.query(RevokedToken)
            .filter(RevokedToken.jti == token_data.jti)
            .first()
        )
        if not existing:
            expires_at = (
                datetime.fromtimestamp(token_data.exp, tz=timezone.utc)
                if token_data.exp
                else now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )
            db.add(RevokedToken(jti=token_data.jti, expires_at=expires_at))
            logger.info("Revoked session token jti=%s", token_data.jti)

            try:
                user = (
                    crud.user.get_by_email(db, email=token_data.sub)
                    if token_data.sub
                    else None
                )
            except RuntimeError:
                user = None

            if user:
                log_event(
                    db,
                    user_id=user.id,
                    event_type="USER_LOGOUT",
                    ip_address=get_client_ip(request),
                )
        db.commit()

    return {"msg": "Successfully logged out"}


@router.post("/password-recovery/{email}", response_model=Msg)
def recover_password(
    email: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Request a password reset email (Server Mode only).
    Always returns 200 OK to prevent user enumeration.
    """
    if settings.DEPLOYMENT_MODE == "desktop":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password recovery is not supported in Desktop mode.",
        )

    ip_address = get_client_ip(request)
    cache = get_cache_client()
    if cache:
        rl_key = f"pwd_reset_attempts:{ip_address}"
        attempts = int(cache.get(rl_key) or 0)
        if attempts >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many password reset attempts. Please try again later.",
            )
        cache.incr(rl_key, expire=LOGIN_RATE_LIMIT_SECONDS)

    if settings.ENVIRONMENT.lower() == "production" and not resolve_smtp_config(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email service is not configured. Please configure SMTP in Admin -> System Maintenance.",
        )

    ip_address = get_client_ip(request)
    cache = get_cache_client()
    if cache:
        rl_key = f"pwd_recovery_attempts:{ip_address}"
        attempts = int(cache.get(rl_key) or 0)
        if attempts >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many password recovery requests. Please try again later.",
            )
        cache.incr(rl_key, expire=LOGIN_RATE_LIMIT_SECONDS)

    user = crud.user.get_by_email(db, email=email)
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
        )
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )
        db.commit()
        send_password_reset_email(email_to=user.email, token=raw_token, db=db)
        log_event(
            db,
            user_id=user.id,
            event_type="PASSWORD_RESET_REQUESTED",
            ip_address=get_client_ip(request),
        )
        db.commit()

    return {"msg": "If that email is registered, a password recovery link has been sent."}


@router.post("/reset-password/", response_model=Msg)
def reset_password(
    payload: ResetPassword,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Reset password using a valid single-use reset token (Server Mode only).
    """
    if settings.DEPLOYMENT_MODE == "desktop":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password recovery is not supported in Desktop mode.",
        )

    ip_address = get_client_ip(request)
    cache = get_cache_client()
    if cache:
        rl_key = f"pwd_reset_attempts:{ip_address}"
        attempts = int(cache.get(rl_key) or 0)
        if attempts >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many password reset attempts. Please try again later.",
            )
        cache.incr(rl_key, expire=LOGIN_RATE_LIMIT_SECONDS)

    if settings.ENVIRONMENT.lower() == "production" and not resolve_smtp_config(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email service is not configured. Please configure SMTP in Admin -> System Maintenance.",
        )

    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    reset_rec = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not reset_rec or reset_rec.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used password reset token.",
        )
    exp = (
        reset_rec.expires_at
        if reset_rec.expires_at.tzinfo
        else reset_rec.expires_at.replace(tzinfo=timezone.utc)
    )
    if exp < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user = crud.user.get(db, id=reset_rec.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    user.hashed_password = security.get_password_hash(payload.new_password)
    reset_rec.is_used = True
    db.add(user)
    db.add(reset_rec)
    log_event(
        db,
        user_id=user.id,
        event_type="PASSWORD_RESET_COMPLETED",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"msg": "Password updated successfully"}


@router.post("/verify-email-change", response_model=Msg)
def verify_email_change(
    payload: EmailChangeConfirm,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Verify a pending login email change token and activate the new email.
    """
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    token_rec = (
        db.query(EmailChangeToken)
        .filter(EmailChangeToken.token_hash == token_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not token_rec or token_rec.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used email verification token.",
        )
    exp = (
        token_rec.expires_at
        if token_rec.expires_at.tzinfo
        else token_rec.expires_at.replace(tzinfo=timezone.utc)
    )
    if exp < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email verification token has expired.",
        )

    existing = crud.user.get_by_email(db, email=token_rec.new_email)
    if existing and existing.id != token_rec.user_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is already in use.",
        )

    user = crud.user.get(db, id=token_rec.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    old_email = user.email
    user.email = token_rec.new_email
    token_rec.is_used = True
    db.add(user)
    db.add(token_rec)
    log_event(
        db,
        user_id=user.id,
        event_type="EMAIL_CHANGE_COMPLETED",
        ip_address=get_client_ip(request),
        details={"old_email": old_email, "new_email": token_rec.new_email},
    )
    db.commit()
    return {"msg": "Login email updated successfully"}


@router.get("/sync-tokens", response_model=List[SyncTokenResponse])
def list_sync_tokens(
    db: Session = Depends(get_db),
    current_user: user_model.User = Depends(get_current_active_user),
):
    """List scoped browser-extension sync tokens for the current user."""
    return (
        db.query(UserSyncToken)
        .filter(UserSyncToken.user_id == current_user.id)
        .order_by(UserSyncToken.created_at.desc())
        .all()
    )


@router.post(
    "/sync-tokens",
    response_model=SyncTokenCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_sync_token(
    token_in: SyncTokenCreate,
    db: Session = Depends(get_db),
    current_user: user_model.User = Depends(get_current_active_user),
):
    """Create a scoped, revocable browser-extension sync token (returned once)."""
    raw_token = f"as_sync_{secrets.token_urlsafe(32)}"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = (
        now + timedelta(days=token_in.expires_in_days)
        if token_in.expires_in_days
        else None
    )
    sync_tok = UserSyncToken(
        user_id=current_user.id,
        name=token_in.name.strip(),
        token_hash=token_hash,
        token_prefix=raw_token[:14],
        scope="import:write",
        expires_at=expires_at,
    )
    db.add(sync_tok)
    db.commit()
    db.refresh(sync_tok)
    return SyncTokenCreatedResponse(
        id=sync_tok.id,
        name=sync_tok.name,
        token_prefix=sync_tok.token_prefix,
        scope=sync_tok.scope,
        last_used_at=sync_tok.last_used_at,
        expires_at=sync_tok.expires_at,
        revoked_at=sync_tok.revoked_at,
        created_at=sync_tok.created_at,
        raw_token=raw_token,
    )


@router.delete("/sync-tokens/{token_id}", response_model=Msg)
def revoke_sync_token(
    token_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: user_model.User = Depends(get_current_active_user),
):
    """Revoke an existing browser-extension sync token."""
    sync_tok = (
        db.query(UserSyncToken)
        .filter(UserSyncToken.id == token_id, UserSyncToken.user_id == current_user.id)
        .first()
    )
    if not sync_tok:
        raise HTTPException(status_code=404, detail="Sync token not found")
    if sync_tok.revoked_at is None:
        sync_tok.revoked_at = datetime.now(timezone.utc)
        db.add(sync_tok)
        db.commit()
    return {"msg": "Sync token revoked"}
