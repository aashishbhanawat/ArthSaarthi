import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import crud, schemas
from app.core.config import settings
from app.models.market_news import MarketNewsArticle
from app.services.financial_data_service import (
    FinancialDataService,
    financial_data_service,
)
from app.tests.utils.asset import create_test_asset
from app.tests.utils.portfolio import create_test_portfolio
from app.tests.utils.transaction import create_test_transaction
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_get_asset_detail_equity_success(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    portfolio = create_test_portfolio(db, user_id=user.id, name="Core Equity")
    asset = create_test_asset(db, ticker_symbol="RELIANCE", currency="INR")

    create_test_transaction(
        db=db,
        portfolio_id=portfolio.id,
        asset_id=asset.id,
        transaction_type="BUY",
        quantity=Decimal("10"),
        price_per_unit=Decimal("1200.0"),
        transaction_date=date(2025, 1, 10),
    )

    wl = crud.watchlist.create_with_user(
        db, obj_in=schemas.WatchlistCreate(name="Favorites"), user_id=user.id
    )
    crud.watchlist_item.create_with_watchlist_and_user(
        db,
        obj_in=schemas.WatchlistItemCreate(asset_id=asset.id),
        watchlist_id=wl.id,
        user_id=user.id,
    )

    article = MarketNewsArticle(
        id=str(uuid.uuid4()),
        title="Reliance Q2 Results",
        summary="Strong retail growth.",
        url=f"https://example.com/{uuid.uuid4()}",
        source="NSE",
        category="RESULT",
        published_at=datetime.now(timezone.utc),
        symbols=["RELIANCE"],
        sentiment="POSITIVE",
    )
    db.add(article)
    db.commit()

    mocker.patch.object(
        financial_data_service,
        "get_current_prices",
        return_value={
            "RELIANCE": {
                "current_price": Decimal("1350.0"),
                "previous_close": Decimal("1320.0"),
            }
        },
    )
    mocker.patch.object(
        financial_data_service,
        "get_asset_fundamentals",
        return_value={"pe_ratio": 22.5, "week_52_high": 200.0, "week_52_low": 120.0},
    )
    mocker.patch.object(
        financial_data_service,
        "get_financial_statements",
        return_value={
            "source": "yfinance",
            "unit": "RAW",
            "currency": "INR",
            "annual_pnl": [
                {
                    "period_end": "2026-03-31",
                    "label": "2026-03",
                    "metrics": {"revenue": 1000.0, "net_profit": 150.0},
                }
            ],
            "quarterly_pnl": [],
            "annual_balance_sheet": [],
            "annual_cash_flow": [],
        },
    )
    mocker.patch.object(
        financial_data_service,
        "get_delivery_data",
        return_value=[
            {
                "date": "2026-12-07",
                "traded_qty": 1000000,
                "delivery_qty": 550000,
                "delivery_pct": 55.0,
            }
        ],
    )
    mocker.patch.object(
        financial_data_service,
        "get_corporate_events",
        return_value=[
            {"date": "2025-08-15", "event_type": "DIVIDEND", "value": 10.0}
        ],
    )

    res = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["asset"]["ticker_symbol"] == "RELIANCE"
    assert Decimal(data["quote"]["current_price"]) == Decimal("1350.0")
    assert Decimal(data["quote"]["day_change"]) == Decimal("30.0")
    assert data["fundamentals"]["pe_ratio"] == 22.5
    assert len(data["delivery_trend"]) == 1
    assert data["delivery_trend"][0]["delivery_pct"] == 55.0
    assert len(data["corporate_events"]) == 1
    assert data["financials"]["annual_pnl"][0]["metrics"]["revenue"] == 1000.0
    assert data["user_position"]["in_watchlist"] is True
    assert Decimal(data["user_position"]["total_quantity"]) == Decimal("10")
    assert Decimal(data["user_position"]["unrealized_pnl"]) == Decimal("1500.0")
    assert len(data["recent_news"]) == 1
    assert data["recent_news"][0]["title"] == "Reliance Q2 Results"


def test_get_asset_detail_mutual_fund(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = crud.asset.create(
        db,
        obj_in=schemas.AssetCreate(
            ticker_symbol="100033",
            name="Mock Large Cap Fund",
            asset_type="Mutual Fund",
            currency="INR",
            exchange="AMFI",
        ),
    )
    db.commit()

    mocker.patch.object(
        financial_data_service,
        "get_current_prices",
        return_value={"100033": {"current_price": Decimal("58.98"), "previous_close": Decimal("58.50")}},
    )
    mocker.patch.object(
        financial_data_service,
        "get_asset_fundamentals",
        return_value={"fund_house": "Mock AMC", "scheme_category": "Large Cap Fund"},
    )
    mocker.patch.object(financial_data_service, "get_financial_statements", return_value=None)
    mocker.patch.object(financial_data_service, "get_delivery_data", return_value=[])
    mocker.patch.object(financial_data_service, "get_corporate_events", return_value=[])

    res = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers
    )
    assert res.status_code == 200
    data = res.json()
    assert data["fundamentals"]["scheme_category"] == "Large Cap Fund"
    assert data["financials"] is None
    assert data["delivery_trend"] == []


def test_get_asset_detail_non_market_fd_graceful(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = crud.asset.create(
        db,
        obj_in=schemas.AssetCreate(
            ticker_symbol="FD-HDFC-001",
            name="HDFC Fixed Deposit",
            asset_type="FIXED_DEPOSIT",
            currency="INR",
        ),
    )
    db.commit()

    res = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers
    )
    assert res.status_code == 200
    data = res.json()
    assert data["fundamentals"] is None
    assert data["financials"] is None
    assert data["delivery_trend"] == []


def test_get_asset_detail_tenant_isolation(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user_a, pass_a = create_random_user(db)
    user_b, _ = create_random_user(db)
    headers_a = get_auth_headers(user_a.email, pass_a)

    portfolio_b = create_test_portfolio(db, user_id=user_b.id, name="User B Portfolio")
    asset = create_test_asset(db, ticker_symbol="TCS", currency="INR")
    create_test_transaction(
        db=db,
        portfolio_id=portfolio_b.id,
        asset_id=asset.id,
        transaction_type="BUY",
        quantity=Decimal("25"),
        price_per_unit=Decimal("3500.0"),
        transaction_date=date(2025, 2, 1),
    )

    res = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers_a
    )
    assert res.status_code == 200
    assert res.json()["user_position"] is None


def test_get_asset_detail_not_found_and_unauthorized(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    random_id = uuid.uuid4()

    assert (
        client.get(f"{settings.API_V1_STR}/assets/{random_id}/detail").status_code
        == 401
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/assets/{random_id}/detail", headers=headers
        ).status_code
        == 404
    )


def test_get_asset_history_ranges_and_validation(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = create_test_asset(db, ticker_symbol="AAPL", currency="USD")

    mocker.patch.object(
        financial_data_service,
        "get_historical_ohlcv",
        return_value=[
            {"date": "2026-01-01", "open": 170.0, "high": 175.0, "low": 169.0, "close": 174.0, "volume": 100000},
            {"date": "2026-12-01", "open": 175.0, "high": 180.0, "low": 174.0, "close": 179.0, "volume": 120000},
        ],
    )

    for r in ("1M", "1Y", "ALL"):
        res = client.get(
            f"{settings.API_V1_STR}/assets/{asset.id}/history?range={r}",
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["range"] == r
        assert body["currency"] == "USD"
        assert len(body["points"]) == 2
        assert body["points"][0]["volume"] == 100000

    bad = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/history?range=10Y",
        headers=headers,
    )
    assert bad.status_code == 422


def test_upstox_empty_falls_back_to_yfinance_ohlcv(mocker) -> None:
    service = FinancialDataService(cache_client=None)
    mocker.patch.object(
        service.upstox_provider, "get_historical_ohlcv", return_value=[]
    )
    yf_spy = mocker.patch.object(
        service.yfinance_provider,
        "get_historical_ohlcv",
        return_value=[
            {
                "date": "2026-12-01",
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.0,
                "volume": 50000,
            }
        ],
    )

    pts = service.get_historical_ohlcv(
        {
            "ticker_symbol": "RELIANCE",
            "asset_type": "STOCK",
            "exchange": "NSE",
            "currency": "INR",
        },
        date(2026, 11, 1),
        date(2026, 12, 1),
        range_key="1M",
    )
    assert len(pts) == 1
    assert pts[0]["close"] == 104.0
    yf_spy.assert_called_once()


def _build_screener_xlsx(is_bank: bool = False) -> bytes:
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    # Custom user tab that MUST be ignored
    ws_custom = wb.active
    ws_custom.title = "CustomDCF"
    ws_custom.append(["PROFIT & LOSS", "Ignore Me"])
    ws_custom.append(["Narration", datetime(2026, 3, 31)])
    ws_custom.append(["Sales", 999999])

    ws = wb.create_sheet("Data Sheet")
    ws.append(["COMPANY NAME", "HDFC BANK LTD" if is_bank else "RELIANCE INDUSTRIES LTD"])
    ws.append(["PROFIT & LOSS"])
    ws.append(["Narration", datetime(2025, 3, 31), datetime(2026, 3, 31)])
    if is_bank:
        ws.append(["Revenue", 10000, 12000])
        ws.append(["Financing Profit", 3000, 3600])
    else:
        ws.append(["Sales", 50000, 55000])
        ws.append(["Operating Profit", 8000, 9500])
    ws.append(["Net Profit", 4000, 4800])

    ws.append(["QUARTERS"])
    ws.append(["Report Date", datetime(2026, 6, 30), datetime(2026, 9, 30)])
    ws.append(["Revenue" if is_bank else "Sales", 3100, 3300])
    ws.append(["Net Profit", 1200, 1300])

    ws.append(["BALANCE SHEET"])
    ws.append(["Report Date", datetime(2026, 3, 31)])
    ws.append(["Equity Capital", 500])
    ws.append(["Reserves", 4500])
    ws.append(["Borrowing" if is_bank else "Borrowings", 2000])
    if is_bank:
        ws.append(["Deposits", 25000])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_import_screener_excel_ignores_custom_tabs_and_isolates_user(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user_a, pass_a = create_random_user(db)
    user_b, pass_b = create_random_user(db)
    headers_a = get_auth_headers(user_a.email, pass_a)
    headers_b = get_auth_headers(user_b.email, pass_b)

    mocker.patch.object(
        financial_data_service,
        "get_current_prices",
        return_value={"HDFCBANK": {"current_price": Decimal("1600.0"), "previous_close": Decimal("1590.0")}},
    )
    mocker.patch.object(financial_data_service, "get_asset_fundamentals", return_value=None)
    mocker.patch.object(financial_data_service, "get_delivery_data", return_value=[])
    mocker.patch.object(financial_data_service, "get_corporate_events", return_value=[])
    mocker.patch.object(
        financial_data_service,
        "get_financial_statements",
        return_value={"source": "yfinance", "unit": "RAW", "currency": "INR", "annual_pnl": [], "quarterly_pnl": [], "annual_balance_sheet": [], "annual_cash_flow": []},
    )

    asset = create_test_asset(db, ticker_symbol="HDFCBANK", currency="INR")
    xlsx_bytes = _build_screener_xlsx(is_bank=True)

    res = client.post(
        f"{settings.API_V1_STR}/assets/{asset.id}/financials/import",
        headers=headers_a,
        data={"source": "screener"},
        files={
            "file": (
                "HDFCBANK.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["periods_imported"] == 5

    # User A sees uploaded Screener data (INR_CR), NOT CustomDCF's 999999
    detail_a = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers_a
    ).json()
    fin_a = detail_a["financials"]
    assert fin_a["source"] == "SCREENER_EXCEL"
    assert fin_a["unit"] == "INR_CR"
    assert fin_a["annual_pnl"][-1]["metrics"]["revenue"] == 12000.0
    assert fin_a["annual_pnl"][-1]["metrics"]["operating_profit"] == 3600.0
    assert fin_a["annual_balance_sheet"][0]["metrics"]["equity"] == 5000.0
    assert fin_a["annual_balance_sheet"][0]["metrics"]["deposits"] == 25000.0

    # User B does NOT see User A's uploaded Excel data
    detail_b = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/detail", headers=headers_b
    ).json()
    assert detail_b["financials"]["source"] == "yfinance"


def test_import_excel_rejects_non_xlsx(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = create_test_asset(db, ticker_symbol="INFY", currency="INR")

    res = client.post(
        f"{settings.API_V1_STR}/assets/{asset.id}/financials/import",
        headers=headers,
        data={"source": "screener"},
        files={"file": ("data.csv", b"a,b,c", "text/csv")},
    )
    assert res.status_code == 400


def test_import_screener_excel_rejects_mismatched_company(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = create_test_asset(db, ticker_symbol="RELIANCE", currency="INR")
    bank_xlsx = _build_screener_xlsx(is_bank=True)

    res = client.post(
        f"{settings.API_V1_STR}/assets/{asset.id}/financials/import",
        headers=headers,
        data={"source": "screener"},
        files={
            "file": (
                "HDFCBANK.xlsx",
                bank_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res.status_code == 400
    assert "HDFC BANK LTD" in res.json()["detail"]


def test_financial_data_service_get_delivery_data_delegates_to_nse_provider(
    mocker,
) -> None:
    service = FinancialDataService(cache_client=None)
    spy = mocker.patch.object(
        service.nse_provider,
        "get_delivery_data",
        return_value=[{"date": "2026-12-07", "traded_qty": 100, "delivery_qty": 50, "delivery_pct": 50.0}],
    )
    res = service.get_delivery_data(
        {"ticker_symbol": "RELIANCE", "asset_type": "STOCK", "currency": "INR"},
        trading_days=5,
    )
    assert len(res) == 1
    spy.assert_called_once_with("RELIANCE", trading_days=5)


def test_append_ttm_period_sums_last_four_quarters() -> None:
    from app.api.v1.endpoints.assets import _append_ttm_period

    fin = schemas.AssetFinancialStatements(
        source="yfinance",
        unit="RAW",
        currency="INR",
        annual_pnl=[
            schemas.FinancialStatementPeriod(
                period_end="2026-03-31",
                label="2026-03",
                metrics={"revenue": 1000.0, "operating_profit": 200.0, "net_profit": 100.0},
            )
        ],
        quarterly_pnl=[
            schemas.FinancialStatementPeriod(
                period_end=f"2026-{m:02d}-28",
                label=f"2026-{m:02d}",
                metrics={"revenue": 300.0, "operating_profit": 60.0, "net_profit": 30.0},
            )
            for m in (3, 6, 9, 12)
        ],
    )
    _append_ttm_period(fin)
    assert fin.annual_pnl[-1].label == "TTM"
    assert fin.annual_pnl[-1].metrics["revenue"] == 1200.0
    assert fin.annual_pnl[-1].metrics["operating_profit"] == 240.0
    assert fin.annual_pnl[-1].metrics["net_profit"] == 120.0
    assert fin.annual_pnl[-1].metrics["operating_margin_pct"] == 20.0
