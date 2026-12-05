import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit_log import AuditLog
from app.models.user import User as UserModel


def test_get_status_setup_needed(client: TestClient):
    response = client.get("/api/v1/auth/status")
    assert response.status_code == 200
    assert response.json() == {"setup_needed": True}, (
        "Should indicate setup is needed initially"
    )
    assert response.headers["content-type"] == "application/json"


def test_setup_admin_user_success(client: TestClient):
    user_data = {
        "full_name": "Admin User",
        "email": "admin@example.com",
        "password": "ValidPassword123!",
    }
    response = client.post("/api/v1/auth/setup", json=user_data)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == user_data["email"]
    assert data["full_name"] == user_data["full_name"]
    assert "id" in data


def test_get_status_setup_not_needed(client: TestClient):
    # Arrange: Create a user first to ensure setup is not needed.
    user_data = {
        "full_name": "Admin User",
        "email": "admin@example.com",
        "password": "ValidPassword123!",
    }
    client.post("/api/v1/auth/setup", json=user_data)

    # Act
    response = client.get("/api/v1/auth/status")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"setup_needed": False}


def test_setup_admin_user_fails_if_user_exists(client: TestClient):
    # Arrange: Create the first admin user.
    first_user_data = {
        "full_name": "Admin User",
        "email": "admin@example.com",
        "password": "ValidPassword123!",
    }
    client.post("/api/v1/auth/setup", json=first_user_data)

    # Act: Attempt to create a second user.
    second_user_data = {
        "full_name": "Another User",
        "email": "another@example.com",
        "password": "ValidPassword123!",
    }
    response = client.post("/api/v1/auth/setup", json=second_user_data)

    # Assert
    assert response.status_code == 409
    assert response.json() == {"detail": "An admin account already exists."}


def test_login_success_creates_audit_log(
    client: TestClient, db: Session, admin_user_data: dict
):
    # Arrange: Create the user
    user_response = client.post("/api/v1/auth/setup", json=admin_user_data)
    user_id = user_response.json()["id"]

    # Act: Log in
    login_data = {
        "username": admin_user_data["email"],
        "password": admin_user_data["password"],
    }
    response = client.post("/api/v1/auth/login", data=login_data)

    # Assert: Check token and audit log
    assert response.status_code == 200
    token = response.json()
    assert "access_token" in token
    assert token["token_type"] == "bearer"

    log_entry = db.query(AuditLog).filter_by(event_type="USER_LOGIN_SUCCESS").first()
    assert log_entry is not None
    assert str(log_entry.user_id) == user_id
    assert log_entry.ip_address == "testclient"


def test_login_wrong_password_creates_audit_log(
    client: TestClient, db: Session, admin_user_data: dict
):
    # Arrange: Create user
    client.post("/api/v1/auth/setup", json=admin_user_data)

    # Act: Attempt login with wrong password
    login_data = {"username": admin_user_data["email"], "password": "wrongpassword!1"}
    response = client.post("/api/v1/auth/login", data=login_data)

    # Assert: Check response and audit log
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"

    log_entry = db.query(AuditLog).filter_by(event_type="USER_LOGIN_FAILURE").first()
    assert log_entry is not None
    assert log_entry.user_id is None
    assert log_entry.ip_address == "testclient"
    assert log_entry.details["email"] == admin_user_data["email"]


def test_login_nonexistent_user(client: TestClient):
    login_data = {
        "username": "nonexistent@example.com",
        "password": "Password123!",
    }
    response = client.post("/api/v1/auth/login", data=login_data)
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


@pytest.mark.skipif(
    settings.DEPLOYMENT_MODE == "desktop",
    reason="Inactive user concept is not applicable in single-user desktop mode.",
)
def test_login_inactive_user(client: TestClient, db: Session, admin_user_data: dict):
    # Arrange: Create a user
    client.post("/api/v1/auth/setup", json=admin_user_data)
    user_email = admin_user_data["email"]

    # Manually set the user to inactive in the database
    user_in_db = db.query(UserModel).filter(UserModel.email == user_email).first()
    assert user_in_db is not None
    user_in_db.is_active = False
    db.commit()

    # Act: Attempt to log in
    login_data = {
        "username": admin_user_data["email"],
        "password": admin_user_data["password"],
    }
    response = client.post("/api/v1/auth/login", data=login_data)

    # Assert
    assert response.status_code == 401


@pytest.mark.parametrize(
    "password, error_message_part",
    [
        ("weak", "at least 8 characters long"),
        ("NoNumber!", "at least one number"),
        ("nonumber1", "at least one uppercase letter"),
        ("NONUMBER1", "at least one lowercase letter"),
        ("NoSpecial1", "at least one special character"),
    ],
)
def test_setup_admin_user_invalid_password(
    client: TestClient, password: str, error_message_part: str
):
    # Arrange
    user_data = {
        "full_name": "Test User",
        "email": "test@example.com",
        "password": password,
    }

    # Act
    response = client.post("/api/v1/auth/setup", json=user_data)

    # Assert
    assert response.status_code == 422
    assert "detail" in response.json()


