import uuid
from decimal import Decimal
from typing import Callable, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.asset_detail import (
    AssetFinancialStatements,
    AssetFundamentals,
    FinancialStatementPeriod,
)
from app.services.financial_data_service import financial_data_service
from app.services.valuation_service import calculate_asset_valuation
from app.tests.utils.asset import create_test_asset
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_valuation_service_corporate_dcf_and_multiples() -> None:
    fundamentals = AssetFundamentals(
        pe_ratio=20.0,
        book_value=500.0,
        shares_outstanding=100_000_000,
        total_debt=2_000_000_000,
        total_cash=500_000_000,
        ebitda=1_500_000_000,
        free_cash_flow=1_000_000_000,
    )
    financials = AssetFinancialStatements(
        source="SCREENER_EXCEL",
        unit="INR_CR",
        currency="INR",
        annual_pnl=[
            FinancialStatementPeriod(
                period_end="2024-03-31",
                label="2024-03",
                metrics={"revenue": 1000.0, "ebitda": 150.0, "net_profit": 80.0, "eps": 8.0},
            ),
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={"revenue": 1210.0, "ebitda": 180.0, "net_profit": 100.0, "eps": 10.0},
            ),
        ],
        annual_balance_sheet=[
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={"equity": 500.0, "total_debt": 200.0, "cash_and_equivalents": 50.0},
            )
        ],
        annual_cash_flow=[
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={"free_cash_flow": 100.0},
            )
        ],
    )

    res = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="TESTCORP",
        currency="INR",
        sector="Energy",
        current_price=150.0,
        fundamentals=fundamentals,
        financials=financials,
    )
    assert res.is_financial_sector is False
    names = {m.model_name for m in res.models}
    assert "2-Stage DCF (10Y FCFF)" in names
    assert "Graham Number" in names
    assert any("P/E" in n for n in names)
    assert any("EV/EBITDA" in n for n in names)
    assert res.composite_fair_value is not None
    assert res.verdict in ("UNDERVALUED", "FAIRLY_VALUED", "OVERVALUED")


def test_valuation_service_financial_sector_uses_justified_pb() -> None:
    fundamentals = AssetFundamentals(
        pe_ratio=15.0,
        book_value=800.0,
        roe=0.16,
    )
    res = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="HDFCBANK",
        currency="INR",
        sector="Financial Services",
        current_price=1500.0,
        fundamentals=fundamentals,
        financials=None,
    )
    assert res.is_financial_sector is True
    names = {m.model_name for m in res.models}
    assert "Residual Income (ROE ω=0.7)" in names
    assert "2-Stage DCF (10Y FCFF)" not in names


def test_get_asset_valuation_endpoint_with_overrides(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user, password = create_random_user(db)
    headers = get_auth_headers(user.email, password)
    asset = create_test_asset(db, ticker_symbol="INFY", currency="INR")

    mocker.patch.object(
        financial_data_service,
        "get_current_prices",
        return_value={"INFY": {"current_price": Decimal("1500.0"), "previous_close": Decimal("1490.0")}},
    )
    mocker.patch.object(
        financial_data_service,
        "get_asset_fundamentals",
        return_value={
            "pe_ratio": 25.0,
            "book_value": 250.0,
            "shares_outstanding": 4_000_000_000,
            "free_cash_flow": 250_000_000_000,
            "ebitda": 350_000_000_000,
            "total_debt": 50_000_000_000,
            "total_cash": 200_000_000_000,
        },
    )
    mocker.patch.object(financial_data_service, "get_financial_statements", return_value=None)

    res = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/valuation"
        "?growth_rate_pct=12&discount_rate_pct=11&target_pe=22",
        headers=headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["assumptions"]["growth_rate_pct"] == 12.0
    assert body["assumptions"]["discount_rate_pct"] == 11.0
    assert body["assumptions"]["target_pe"] == 22.0
    assert len(body["models"]) >= 3


def test_dcf_withholds_when_capex_missing_and_accepts_override():
    """Missing capex must withhold default DCF (CAPEX_UNAVAILABLE); override=2727 yields 2159.58."""
    import uuid

    from app.schemas.asset_detail import (
        AssetFinancialStatements,
        AssetFundamentals,
        FinancialStatementPeriod,
    )
    from app.services.valuation_service import calculate_asset_valuation

    fundamentals = AssetFundamentals(
        shares_outstanding=4_050_660_035.0,
        market_cap=4_403_067_617_280.0,
        beta=0.02,
    )
    financials = AssetFinancialStatements(
        source="SCREENER_EXCEL",
        unit="INR_CR",
        currency="INR",
        annual_pnl=[
            FinancialStatementPeriod(
                period_end="2026-03-31",
                label="Mar 2026",
                metrics={"revenue": 178650.0, "net_profit": 29440.0, "ebitda": 42280.0},
            )
        ],
        annual_balance_sheet=[
            FinancialStatementPeriod(
                period_end="2026-03-31",
                label="Mar 2026",
                metrics={"total_debt": 9176.0, "cash_and_equivalents": 22201.0, "equity": 97000.0},
            )
        ],
        annual_cash_flow=[
            FinancialStatementPeriod(
                period_end="2026-03-31",
                label="Mar 2026",
                metrics={"operating_cash_flow": 33986.0, "investing_cash_flow": 3546.0},
            )
        ],
    )

    # 1. Missing capex => CAPEX_UNAVAILABLE, no DCF/Monte Carlo/Sensitivity
    res_missing = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="INFY",
        currency="INR",
        sector="Technology",
        current_price=1088.0,
        fundamentals=fundamentals,
        financials=financials,
        growth_rate_pct=11.2,
        discount_rate_pct=10.04,
        terminal_growth_pct=4.5,
    )
    assert res_missing.dcf_status == "CAPEX_UNAVAILABLE"
    assert res_missing.dcf_status_reason is not None
    assert not any("DCF" in m.model_name for m in res_missing.models)
    assert res_missing.monte_carlo is None
    assert res_missing.sensitivity_matrix == []

    # 2. Explicit capex_override=2727 => 33986 - 2727 = 31259 Cr => 2159.58
    res_override = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="INFY",
        currency="INR",
        sector="Technology",
        current_price=1088.0,
        fundamentals=fundamentals,
        financials=financials,
        growth_rate_pct=11.2,
        discount_rate_pct=10.04,
        terminal_growth_pct=4.5,
        capex_override=2727.0,
    )
    assert res_override.dcf_status == "OK"
    dcf_model = next(m for m in res_override.models if m.model_name == "2-Stage DCF (10Y FCFF)")
    assert dcf_model.intrinsic_value == 2159.58
    assert res_override.monte_carlo is not None
    assert len(res_override.sensitivity_matrix) == 9

    # 3. Explicit capex=0.0 in statement => runs DCF normally
    financials.annual_cash_flow[0].metrics["capex"] = 0.0
    res_zero = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="INFY",
        currency="INR",
        sector="Technology",
        current_price=1088.0,
        fundamentals=fundamentals,
        financials=financials,
        growth_rate_pct=11.2,
        discount_rate_pct=10.04,
        terminal_growth_pct=4.5,
    )
    assert res_zero.dcf_status == "OK"
    dcf_zero = next(m for m in res_zero.models if m.model_name == "2-Stage DCF (10Y FCFF)")
    assert dcf_zero.intrinsic_value == 2345.18
