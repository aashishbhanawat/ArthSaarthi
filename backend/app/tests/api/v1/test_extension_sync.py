from datetime import date, timedelta
from typing import Callable, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.tests.utils.asset import create_test_asset
from app.tests.utils.portfolio import create_test_portfolio
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_sync_token_scoping_and_revocation(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    create_test_portfolio(db, user_id=user.id, name="Primary Equity")

    # Create scoped sync token
    create_resp = client.post(
        "/api/v1/auth/sync-tokens",
        headers=headers,
        json={"name": "Chrome Laptop"},
    )
    assert create_resp.status_code == 201
    tok_data = create_resp.json()
    raw_token = tok_data["raw_token"]
    assert raw_token.startswith("as_sync_")

    sync_headers = {"Authorization": f"Bearer {raw_token}"}

    # Sync token works on extension/status
    status_resp = client.get(
        "/api/v1/import-sessions/extension/status?broker_name=zerodha_console",
        headers=sync_headers,
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["last_synced_date"] is None

    # Sync token MUST be rejected on non-extension endpoints
    pf_resp = client.get("/api/v1/portfolios/", headers=sync_headers)
    assert pf_resp.status_code == 403

    # Revoke sync token
    rev_resp = client.delete(
        f"/api/v1/auth/sync-tokens/{tok_data['id']}",
        headers=headers,
    )
    assert rev_resp.status_code == 200

    # Revoked token fails with 401
    status_after = client.get(
        "/api/v1/import-sessions/extension/status?broker_name=zerodha_console",
        headers=sync_headers,
    )
    assert status_after.status_code == 401


def test_extension_incremental_sync_multi_portfolio_and_tenant_isolation(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user_a, pass_a = create_random_user(db)
    user_b, _ = create_random_user(db)
    headers_a = get_auth_headers(user_a.email, pass_a)

    pf_long = create_test_portfolio(db, user_id=user_a.id, name="Long Term")
    pf_swing = create_test_portfolio(db, user_id=user_a.id, name="Swing Trading")
    pf_other = create_test_portfolio(db, user_id=user_b.id, name="Other User")

    asset_infy = create_test_asset(db, ticker_symbol="INFY", name="Infosys Ltd")
    asset_tcs = create_test_asset(db, ticker_symbol="TCS", name="Tata Consultancy")

    tok_resp = client.post(
        "/api/v1/auth/sync-tokens",
        headers=headers_a,
        json={"name": "Work Chrome"},
    )
    sync_headers = {"Authorization": f"Bearer {tok_resp.json()['raw_token']}"}

    trade_date = (date.today() - timedelta(days=5)).isoformat()
    sync_resp = client.post(
        "/api/v1/import-sessions/extension/sync",
        headers=sync_headers,
        json={
            "broker_name": "zerodha_console",
            "default_portfolio_id": str(pf_long.id),
            "transactions": [
                {
                    "transaction_date": trade_date,
                    "ticker_symbol": "INFY",
                    "transaction_type": "BUY",
                    "quantity": 10,
                    "price_per_unit": 1500.0,
                    "fees": 15.0,
                },
                {
                    "transaction_date": trade_date,
                    "ticker_symbol": "TCS",
                    "transaction_type": "BUY",
                    "quantity": 5,
                    "price_per_unit": 3800.0,
                    "fees": 20.0,
                },
            ],
        },
    )
    assert sync_resp.status_code == 201
    session_id = sync_resp.json()["session_id"]

    # Watermark MUST NOT advance before commit
    wm_before = client.get(
        "/api/v1/import-sessions/extension/status?broker_name=zerodha_console",
        headers=sync_headers,
    ).json()
    assert wm_before["last_synced_date"] is None

    # Tenant isolation: assigning a row to User B's portfolio must fail with 403
    bad_commit = client.post(
        f"/api/v1/import-sessions/{session_id}/commit",
        headers=headers_a,
        json={
            "transactions_to_commit": [
                {
                    "transaction_date": trade_date,
                    "ticker_symbol": asset_infy.ticker_symbol,
                    "transaction_type": "BUY",
                    "quantity": 10,
                    "price_per_unit": 1500.0,
                    "fees": 15.0,
                    "portfolio_id": str(pf_other.id),
                }
            ],
            "aliases_to_create": [],
        },
    )
    assert bad_commit.status_code == 403

    # Commit INFY -> pf_long and TCS -> pf_swing in the same session
    good_commit = client.post(
        f"/api/v1/import-sessions/{session_id}/commit",
        headers=headers_a,
        json={
            "transactions_to_commit": [
                {
                    "transaction_date": trade_date,
                    "ticker_symbol": asset_infy.ticker_symbol,
                    "transaction_type": "BUY",
                    "quantity": 10,
                    "price_per_unit": 1500.0,
                    "fees": 15.0,
                    "portfolio_id": str(pf_long.id),
                },
                {
                    "transaction_date": trade_date,
                    "ticker_symbol": asset_tcs.ticker_symbol,
                    "transaction_type": "BUY",
                    "quantity": 5,
                    "price_per_unit": 3800.0,
                    "fees": 20.0,
                    "portfolio_id": str(pf_swing.id),
                },
            ],
            "aliases_to_create": [],
        },
    )
    assert good_commit.status_code == 200
    assert "2 transactions" in good_commit.json()["msg"]

    # Watermark MUST advance to trade_date and recommend 2-day overlap window
    wm_after = client.get(
        "/api/v1/import-sessions/extension/status?broker_name=zerodha_console",
        headers=sync_headers,
    ).json()
    assert wm_after["last_synced_date"] == trade_date
    expected_from = (date.fromisoformat(trade_date) - timedelta(days=2)).isoformat()
    assert wm_after["recommended_from_date"] == expected_from
    assert wm_after["holding_portfolio_hints"]["INFY"] == str(pf_long.id)
    assert wm_after["holding_portfolio_hints"]["TCS"] == str(pf_swing.id)


def test_get_or_create_by_ticker_isin_prefix_finds_existing_ticker_without_isin_col(
    db: Session,
) -> None:
    from app import crud

    existing = create_test_asset(db, ticker_symbol="ISIN:INE721A01013", name="SHRIRAMFIN")
    existing.isin = None
    db.add(existing)
    db.commit()

    found = crud.asset.get_or_create_by_ticker(db, ticker_symbol="ISIN:INE721A01013")
    assert found is not None
    assert found.id == existing.id


def test_commit_sorts_old_to_new_buy_before_sell_and_formats_insufficient_error(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    pf = create_test_portfolio(db, user_id=user.id, name="Trading")
    asset = create_test_asset(db, ticker_symbol="TI", name="Tube Investments")

    tok_resp = client.post(
        "/api/v1/auth/sync-tokens",
        headers=headers,
        json={"name": "Chrome"},
    )
    sync_headers = {"Authorization": f"Bearer {tok_resp.json()['raw_token']}"}
    d_old = (date.today() - timedelta(days=3)).isoformat()
    d_new = (date.today() - timedelta(days=1)).isoformat()

    # Stage SELL before BUY on same day AND newer date before older date
    sync_resp = client.post(
        "/api/v1/import-sessions/extension/sync",
        headers=sync_headers,
        json={
            "broker_name": "zerodha_console",
            "default_portfolio_id": str(pf.id),
            "transactions": [
                {
                    "transaction_date": d_new,
                    "ticker_symbol": "TI",
                    "transaction_type": "SELL",
                    "quantity": 10,
                    "price_per_unit": 3600.0,
                    "fees": 5.0,
                },
                {
                    "transaction_date": d_old,
                    "ticker_symbol": "TI",
                    "transaction_type": "SELL",
                    "quantity": 5,
                    "price_per_unit": 3550.0,
                    "fees": 5.0,
                },
                {
                    "transaction_date": d_old,
                    "ticker_symbol": "TI",
                    "transaction_type": "BUY",
                    "quantity": 15,
                    "price_per_unit": 3500.0,
                    "fees": 10.0,
                },
            ],
        },
    )
    assert sync_resp.status_code == 201
    sid = sync_resp.json()["session_id"]

    # Commit succeeds because BUY on d_old runs before SELL on d_old and SELL on d_new
    commit_ok = client.post(
        f"/api/v1/import-sessions/{sid}/commit",
        headers=headers,
        json={
            "transactions_to_commit": [
                {
                    "transaction_date": d_new,
                    "ticker_symbol": asset.ticker_symbol,
                    "transaction_type": "SELL",
                    "quantity": 10,
                    "price_per_unit": 3600.0,
                    "fees": 5.0,
                },
                {
                    "transaction_date": d_old,
                    "ticker_symbol": asset.ticker_symbol,
                    "transaction_type": "SELL",
                    "quantity": 5,
                    "price_per_unit": 3550.0,
                    "fees": 5.0,
                },
                {
                    "transaction_date": d_old,
                    "ticker_symbol": asset.ticker_symbol,
                    "transaction_type": "BUY",
                    "quantity": 15,
                    "price_per_unit": 3500.0,
                    "fees": 10.0,
                },
            ],
            "aliases_to_create": [],
        },
    )
    assert commit_ok.status_code == 200

    # Now test specific transaction details on insufficient holdings
    sync_bad = client.post(
        "/api/v1/import-sessions/extension/sync",
        headers=sync_headers,
        json={
            "broker_name": "zerodha_console",
            "default_portfolio_id": str(pf.id),
            "transactions": [
                {
                    "transaction_date": d_new,
                    "ticker_symbol": "TI",
                    "transaction_type": "SELL",
                    "quantity": 50,
                    "price_per_unit": 3700.0,
                    "fees": 5.0,
                }
            ],
        },
    )
    bad_sid = sync_bad.json()["session_id"]
    commit_bad = client.post(
        f"/api/v1/import-sessions/{bad_sid}/commit",
        headers=headers,
        json={
            "transactions_to_commit": [
                {
                    "transaction_date": d_new,
                    "ticker_symbol": asset.ticker_symbol,
                    "transaction_type": "SELL",
                    "quantity": 50,
                    "price_per_unit": 3700.0,
                    "fees": 5.0,
                }
            ],
            "aliases_to_create": [],
        },
    )
    assert commit_bad.status_code == 400
    detail = commit_bad.json()["detail"]
    assert f"TI ({d_new} SELL 50.0 @ 3700.0)" in detail