@pytest.mark.usefixtures("pre_unlocked_key_manager")
def test_change_password_success(
    client: TestClient, db: Session, get_auth_headers, admin_user_data
):
    """
    Test successfully changing the password for the a user.
    """
    # 1. Arrange: Use the admin user created by the fixtures
    user_email = admin_user_data["email"]
    old_password = admin_user_data["password"]

    # In desktop mode, the first user's password unlocks the key manager. We need
    # to create that user first before we can get a token or change the password.
    client.post("/api/v1/auth/setup", json=admin_user_data)

    headers = get_auth_headers(user_email, old_password)
    new_password = "NewValidPassword123!"
    password_data = {"old_password": old_password, "new_password": new_password}

    # 2. Act: Call the endpoint to change the password.
    response = client.post(
        "/api/v1/auth/me/change-password", headers=headers, json=password_data
    )

    # 3. Assert: Verify the success response.
    if response.status_code != 200:
        print(response.json())
    assert response.status_code == 200
    assert response.json() == {"msg": "Password updated successfully"}

    # 4. Verify the user can log in with the new password.
    login_data = {"username": user_email, "password": new_password}
    login_response = client.post("/api/v1/auth/login", data=login_data)
    assert login_response.status_code == 200


@pytest.mark.usefixtures("pre_unlocked_key_manager")
def test_change_password_incorrect_old_password(
    client: TestClient, db: Session, get_auth_headers, admin_user_data
):
    """
    Test that changing password fails with an incorrect old password.
    """
    # 1. Arrange
    user_email = admin_user_data["email"]
    old_password = admin_user_data["password"]
    client.post("/api/v1/auth/setup", json=admin_user_data)
    headers = get_auth_headers(user_email, old_password)
    password_data = {
        "old_password": "wrongoldpassword",
        "new_password": "NewValidPassword123!",
    }

    # 2. Act
    response = client.post(
        "/api/v1/auth/me/change-password", headers=headers, json=password_data
    )

    # 3. Assert
    assert response.status_code == 400
    assert response.json() == {"detail": "Incorrect old password"}


@pytest.mark.usefixtures("pre_unlocked_key_manager")
@pytest.mark.parametrize(
    "new_password",
    [
        "short",
        "nouppercase1!",
        "NOLOWERCASE1!",
        "NoDigit!",
        "NoSpecialCharacter1",
    ],
)
def test_change_password_invalid_new_password(
    client: TestClient,
    db: Session,
    get_auth_headers,
    admin_user_data,
    new_password: str,
):
    """
    Test that changing password fails with an invalid new password.
    """
    # 1. Arrange
    user_email = admin_user_data["email"]
    old_password = admin_user_data["password"]
    client.post("/api/v1/auth/setup", json=admin_user_data)
    headers = get_auth_headers(user_email, old_password)
    password_data = {"old_password": old_password, "new_password": new_password}

    # 2. Act
    response = client.post(
        "/api/v1/auth/me/change-password", headers=headers, json=password_data
    )

    # 3. Assert
    assert response.status_code == 422


def test_login_rate_limiting(
    client: TestClient, db: Session, admin_user_data: dict, mocker
):
    """
    Test that the login endpoint enforces a rate limit after 5 failed attempts.
    """
    from app.api.v1.endpoints.auth import MAX_LOGIN_ATTEMPTS

    # Mock cache client
    mock_cache = mocker.Mock()
    # Store attempts in a dict to simulate redis
    cache_store = {}

    def mock_get(key):
        return cache_store.get(key)

    def mock_incr(key, expire=None):
        current = cache_store.get(key, 0)
        cache_store[key] = int(current) + 1
        return cache_store[key]

    mock_cache.get.side_effect = mock_get
    mock_cache.incr.side_effect = mock_incr

    mocker.patch("app.api.v1.endpoints.auth.get_cache_client", return_value=mock_cache)

    # Create user
    client.post("/api/v1/auth/setup", json=admin_user_data)

    login_data = {"username": admin_user_data["email"], "password": "wrongpassword!1"}

    # Attempt to login with wrong password multiple times
    for _ in range(MAX_LOGIN_ATTEMPTS):
        response = client.post("/api/v1/auth/login", data=login_data)
        assert response.status_code == 401

    # The next attempt should return 429
    response = client.post("/api/v1/auth/login", data=login_data)
    assert response.status_code == 429
    assert "Too many failed login attempts" in response.json()["detail"]


def test_logout_revokes_token_and_rejects_subsequent_requests(
    client: TestClient, db: Session, admin_user_data: dict
):
    """
    Test that logging out revokes the JWT server-side so subsequent requests
    with that token are rejected with 403, while a fresh login succeeds.
    """
    client.post("/api/v1/auth/setup", json=admin_user_data)
    login_data = {
        "username": admin_user_data["email"],
        "password": admin_user_data["password"],
    }
    login_response = client.post("/api/v1/auth/login", data=login_data)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Token works before logout
    me_response = client.get("/api/v1/users/me", headers=headers)
    assert me_response.status_code == 200

    # Logout revokes the token
    logout_response = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_response.status_code == 200
    assert logout_response.json() == {"msg": "Successfully logged out"}

    # Subsequent protected request with the same token is rejected with 401
    me_after_logout = client.get("/api/v1/users/me", headers=headers)
    assert me_after_logout.status_code == 401

    # Audit log records logout event
    logout_log = db.query(AuditLog).filter_by(event_type="USER_LOGOUT").first()
    assert logout_log is not None

    # Idempotent repeated logout with same token still returns 200
    repeat_logout = client.post("/api/v1/auth/logout", headers=headers)
    assert repeat_logout.status_code == 200

    # Fresh login issues a new valid token
    relogin_response = client.post("/api/v1/auth/login", data=login_data)
    assert relogin_response.status_code == 200
    new_token = relogin_response.json()["access_token"]
    assert new_token != token
    me_after_relogin = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {new_token}"}
    )
    assert me_after_relogin.status_code == 200
