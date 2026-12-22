import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.db.session import get_db
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.schemas.token import TokenPayload

reusable_oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

logger = logging.getLogger(__name__)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(reusable_oauth2),
) -> User:
    try:
        payload = security.decode_access_token(token)
        token_data = TokenPayload(**payload)
    except (JWTError, ValidationError):
        logger.warning("Invalid token received", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    if token_data.jti:
        is_revoked = (
            db.query(RevokedToken.jti)
            .filter(RevokedToken.jti == token_data.jti)
            .first()
            is not None
        )
        if is_revoked:
            logger.warning("Rejected revoked token jti=%s", token_data.jti)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
    try:
        user = crud.user.get_by_email(db, email=token_data.sub)
        if not user:
            logger.warning(f"User not found for email in token: {token_data.sub}")
            raise HTTPException(status_code=404, detail="User not found")
    except RuntimeError as e:
        # This can happen in desktop mode if the app is restarted and the key
        # manager is not yet unlocked by user login.
        if "master key is not loaded" in str(e):
            logger.warning("Could not get user by email, master key not loaded.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Master key not loaded, please log in again.",
            )
        # Re-raise other runtime errors
        raise

    if (
        request is not None
        and token_data.exp
        and not request.url.path.endswith("/auth/logout")
    ):
        now_ts = int(datetime.now(timezone.utc).timestamp())
        remaining_seconds = token_data.exp - now_ts
        effective_threshold_mins = min(
            settings.SLIDING_SESSION_THRESHOLD_MINUTES,
            max(1, settings.ACCESS_TOKEN_EXPIRE_MINUTES / 2),
        )
        threshold_seconds = effective_threshold_mins * 60
        if 0 < remaining_seconds < threshold_seconds:
            request.state.refreshed_token = security.create_access_token(
                subject=user.email,
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            )

    return user


def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


def get_current_admin_user(current_user: User = Depends(get_current_user)):
    """
    Dependency to check if the current user is an admin.
    """
    if not current_user.is_admin:
        logger.warning(
            "Non-admin user %s attempted to access admin-only endpoint.",
            current_user.email,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not an admin user"
        )
    return current_user


async def get_path_portfolio_id(portfolio_id: uuid.UUID) -> Dict[str, uuid.UUID]:
    return {"portfolio_id": portfolio_id}


def get_current_user_for_extension_import(
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(reusable_oauth2),
) -> User:
    """Authenticate either a scoped Extension Sync Token (`as_sync_...`) or a standard JWT."""
    if token.startswith("as_sync_"):
        import hashlib
        from datetime import datetime, timezone

        from app.models.extension_sync import UserSyncToken

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        sync_tok = (
            db.query(UserSyncToken)
            .filter(UserSyncToken.token_hash == token_hash)
            .first()
        )
        now = datetime.now(timezone.utc)
        if not sync_tok or sync_tok.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked sync token",
            )
        if sync_tok.expires_at is not None:
            exp = (
                sync_tok.expires_at
                if sync_tok.expires_at.tzinfo is not None
                else sync_tok.expires_at.replace(tzinfo=timezone.utc)
            )
            if exp < now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Sync token has expired",
                )
        user = crud.user.get(db, id=sync_tok.user_id)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sync token user not found or inactive",
            )
        sync_tok.last_used_at = now
        db.add(sync_tok)
        db.commit()
        return user
    return get_current_user(request=request, db=db, token=token)
