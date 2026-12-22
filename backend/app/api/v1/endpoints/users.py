import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.core.dependencies import get_current_active_user, get_current_admin_user
from app.core.email import resolve_smtp_config, send_email_change_verification
from app.db.session import get_db
from app.models.auth_token import EmailChangeToken
from app.models.user import User as UserModel
from app.schemas.msg import Msg
from app.schemas.user import (
    EmailChangeRequest,
    User,
    UserCreate,
    UserUpdate,
    UserUpdateMe,
)
from app.services.audit_logger import log_event
from app.utils.ip import get_client_ip

router = APIRouter()


@router.get("/me", response_model=User)
def read_user_me(current_user: UserModel = Depends(get_current_active_user)):
    """
    Get current user.
    """
    return current_user


@router.put("/me", response_model=User)
def update_user_me(
    user_in: UserUpdateMe,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_active_user),
):
    """
    Update the current user's profile information.
    """
    updated_user = crud.user.update_me(db=db, db_obj=current_user, obj_in=user_in)
    db.commit()
    db.refresh(updated_user)
    return updated_user


@router.post("/me/email-change-request", response_model=Msg)
def request_email_change(
    payload: EmailChangeRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_active_user),
):
    """
    Request a login email change with current password confirmation.
    The current email remains active until the new email is verified.
    """
    if settings.DEPLOYMENT_MODE == "desktop":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email change is not supported in Desktop mode.",
        )

    if settings.ENVIRONMENT.lower() == "production" and not resolve_smtp_config(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email service is not configured. Please configure SMTP in Admin -> System Maintenance.",
        )

    if not security.verify_password(
        payload.current_password, current_user.hashed_password
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect current password.",
        )

    if payload.new_email.lower() == current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email must be different from your current email.",
        )

    if crud.user.get_by_email(db, email=payload.new_email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is already registered.",
        )

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(
        hours=settings.EMAIL_CHANGE_TOKEN_EXPIRE_HOURS
    )
    if not send_email_change_verification(
        email_to=payload.new_email, token=raw_token, db=db
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to send verification email. Please check SMTP configuration.",
        )

    db.add(
        EmailChangeToken(
            user_id=current_user.id,
            new_email=payload.new_email,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    log_event(
        db,
        user_id=current_user.id,
        event_type="EMAIL_CHANGE_REQUESTED",
        ip_address=get_client_ip(request),
        details={"new_email": payload.new_email},
    )
    db.commit()

    return {"msg": f"Verification email sent to {payload.new_email}."}


@router.get("/", response_model=List[User])
def list_users(
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_admin_user),
):
    """
    Retrieve a list of all users. (Admin Only)
    """
    users = crud.user.get_multi(db)
    return users


@router.post("/", response_model=User, status_code=status.HTTP_201_CREATED)
def create_user(
    user_in: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_admin_user),
):
    """
    Create a new user. By default, new users are not admins. (Admin Only)
    """
    new_user = crud.user.create(db, obj_in=user_in)
    db.commit()
    db.refresh(new_user)

    log_event(
        db,
        user_id=current_user.id,
        event_type="USER_CREATED",
        ip_address=request.client.host,
        details={
            "created_user_id": str(new_user.id),
            "created_user_email": new_user.email,
        },
    )

    return new_user


@router.get("/{user_id}", response_model=User)
def read_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_admin_user),
):
    """
    Retrieve a user by ID. (Admin Only)
    """
    user = crud.user.get(db, id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.put("/{user_id}", response_model=User)
def update_user(
    user_id: uuid.UUID,
    user_in: UserUpdate,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_admin_user),
):
    """
    Update a user by ID. (Admin Only)
    """
    db_user = crud.user.get(db, id=user_id)
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    updated_user = crud.user.update(db=db, db_obj=db_user, obj_in=user_in)
    db.commit()
    db.refresh(updated_user)
    return updated_user


@router.delete("/{user_id}", response_model=User)
def delete_user(
    user_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_admin_user),
):
    """
    Delete a user by ID. (Admin Only)
    """
    user = crud.user.get(db, id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    # Prevent deleting the admin who is deleting the user.
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete yourself.",
        )

    from app.models.audit_log import AuditLog
    from app.models.capital_loss_ledger import CapitalLossLedger
    from app.models.corporate_action_event import CorporateActionEvent
    from app.models.goal import GoalLink
    from app.models.income import IncomeEntry
    from app.models.risk import UserRiskProfile

    # Preserve audit history without blocking user deletion on FK constraints
    db.query(AuditLog).filter(AuditLog.user_id == user_id).update(
        {"user_id": None}, synchronize_session=False
    )
    # Remove dependent rows lacking SQLAlchemy delete-orphan cascades on User
    for model_cls in (
        UserRiskProfile,
        CapitalLossLedger,
        CorporateActionEvent,
        IncomeEntry,
        GoalLink,
    ):
        db.query(model_cls).filter(model_cls.user_id == user_id).delete(
            synchronize_session=False
        )

    deleted_user = crud.user.remove(db, id=user_id)
    db.commit()

    log_event(
        db,
        user_id=current_user.id,
        event_type="USER_DELETED",
        ip_address=request.client.host if request.client else None,
        details={
            "deleted_user_id": str(deleted_user.id),
            "deleted_user_email": deleted_user.email,
        },
    )

    return deleted_user
