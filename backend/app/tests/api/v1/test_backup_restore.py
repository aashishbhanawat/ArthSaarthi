import json
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import crud, schemas
from app.tests.utils.portfolio import create_test_portfolio
from app.tests.utils.transaction import create_test_transaction
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_backup_restore_flow(client: TestClient, db: Session, get_auth_headers):
    # 1. Setup Data
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)

    portfolio = create_test_portfolio(db, user_id=user.id, name="Test Portfolio")

    # Create a Stock Transaction
    # First create the asset with ISIN
    stock_asset_in = schemas.AssetCreate(
        name="Reliance Industries",
        ticker_symbol="RELIANCE",
        asset_type="STOCK",
        currency="INR",
        isin="INE002A01018",
    )
    crud.asset.create(db, obj_in=stock_asset_in)

    create_test_transaction(
        db,
        portfolio_id=portfolio.id,
        ticker="RELIANCE",
        quantity=10,
        price_per_unit=2000,
        transaction_type="BUY",
        transaction_date=date(2023, 1, 15),
    )

    # Create a Fixed Deposit
    fd_in = schemas.FixedDepositCreate(
        name="Test FD",
        principal_amount=50000,
        interest_rate=7.5,
        start_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        portfolio_id=portfolio.id,
        compounding_frequency="ANNUALLY",
        interest_payout="CUMULATIVE",
    )
    crud.fixed_deposit.create_with_portfolio(db, obj_in=fd_in, user_id=user.id)

    # Create a PPF Asset manually
    ppf_asset_in = schemas.AssetCreate(
        name="My PPF",
        ticker_symbol="PPF-12345",
        asset_type="PPF",
        currency="INR",
        account_number="12345",
        opening_date=date(2020, 4, 1),
    )
    ppf_asset = crud.asset.create(db, obj_in=ppf_asset_in)

    # Create a PPF Transaction
    ppf_tx_in = schemas.TransactionCreate(
        asset_id=ppf_asset.id,
        transaction_type="CONTRIBUTION",
        quantity=10000,
        price_per_unit=1,
        transaction_date=datetime(2023, 4, 1),
    )
    crud.transaction.create_with_portfolio(
        db, obj_in=ppf_tx_in, portfolio_id=portfolio.id
    )

    # Create a Goal linked to Stock Asset
    goal_in = schemas.GoalCreate(
        name="Buy House",
        target_amount=10000000,
        target_date=date(2030, 1, 1),
    )
    goal = crud.goal.create_with_owner(db, obj_in=goal_in, user_id=user.id)
    # Link to Reliance stock
    stock_asset = crud.asset.get_by_ticker(db, ticker_symbol="RELIANCE")
    crud.goal_link.create_with_owner(
        db,
        obj_in=schemas.GoalLinkCreate(goal_id=goal.id, asset_id=stock_asset.id),
        user_id=user.id,
    )

    # 2. Backup
    response = client.get("/api/v1/users/me/backup", headers=headers)
    assert response.status_code == 200
    backup_data = response.json()

    # Verify structure
    assert "metadata" in backup_data
    assert "data" in backup_data
    assert len(backup_data["data"]["portfolios"]) == 1
    assert len(backup_data["data"]["transactions"]) == 2
    assert len(backup_data["data"]["ppf_accounts"]) == 1
    assert len(backup_data["data"]["fixed_deposits"]) == 1

    # Verify Transaction Type mapping
    txs = backup_data["data"]["transactions"]
    ppf_tx = next((t for t in txs if t.get("ppf_account_number") == "12345"), None)
    assert ppf_tx is not None
    assert ppf_tx["transaction_type"] == "PPF_CONTRIBUTION"

    # Verify ISIN for stock transaction
    stock_tx = next((t for t in txs if t.get("ticker_symbol") == "RELIANCE"), None)
    assert stock_tx is not None
    assert stock_tx["isin"] == "INE002A01018"

    # 3. Restore (Wipe and Restore)
    file_content = json.dumps(backup_data).encode("utf-8")
    files = {"file": ("backup.json", file_content, "application/json")}

    response = client.post("/api/v1/users/me/restore", headers=headers, files=files)
    assert response.status_code == 200
    assert response.json()["message"] == "Restore successful"

    # 4. Verify Data Restored
    db.expire_all()
    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user.id)
    assert len(portfolios) == 1
    assert portfolios[0].name == "Test Portfolio"

    transactions = crud.transaction.get_multi_by_portfolio(
        db, portfolio_id=portfolios[0].id
    )
    assert len(transactions) == 2

    # Check PPF transaction
    expected_ppf_ticker = f"PPF-{str(user.id)[:8]}-12345".upper()
    t_ppf = next(
        (t for t in transactions if t.asset.ticker_symbol == expected_ppf_ticker), None
    )
    assert t_ppf is not None
    assert t_ppf.transaction_type == "CONTRIBUTION"
    assert t_ppf.quantity == 10000

    # Verify Goal and Asset Link
    goals = crud.goal.get_multi_by_owner(db, user_id=user.id)
    assert len(goals) == 1
    assert goals[0].name == "Buy House"
    assert len(goals[0].links) == 1
    assert goals[0].links[0].asset is not None
    assert goals[0].links[0].asset.ticker_symbol == "RELIANCE"


