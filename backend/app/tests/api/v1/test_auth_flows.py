from datetime import datetime, timedelta, timezone
from typing import Callable, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.models.audit_log import AuditLog
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_password_recovery_and_reset_flow(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if settings.DEPLOYMENT_MODE == "desktop":
        resp = client.post("/api/v1/auth/password-recovery/nobody@example.com")
        assert resp.status_code == 400
        return

    user, old_password = create_random_user(db)
    sent_tokens: list[str] = []

    def _capture_reset_email(*, email_to: str, token: str, **kwargs: object) -> bool:
        assert email_to == user.email
        sent_tokens.append(token)
        return True

    monkeypatch.setattr(
        "app.api.v1.endpoints.auth.send_password_reset_email", _capture_reset_email
    )

    # Non-existent email returns 200 to prevent enumeration
    non_exist = client.post("/api/v1/auth/password-recovery/doesnotexist@example.com")
    assert non_exist.status_code == 200
    assert len(sent_tokens) == 0

    # Valid user sends reset token
    rec_resp = client.post(f"/api/v1/auth/password-recovery/{user.email}")
    assert rec_resp.status_code == 200
    assert len(sent_tokens) == 1
    raw_token = sent_tokens[0]

    # Reset password succeeds
    new_password = "NewSecurePassword1!"
    reset_resp = client.post(
        "/api/v1/auth/reset-password/",
        json={"token": raw_token, "new_password": new_password},
    )
    assert reset_resp.status_code == 200

    # Token is single-use
    reuse_resp = client.post(
        "/api/v1/auth/reset-password/",
        json={"token": raw_token, "new_password": "AnotherPassword1!"},
    )
    assert reuse_resp.status_code == 400

    # Old password fails, new password succeeds
    old_login = client.post(
        "/api/v1/auth/login",
        data={"username": user.email, "password": old_password},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        data={"username": user.email, "password": new_password},
    )
    assert new_login.status_code == 200


def test_email_change_request_and_verification_flow(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)

    if settings.DEPLOYMENT_MODE == "desktop":
        resp = client.post(
            "/api/v1/users/me/email-change-request",
            headers=headers,
            json={"new_email": "new@example.com", "current_password": password},
        )
        assert resp.status_code in (400, 404)
        return

    sent_tokens: list[str] = []

    def _capture_verify_email(*, email_to: str, token: str, **kwargs: object) -> bool:
        sent_tokens.append(token)
        return True

    monkeypatch.setattr(
        "app.api.v1.endpoints.users.send_email_change_verification",
        _capture_verify_email,
    )

    # Production without SMTP_HOST should return 503 instead of claiming email was sent
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    no_smtp_resp = client.post(
        "/api/v1/users/me/email-change-request",
        headers=headers,
        json={"new_email": "nosmtp@example.com", "current_password": password},
    )
    assert no_smtp_resp.status_code == 503
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")

    # Wrong password rejected
    bad_pw = client.post(
        "/api/v1/users/me/email-change-request",
        headers=headers,
        json={"new_email": "updated@example.com", "current_password": "WrongPassword1!"},
    )
    assert bad_pw.status_code == 400

    new_email = f"updated_{user.id.hex[:8]}@example.com"
    req_resp = client.post(
        "/api/v1/users/me/email-change-request",
        headers=headers,
        json={"new_email": new_email, "current_password": password},
    )
    assert req_resp.status_code == 200
    assert len(sent_tokens) == 1

    # Old email remains active before verification
    me_before = client.get("/api/v1/users/me", headers=headers)
    assert me_before.status_code == 200
    assert me_before.json()["email"] == user.email

    # Verify new email
    verify_resp = client.post(
        "/api/v1/auth/verify-email-change",
        json={"token": sent_tokens[0]},
    )
    assert verify_resp.status_code == 200

    # Can now log in with new email
    new_login = client.post(
        "/api/v1/auth/login",
        data={"username": new_email, "password": password},
    )
    assert new_login.status_code == 200

    # Audit log recorded both request and completion
    events = {
        row.event_type
        for row in db.query(AuditLog).filter(AuditLog.user_id == user.id).all()
    }
    assert "EMAIL_CHANGE_REQUESTED" in events
    assert "EMAIL_CHANGE_COMPLETED" in events


def test_sliding_window_session_refresh(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, _ = create_random_user(db)
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 60)
    monkeypatch.setattr(settings, "SLIDING_SESSION_THRESHOLD_MINUTES", 30)

    fresh_token = security.create_access_token(
        subject=user.email, expires_delta=timedelta(minutes=60)
    )
    # Fresh token (60m remaining >= 30m threshold) should NOT emit X-Refreshed-Token
    fresh_me = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {fresh_token}"},
    )
    assert fresh_me.status_code == 200
    assert "x-refreshed-token" not in {k.lower() for k in fresh_me.headers.keys()}

    # Short-lived token (30s remaining < 30m threshold) SHOULD emit X-Refreshed-Token
    near_expiry_token = security.create_access_token(
        subject=user.email, expires_delta=timedelta(seconds=30)
    )
    refreshed_me = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {near_expiry_token}"},
    )
    assert refreshed_me.status_code == 200
    new_token = refreshed_me.headers.get("X-Refreshed-Token")
    assert new_token is not None
    assert new_token != near_expiry_token

    # Newly issued token works and has full expiry
    payload = security.decode_access_token(new_token)
    assert payload["sub"] == user.email
    assert payload["exp"] > int(datetime.now(timezone.utc).timestamp()) + 600


def test_admin_smtp_config_encrypted_at_rest(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    from app.models.auth_token import SmtpConfig

    admin, admin_pw = create_random_user(db, is_admin=True)
    headers = get_auth_headers(admin.email, admin_pw)

    put_resp = client.put(
        "/api/v1/system/smtp",
        headers=headers,
        json={
            "provider": "gmail",
            "host": "smtp.gmail.com",
            "port": 587,
            "username": "admin@gmail.com",
            "password": "my-secret-app-password",
            "use_tls": True,
            "use_ssl": False,
            "from_email": "admin@gmail.com",
            "from_name": "ArthSaarthi",
        },
    )
    assert put_resp.status_code == 200
    body = put_resp.json()
    assert body["has_password"] is True
    assert "password" not in body
    assert "encrypted_password" not in body

    db_row = db.query(SmtpConfig).first()
    assert db_row is not None
    assert db_row.encrypted_password != "my-secret-app-password"

    get_resp = client.get("/api/v1/system/smtp", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["host"] == "smtp.gmail.com"
    assert get_resp.json()["source"] == "database"
