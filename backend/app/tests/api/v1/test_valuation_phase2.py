import io
import uuid
from datetime import date
from decimal import Decimal
from typing import Callable, Dict

import openpyxl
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
from app.services.financial_excel_parser import parse_screener_excel
from app.services.forensics_service import calculate_asset_forensics
from app.services.valuation_service import (
    calculate_asset_valuation,
    detect_sector_playbook,
)
from app.tests.utils.asset import create_test_asset
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def _sample_financials() -> AssetFinancialStatements:
    return AssetFinancialStatements(
        source="SCREENER_EXCEL",
        unit="INR_CR",
        currency="INR",
        annual_pnl=[
            FinancialStatementPeriod(
                period_end="2023-03-31",
                label="2023-03",
                metrics={
                    "revenue": 1000.0,
                    "raw_material_cost": 400.0,
                    "employee_cost": 120.0,
                    "operating_profit": 200.0,
                    "ebitda": 200.0,
                    "depreciation": 30.0,
                    "interest": 10.0,
                    "ebt": 160.0,
                    "tax": 40.0,
                    "net_profit": 120.0,
                    "eps": 12.0,
                    "dividend_amount": 20.0,
                    "historical_price": 180.0,
                },
            ),
            FinancialStatementPeriod(
                period_end="2024-03-31",
                label="2024-03",
                metrics={
                    "revenue": 1200.0,
                    "raw_material_cost": 460.0,
                    "employee_cost": 140.0,
                    "operating_profit": 250.0,
                    "ebitda": 250.0,
                    "depreciation": 35.0,
                    "interest": 10.0,
                    "ebt": 205.0,
                    "tax": 50.0,
                    "net_profit": 155.0,
                    "eps": 15.5,
                    "dividend_amount": 25.0,
                    "historical_price": 230.0,
                },
            ),
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={
                    "revenue": 1450.0,
                    "raw_material_cost": 540.0,
                    "employee_cost": 165.0,
                    "operating_profit": 310.0,
                    "ebitda": 310.0,
                    "depreciation": 40.0,
                    "interest": 8.0,
                    "ebt": 262.0,
                    "tax": 65.0,
                    "net_profit": 197.0,
                    "eps": 19.7,
                    "dividend_amount": 30.0,
                    "historical_price": 300.0,
                },
            ),
        ],
        annual_balance_sheet=[
            FinancialStatementPeriod(
                period_end="2023-03-31",
                label="2023-03",
                metrics={
                    "equity": 600.0,
                    "total_debt": 100.0,
                    "cash_and_equivalents": 80.0,
                    "total_assets": 900.0,
                    "receivables": 120.0,
                    "inventory": 90.0,
                    "other_assets": 200.0,
                    "other_liabilities": 110.0,
                    "fixed_assets": 350.0,
                    "investments": 50.0,
                    "shares_count": 10.0,
                },
            ),
            FinancialStatementPeriod(
                period_end="2024-03-31",
                label="2024-03",
                metrics={
                    "equity": 730.0,
                    "total_debt": 90.0,
                    "cash_and_equivalents": 110.0,
                    "total_assets": 1050.0,
                    "receivables": 135.0,
                    "inventory": 100.0,
                    "other_assets": 230.0,
                    "other_liabilities": 125.0,
                    "fixed_assets": 390.0,
                    "investments": 70.0,
                    "shares_count": 10.0,
                },
            ),
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={
                    "equity": 897.0,
                    "total_debt": 80.0,
                    "cash_and_equivalents": 150.0,
                    "total_assets": 1230.0,
                    "receivables": 150.0,
                    "inventory": 110.0,
                    "other_assets": 260.0,
                    "other_liabilities": 140.0,
                    "fixed_assets": 430.0,
                    "investments": 90.0,
                    "shares_count": 10.0,
                },
            ),
        ],
        annual_cash_flow=[
            FinancialStatementPeriod(
                period_end="2023-03-31",
                label="2023-03",
                metrics={"operating_cash_flow": 160.0, "capex": -60.0, "free_cash_flow": 100.0},
            ),
            FinancialStatementPeriod(
                period_end="2024-03-31",
                label="2024-03",
                metrics={"operating_cash_flow": 200.0, "capex": -70.0, "free_cash_flow": 130.0},
            ),
            FinancialStatementPeriod(
                period_end="2025-03-31",
                label="2025-03",
                metrics={"operating_cash_flow": 250.0, "capex": -80.0, "free_cash_flow": 170.0},
            ),
        ],
    )


