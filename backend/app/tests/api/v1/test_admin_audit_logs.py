from typing import Callable, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.audit_logger import log_event
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_admin_audit_logs_auth_filtering_and_sanitization(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    regular_user, reg_pw = create_random_user(db, is_admin=False)
    admin_user, admin_pw = create_random_user(db, is_admin=True)
    reg_headers = get_auth_headers(regular_user.email, reg_pw)
    admin_headers = get_auth_headers(admin_user.email, admin_pw)

    # Unauthenticated -> 401
    assert client.get("/api/v1/admin/audit-logs/").status_code == 401
    # Non-admin -> 403
    assert (
        client.get("/api/v1/admin/audit-logs/", headers=reg_headers).status_code == 403
    )

    log_event(
        db,
        user_id=regular_user.id,
        event_type="USER_LOGIN_SUCCESS",
        ip_address="10.0.0.42",
        details={"password": "plaintext-should-be-masked", "method": "web"},
    )
    log_event(
        db,
        user_id=admin_user.id,
        event_type="EMAIL_CHANGE_REQUESTED",
        ip_address="10.0.0.99",
        details={"new_email": "next@example.com"},
    )
    db.commit()

    # Admin list + sanitization
    resp = client.get("/api/v1/admin/audit-logs/", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 2
    assert "USER_LOGIN_SUCCESS" in body["event_types"]

    login_entries = [
        e
        for e in body["items"]
        if e["event_type"] == "USER_LOGIN_SUCCESS" and e.get("ip_address") == "10.0.0.42"
    ]
    assert len(login_entries) == 1
    assert login_entries[0]["details"]["password"] == "***"
    assert login_entries[0]["details"]["method"] == "web"
    assert login_entries[0]["user_email"] == regular_user.email

    # Filter by event_type & search
    filtered = client.get(
        "/api/v1/admin/audit-logs/",
        headers=admin_headers,
        params={"event_type": "EMAIL_CHANGE_REQUESTED", "search": "10.0.0.99"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["user_email"] == admin_user.email