def test_backup_restore_shuffled_transactions(
    client: TestClient, db: Session, get_auth_headers
):
    # 1. Setup Data
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)

    portfolio = create_test_portfolio(
        db, user_id=user.id, name="Test Portfolio Shuffled"
    )

    # Create a Stock Asset
    stock_asset_in = schemas.AssetCreate(
        name="Tata Consultancy Services",
        ticker_symbol="TCS",
        asset_type="STOCK",
        currency="INR",
        isin="INE467B01029",
    )
    crud.asset.create(db, obj_in=stock_asset_in)

    # Transaction 1: BUY 10 TCS on 2023-01-01
    create_test_transaction(
        db,
        portfolio_id=portfolio.id,
        ticker="TCS",
        quantity=10,
        price_per_unit=3000,
        transaction_type="BUY",
        transaction_date=date(2023, 1, 1),
    )

    # Transaction 2: SELL 4 TCS on 2023-01-02
    create_test_transaction(
        db,
        portfolio_id=portfolio.id,
        ticker="TCS",
        quantity=4,
        price_per_unit=3100,
        transaction_type="SELL",
        transaction_date=date(2023, 1, 2),
    )

    # Transaction 3: BUY 5 TCS on 2023-01-03
    create_test_transaction(
        db,
        portfolio_id=portfolio.id,
        ticker="TCS",
        quantity=5,
        price_per_unit=3050,
        transaction_type="BUY",
        transaction_date=date(2023, 1, 3),
    )

    # Transaction 4: SELL 8 TCS on 2023-01-04
    create_test_transaction(
        db,
        portfolio_id=portfolio.id,
        ticker="TCS",
        quantity=8,
        price_per_unit=3200,
        transaction_type="SELL",
        transaction_date=date(2023, 1, 4),
    )

    # 2. Backup
    response = client.get("/api/v1/users/me/backup", headers=headers)
    assert response.status_code == 200
    backup_data = response.json()

    transactions = backup_data["data"]["transactions"]
    assert len(transactions) == 4

    # Manually reorder transactions so SELL transactions appear FIRST
    # (i.e. processed before their corresponding BUYs, which would fail if not sorted)
    shuffled_txs = sorted(
        transactions, key=lambda tx: 0 if tx["transaction_type"] == "SELL" else 1
    )
    backup_data["data"]["transactions"] = shuffled_txs

    # 3. Restore (Wipe and Restore)
    file_content = json.dumps(backup_data).encode("utf-8")
    files = {"file": ("backup.json", file_content, "application/json")}

    response = client.post("/api/v1/users/me/restore", headers=headers, files=files)
    assert response.status_code == 200
    assert response.json()["message"] == "Restore successful"

    # 4. Verify Data Restored
    db.expire_all()
    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user.id)
    assert len(portfolios) == 1
    assert portfolios[0].name == "Test Portfolio Shuffled"

    restored_txs = crud.transaction.get_multi_by_portfolio(
        db, portfolio_id=portfolios[0].id
    )
    assert len(restored_txs) == 4