def test_detect_sector_playbook_mapping() -> None:
    assert detect_sector_playbook("Financial Services", "Private Sector Bank", {}) == "BANK_NBFC"
    assert detect_sector_playbook("Technology", "IT Consulting & Software", {}) == "IT_TECH"
    assert detect_sector_playbook("Financial Services", "Holding Company", {"investments": 500.0, "total_assets": 800.0}) == "BANK_NBFC"
    assert detect_sector_playbook("Diversified", "Holding Company", {"investments": 500.0, "total_assets": 800.0}) == "HOLDING_CONGLOMERATE"
    assert detect_sector_playbook("Industrials", "Auto Ancillaries", {}) == "MANUFACTURING_CYCLICAL"


def test_valuation_phase2_capm_wacc_reverse_dcf_monte_carlo_and_sensitivity() -> None:
    fundamentals = AssetFundamentals(
        pe_ratio=15.2,
        book_value=89.7,
        beta=1.1,
        market_cap=3_000_000_000,
        shares_outstanding=100_000_000,
        total_debt=800_000_000,
        total_cash=1_500_000_000,
        ebitda=3_100_000_000,
        free_cash_flow=1_700_000_000,
        roe=0.22,
    )
    res = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="ACME",
        currency="INR",
        sector="Industrials",
        industry="Engineering",
        current_price=300.0,
        fundamentals=fundamentals,
        financials=_sample_financials(),
    )
    assert res.playbook == "MANUFACTURING_CYCLICAL"
    assert res.investment_style in ("VALUE", "GROWTH", "BLEND")
    # Historical median P/E from _sample_financials(): median(15.0, 14.84, 15.23) == 15.0
    assert res.assumptions.target_pe == 15.0
    assert res.assumptions.target_ev_ebitda == 12.0
    assert res.wacc_breakdown is not None
    assert res.wacc_breakdown.wacc_pct > 5.0
    assert res.wacc_breakdown.beta_adjusted != 0
    assert res.reverse_dcf is not None
    assert res.reverse_dcf.implied_eps_cagr_pct is not None
    assert res.monte_carlo is not None
    assert res.monte_carlo.simulations == 2000
    assert res.monte_carlo.p10 <= res.monte_carlo.p50 <= res.monte_carlo.p90
    assert len(res.sensitivity_matrix) == 9
    model_names = {m.model_name for m in res.models}
    assert "Graham Growth" in model_names
    assert "Dhandho Owner Earnings" in model_names
    assert "SSGR Intrinsic Value" in model_names
    assert "3 P/E Investable Buy Price" in model_names
    ssgr_m = next(m for m in res.models if m.model_name == "SSGR Intrinsic Value")
    assert 0 < ssgr_m.intrinsic_value < 5000
    assert any(m.startswith("EV/Sales (Rule of 40") for m in model_names)
    assert res.three_pe_principles is not None
    tp = res.three_pe_principles
    assert tp.base_investable_pe == round(100.0 / 7.0, 2)
    assert tp.conservative_eps > 0
    assert tp.maximum_buy_price == round(tp.max_investable_pe * tp.conservative_eps, 2)
    assert tp.current_market_pe == round(300.0 / tp.conservative_eps, 2)
    assert tp.earnings_yield_pct is not None
    assert tp.ey_vs_gsec_gate in ("PASS", "FAIL")


def test_valuation_phase2_bfsi_residual_income_and_conglomerate_sotp() -> None:
    bfsi_fundamentals = AssetFundamentals(
        pe_ratio=16.0,
        book_value=800.0,
        roe=0.17,
        beta=1.05,
    )
    bfsi = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="HDFCBANK",
        currency="INR",
        sector="Financial Services",
        industry="Banks",
        current_price=1650.0,
        fundamentals=bfsi_fundamentals,
        financials=None,
    )
    assert bfsi.playbook == "BANK_NBFC"
    assert bfsi.is_financial_sector is True
    assert any("Residual Income" in m.model_name for m in bfsi.models)

    hold_fundamentals = AssetFundamentals(
        pe_ratio=18.0,
        book_value=500.0,
        shares_outstanding=10_000_000,
        total_debt=0.0,
        total_cash=500_000_000,
        ebitda=200_000_000,
    )
    hold = calculate_asset_valuation(
        asset_id=uuid.uuid4(),
        ticker_symbol="BBTC",
        currency="INR",
        sector="Diversified",
        industry="Holding Company",
        current_price=1800.0,
        fundamentals=hold_fundamentals,
        financials=_sample_financials(),
        holding_discount_pct=40.0,
    )
    assert hold.playbook == "HOLDING_CONGLOMERATE"
    assert any("SOTP" in m.model_name for m in hold.models)