def test_backup_restore_robust_sorting(db: Session):
    from app.services.backup_service import restore_backup

    # 1. Setup Data
    user, _ = create_random_user(db)
    create_test_portfolio(db, user_id=user.id, name="Test Portfolio Robust")

    # Create a Stock Asset
    stock_asset_in = schemas.AssetCreate(
        name="Infosys",
        ticker_symbol="INFY",
        asset_type="STOCK",
        currency="INR",
        isin="INE009A01021",
    )
    crud.asset.create(db, obj_in=stock_asset_in)

    # Prepare backup data with date/datetime objects and mixed case transaction types
    backup_data = {
        "metadata": {"version": "1.2"},
        "data": {
            "portfolios": [
                {"name": "Test Portfolio Robust", "description": "Robust sorting test"}
            ],
            "transactions": [
                # Sell transaction with date object and lowercase "sell"
                # (appears first, but date is later)
                {
                    "portfolio_name": "Test Portfolio Robust",
                    "transaction_type": "sell",
                    "quantity": 5.0,
                    "price_per_unit": 1600.0,
                    "transaction_date": date(2023, 1, 2),
                    "fees": 0.0,
                    "isin": "INE009A01021",
                },
                # Buy transaction with datetime object and mixed case "Buy"
                # (appears second, but date is earlier)
                {
                    "portfolio_name": "Test Portfolio Robust",
                    "transaction_type": "Buy",
                    "quantity": 10.0,
                    "price_per_unit": 1500.0,
                    "transaction_date": datetime(2023, 1, 1, 12, 0),
                    "fees": 0.0,
                    "isin": "INE009A01021",
                },
            ],
        },
    }

    # 2. Call restore_backup directly (programmatic call with datetime/date objects)
    restore_backup(db, user_id=user.id, backup_data=backup_data)

    # 3. Verify
    db.expire_all()
    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user.id)
    assert len(portfolios) == 1
    assert portfolios[0].name == "Test Portfolio Robust"

    restored_txs = crud.transaction.get_multi_by_portfolio(
        db, portfolio_id=portfolios[0].id
    )
    assert len(restored_txs) == 2

    # Verify that BUY transaction was processed first and then SELL transaction
    # Since date is sorted, BUY (2023-01-01) should have been processed before
    # SELL (2023-01-02).
    # And they should both be successfully created in the DB as BUY and SELL.
    buy_tx = next(t for t in restored_txs if t.transaction_type == "BUY")
    sell_tx = next(t for t in restored_txs if t.transaction_type == "SELL")
    assert buy_tx.quantity == 10
    assert sell_tx.quantity == 5


def test_parse_datetime_returns_datetime_not_date():
    from app.services.backup_service import _parse_datetime

    for raw in [
        "2023-01-15",
        "2023-01-15T12:30:00Z",
        date(2023, 1, 15),
        datetime(2023, 1, 15, 12, 30),
    ]:
        parsed = _parse_datetime(raw)
        assert isinstance(parsed, datetime)
        assert parsed.year == 2023
        assert parsed.month == 1
        assert parsed.day == 15

    assert _parse_datetime(None) is None


def test_backup_restore_float_decimal_precision(db: Session):
    from app.services.backup_service import restore_backup

    user, _ = create_random_user(db)
    stock_asset_in = schemas.AssetCreate(
        name="Test MF",
        ticker_symbol="123456",
        asset_type="Mutual Fund",
        currency="INR",
        isin="INF000000001",
    )
    crud.asset.create(db, obj_in=stock_asset_in)

    # 1101.798 as a Python float produces 1101.7980000000000018189894... with Decimal(float)
    # Using Decimal(str(v)) preserves exact 1101.798 so full-redemption SELL succeeds.
    backup_data = {
        "metadata": {"version": "1.2"},
        "data": {
            "portfolios": [{"name": "MF Portfolio", "description": "Precision test"}],
            "transactions": [
                {
                    "portfolio_name": "MF Portfolio",
                    "transaction_type": "BUY",
                    "quantity": 1101.798,
                    "price_per_unit": 100.0,
                    "transaction_date": "2023-01-01",
                    "fees": 0.0,
                    "ticker_symbol": "123456",
                },
                {
                    "portfolio_name": "MF Portfolio",
                    "transaction_type": "SELL",
                    "quantity": 1101.798,
                    "price_per_unit": 120.0,
                    "transaction_date": "2023-06-01",
                    "fees": 0.0,
                    "ticker_symbol": "123456",
                },
            ],
        },
    }

    restore_backup(db, user_id=user.id, backup_data=backup_data)
    db.expire_all()
    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user.id)
    assert len(portfolios) == 1
    restored_txs = crud.transaction.get_multi_by_portfolio(
        db, portfolio_id=portfolios[0].id
    )
    assert len(restored_txs) == 2