def test_forensics_service_scores_and_common_size_pnl() -> None:
    fundamentals = AssetFundamentals(
        market_cap=30_000_000_000,
        shares_outstanding=100_000_000,
    )
    res = calculate_asset_forensics(
        asset_id=uuid.uuid4(),
        ticker_symbol="ACME",
        sector="Industrials",
        industry="Engineering",
        fundamentals=fundamentals,
        financials=_sample_financials(),
        wacc_pct=11.5,
    )
    assert res.piotroski_score is not None and 0 <= res.piotroski_score <= 9
    assert res.altman_z_score is not None
    assert res.beneish_m_score is not None
    assert res.sloan_sta is not None
    assert res.roic_pct is not None and res.roic_pct > 0
    assert res.ssgr_pct is not None
    assert res.roiic_pct is not None
    assert res.wealth_creation_ratio is not None
    assert len(res.metrics) >= 7
    assert len(res.ratios) >= 4
    ratio_names = {r.name for r in res.ratios}
    assert "Tax Rate %" in ratio_names
    assert "Dividend Payout %" in ratio_names
    assert {b.metric for b in res.valuation_bands} >= {"P/E Ratio", "P/B Ratio"}
    assert len(res.common_size_pnl) == 3
    assert res.common_size_pnl[-1].items_pct["net_profit"] > 0
    assert res.common_size_pnl[-1].items_pct["operating_profit"] > 0


def test_screener_excel_parser_extracts_price_shares_and_granular_costs() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data Sheet"
    ws.append(["COMPANY NAME", "ACME LTD"])
    ws.append(["PROFIT & LOSS"])
    ws.append(["Report Date", date(2024, 3, 31), date(2025, 3, 31)])
    ws.append(["Sales", 1000, 1200])
    ws.append(["Raw Material Cost", 400, 450])
    ws.append(["Employee Cost", 120, 140])
    ws.append(["Other Expenses", 80, 90])
    ws.append(["Depreciation", 30, 35])
    ws.append(["Interest", 10, 8])
    ws.append(["Profit before tax", 160, 200])
    ws.append(["Tax", 40, 50])
    ws.append(["Net profit", 120, 150])
    ws.append(["Dividend Amount", 20, 25])
    ws.append(["BALANCE SHEET"])
    ws.append(["Report Date", date(2024, 3, 31), date(2025, 3, 31)])
    ws.append(["Equity Share Capital", 100, 100])
    ws.append(["Reserves", 500, 625])
    ws.append(["Borrowings", 80, 60])
    ws.append(["Total", 800, 950])
    ws.append(["Net Block", 300, 350])
    ws.append(["Cash & Bank", 50, 80])
    ws.append(["No. of Equity Shares", 10, 10])
    ws.append(["CASH FLOW:"])
    ws.append(["Report Date", date(2024, 3, 31), date(2025, 3, 31)])
    ws.append(["Cash from Operating Activity", 140, 180])
    ws.append(["PRICE:", 210, 260])

    buf = io.BytesIO()
    wb.save(buf)
    records = parse_screener_excel(buf.getvalue(), expected_ticker="ACME")

    pnl_2025 = next(
        r for r in records
        if r["statement_type"] == "PNL" and r["period_end_date"] == date(2025, 3, 31)
    )
    assert pnl_2025["data_json"]["raw_material_cost"] == 450.0
    assert pnl_2025["data_json"]["employee_cost"] == 140.0
    assert pnl_2025["data_json"]["dividend_amount"] == 25.0
    assert pnl_2025["data_json"]["historical_price"] == 260.0

    bs_2025 = next(
        r for r in records
        if r["statement_type"] == "BALANCE_SHEET" and r["period_end_date"] == date(2025, 3, 31)
    )
    assert bs_2025["data_json"]["shares_count"] == 10.0


def test_asset_valuation_forensics_and_thesis_endpoints_with_tenant_isolation(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
    mocker,
) -> None:
    user_a, pass_a = create_random_user(db)
    user_b, pass_b = create_random_user(db)
    headers_a = get_auth_headers(user_a.email, pass_a)
    headers_b = get_auth_headers(user_b.email, pass_b)
    asset = create_test_asset(
        db,
        ticker_symbol="PHASE2TEST",
        name="Phase 2 Test Corp",
    )
    asset.sector = "Industrials"
    db.commit()

    mocker.patch.object(
        financial_data_service,
        "get_current_prices",
        return_value={
            "PHASE2TEST": {
                "current_price": Decimal("300.0"),
                "previous_close": Decimal("295.0"),
            }
        },
    )
    mocker.patch.object(
        financial_data_service,
        "get_asset_fundamentals",
        return_value={
            "pe_ratio": 15.2,
            "book_value": 89.7,
            "beta": 1.1,
            "market_cap": 3_000_000_000.0,
            "shares_outstanding": 100_000_000.0,
            "total_debt": 800_000_000.0,
            "total_cash": 1_500_000_000.0,
            "ebitda": 3_100_000_000.0,
            "free_cash_flow": 1_700_000_000.0,
            "roe": 0.22,
        },
    )
    mocker.patch.object(
        financial_data_service,
        "get_financial_statements",
        return_value=_sample_financials().model_dump(),
    )

    val_resp = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/valuation",
        headers=headers_a,
    )
    assert val_resp.status_code == 200
    val_data = val_resp.json()
    assert val_data["playbook"] == "MANUFACTURING_CYCLICAL"
    assert val_data["wacc_breakdown"] is not None
    assert val_data["monte_carlo"] is not None
    assert len(val_data["sensitivity_matrix"]) == 9

    for_resp = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/forensics",
        headers=headers_a,
    )
    assert for_resp.status_code == 200
    for_data = for_resp.json()
    assert for_data["piotroski_score"] is not None
    assert len(for_data["common_size_pnl"]) >= 3

    put_resp = client.put(
        f"{settings.API_V1_STR}/assets/{asset.id}/thesis",
        headers=headers_a,
        json={
            "playbook_override": "IT_TECH",
            "target_buy_price": 250.0,
            "margin_of_safety_pct": 25.0,
            "thesis_notes": "Strong ROCE compounder.",
            "scenarios_json": {"bull_cagr": 18.0},
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["thesis_notes"] == "Strong ROCE compounder."

    get_a = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/thesis",
        headers=headers_a,
    )
    assert get_a.status_code == 200
    assert get_a.json()["playbook_override"] == "IT_TECH"

    get_b = client.get(
        f"{settings.API_V1_STR}/assets/{asset.id}/thesis",
        headers=headers_b,
    )
    assert get_b.status_code == 200
    assert get_b.json()["thesis_notes"] is None


def test_shareholding_provider_fallback_chain(mocker) -> None:
    from app.schemas.asset_detail import ShareholdingPatternResponse
    from app.services.providers.shareholding_provider import ShareholdingProvider

    provider = ShareholdingProvider(cache_client=None)
    nse_res = ShareholdingPatternResponse(
        source="NSE",
        symbol="RELIANCE",
        latest_period="Sep 2026",
        promoter_pct=50.3,
        public_pct=49.7,
        pledged_pct=0.0,
        pledge_status="SAFE",
    )
    mocker.patch.object(provider, "_fetch_from_nse", return_value=nse_res)
    res1 = provider.get_shareholding_pattern(
        {"ticker_symbol": "RELIANCE", "currency": "INR", "exchange": "NSE"}
    )
    assert res1.source == "NSE"
    assert res1.promoter_pct == 50.3
    assert res1.pledge_status == "SAFE"

    # Fallback NSE -> BSE
    bse_res = ShareholdingPatternResponse(
        source="BSE",
        symbol="500325",
        latest_period="Sep 2026",
        promoter_pct=50.3,
        public_pct=49.7,
        pledged_pct=12.0,
        pledge_status="WATCH",
    )
    mocker.patch.object(provider, "_fetch_from_nse", return_value=None)
    mocker.patch.object(provider, "_fetch_from_bse", return_value=bse_res)
    res2 = provider.get_shareholding_pattern(
        {"ticker_symbol": "RELIANCE", "currency": "INR", "exchange": "BSE"}
    )
    assert res2.source == "BSE"
    assert res2.pledge_status == "WATCH"

    # Fallback -> yfinance for USD stock
    yf_res = ShareholdingPatternResponse(
        source="YFINANCE",
        symbol="AAPL",
        latest_period="Latest",
        promoter_pct=0.07,
        fii_pct=61.5,
        public_pct=38.43,
        pledge_status="N/A",
    )
    mocker.patch.object(provider, "_fetch_from_yfinance", return_value=yf_res)
    res3 = provider.get_shareholding_pattern(
        {"ticker_symbol": "AAPL", "currency": "USD", "exchange": "NASDAQ"}
    )
    assert res3.source == "YFINANCE"
    assert res3.fii_pct == 61.5


def test_insider_trading_pit_summary(mocker) -> None:
    from app.schemas.asset_detail import InsiderTradeItem, InsiderTradingSummary
    from app.services.providers.shareholding_provider import ShareholdingProvider

    provider = ShareholdingProvider(cache_client=None)
    pit_res = InsiderTradingSummary(
        source="NSE",
        net_sentiment="NET_BUYING",
        buy_count=2,
        sell_count=0,
        net_value=25_000_000.0,
        recent_trades=[
            InsiderTradeItem(
                date="10-Dec-2026",
                person="Promoter Entity",
                category="Promoter Group",
                transaction_type="Buy",
                shares=10000.0,
                value=25_000_000.0,
                mode="Market Purchase",
            )
        ],
    )
    mocker.patch.object(provider, "_fetch_nse_pit", return_value=pit_res)
    res = provider.get_insider_trades({"ticker_symbol": "RELIANCE", "currency": "INR"})
    assert res.source == "NSE"
    assert res.net_sentiment == "NET_BUYING"
    assert res.buy_count == 2
    assert len(res.recent_trades) == 1

    # Verify stale trades outside lookback_days are excluded
    from datetime import timedelta
    recent_dt = (date.today() - timedelta(days=30)).strftime("%d-%b-%Y")
    stale_dt = (date.today() - timedelta(days=500)).strftime("%d-%b-%Y")
    filtered = provider._summarize_pit_rows(
        [
            {
                "acqtoDt": recent_dt,
                "acqName": "Recent Buyer",
                "personCategory": "Promoter Group",
                "tdpTransactionType": "Buy",
                "secAcq": "1000",
                "secVal": "500000",
            },
            {
                "acqtoDt": stale_dt,
                "acqName": "Old Seller",
                "personCategory": "Promoter Group",
                "tdpTransactionType": "Sell",
                "secAcq": "5000",
                "secVal": "2500000",
            },
        ],
        lookback_days=365,
    )
    assert filtered.buy_count == 1
    assert filtered.sell_count == 0
    assert filtered.net_sentiment == "NET_BUYING"
    assert len(filtered.recent_trades) == 1


def test_calculate_asset_risk_metrics() -> None:
    from app.services.risk_service import calculate_asset_risk_metrics

    points = [
        {"date": f"2026-01-{i + 1:02d}", "close": 100.0 + (i % 5) * 2.0 - (i % 3) * 1.5}
        for i in range(40)
    ]
    bench_points = [
        {"date": f"2026-01-{i + 1:02d}", "close": 20000.0 + (i % 4) * 150.0 - (i % 3) * 80.0}
        for i in range(40)
    ]
    res = calculate_asset_risk_metrics(
        points,
        currency="INR",
        vix_label="India VIX",
        vix_value=13.5,
        benchmark_label="Nifty 50",
        benchmark_return_1y_pct=10.0,
        benchmark_points=bench_points,
        beta=1.05,
        market_cap=500_000_000_000.0,
        price_to_book=2.5,
        pe_ratio=16.0,
        roe=0.18,
        asset_growth_pct=10.5,
        institutional_pct=42.0,
    )
    assert res is not None
    assert res.trading_days == 40
    assert res.annualized_return_1y_pct is not None
    assert res.excess_return_1y_pct is not None
    assert res.sortino_ratio_1y is not None
    assert res.calmar_ratio_1y is not None
    assert res.r_squared_pct is not None and 0.0 <= res.r_squared_pct <= 100.0
    assert res.tracking_error_pct is not None and res.tracking_error_pct >= 0.0
    assert res.specific_risk_pct is not None and res.specific_risk_pct >= 0.0
    assert res.ff3_expected_return_pct is not None
    assert res.ff5_expected_return_pct is not None
    assert res.haugen_score is not None and 0 <= res.haugen_score <= 100
    assert res.haugen_signal in ("LOW-VOL QUALITY", "BALANCED", "HIGH-VOL GLAMOUR")
    assert res.annualized_volatility_pct is not None and res.annualized_volatility_pct > 0
    assert res.var_95_1d_pct is not None and res.var_95_1d_pct > 0
    assert res.cvar_95_1d_pct is not None and res.cvar_95_1d_pct >= res.var_95_1d_pct
    assert res.max_drawdown_1y_pct is not None and res.max_drawdown_1y_pct <= 0
    assert res.vix_label == "India VIX"
    assert res.vix_value == 13.5
