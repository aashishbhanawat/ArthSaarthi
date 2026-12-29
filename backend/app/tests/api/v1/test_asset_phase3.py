from typing import Callable, Dict
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset
from app.schemas.asset_detail import (
    AssetFinancialStatements,
    AssetFundamentals,
    FinancialStatementPeriod,
)
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_management_quality_and_expected_return(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, pw = create_random_user(db, is_admin=False)
    headers = get_auth_headers(user.email, pw)

    asset = Asset(
        ticker_symbol="RELIANCE",
        name="Reliance Industries Ltd",
        asset_type="STOCK",
        currency="INR",
        exchange="NSE",
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)

    assert client.get(f"/api/v1/assets/{asset.id}/management-quality").status_code == 401
    assert client.get(f"/api/v1/assets/{asset.id}/expected-return").status_code == 401

    mock_fund = AssetFundamentals(
        pe_ratio=25.0,
        dividend_yield=1.0,
    )
    mock_fin = AssetFinancialStatements(
        annual_pnl=[
            FinancialStatementPeriod(
                label="FY24",
                period_end="2024-03-31",
                metrics={"revenue": 100000.0, "net_profit": 10000.0, "eps": 50.0},
            ),
            FinancialStatementPeriod(
                label="FY25",
                period_end="2025-03-31",
                metrics={"revenue": 115000.0, "net_profit": 12000.0, "eps": 60.0},
            ),
        ],
        annual_balance_sheet=[
            FinancialStatementPeriod(
                label="FY25",
                period_end="2025-03-31",
                metrics={"total_equity": 80000.0},
            )
        ],
    )

    with (
        patch(
            "app.api.v1.endpoints.assets._load_fundamentals_and_financials",
            return_value=(mock_fund, mock_fin),
        ),
        patch(
            "app.api.v1.endpoints.assets.financial_data_service.get_current_prices",
            return_value={"RELIANCE": {"current_price": 1500.0}},
        ),
    ):
        # 1. Management Quality initial GET (all MISSING)
        mq_init = client.get(
            f"/api/v1/assets/{asset.id}/management-quality", headers=headers
        )
        assert mq_init.status_code == 200
        assert mq_init.json()["evaluated_count"] == 0
        assert mq_init.json()["governance_score"] is None

        # 2. Save Annual Report inputs (using amount denominators + percentages)
        mq_save = client.put(
            f"/api/v1/assets/{asset.id}/management-quality",
            headers=headers,
            json={
                "md_remuneration": 180.0,  # 180 / 12000 = 1.5% <= 3% -> PASS
                "independent_directors_pct": 55.0,  # >= 50% -> PASS
                "audit_firm_tier": "BIG4_REPUTED",  # PASS
                "audit_firm_name": "Deloitte",
                "rpt_pct_sales": 7.5,  # 5-10% -> WARN
                "contingent_liabilities": 12000.0,  # 12000 / 80000 = 15% <= 25% -> PASS
                "subsidiaries_count": 8,
                "agm_quality": "STRONG",  # PASS
                "governance_notes": "Clean disclosures at AGM.",
            },
        )
        assert mq_save.status_code == 200
        mq_body = mq_save.json()
        assert mq_body["evaluated_count"] == 6
        assert mq_body["governance_score"] == 92  # (5*100 + 1*50) / 6 = 91.67 -> 92
        statuses = {item["key"]: item["status"] for item in mq_body["items"]}
        assert statuses["md_remuneration_pct_pat"] == "PASS"
        assert statuses["rpt_pct_sales"] == "WARN"
        assert statuses["contingent_liab_pct_nw"] == "PASS"

        # 3. Expected Return: Attractive (>= 15%)
        er_save = client.put(
            f"/api/v1/assets/{asset.id}/expected-return",
            headers=headers,
            json={
                "horizon_years": 5,
                "eps_cagr_pct": 18.0,
                "dividend_yield_pct": 1.2,
                "target_exit_pe": 25.0,
            },
        )
        assert er_save.status_code == 200
        er_body = er_save.json()
        assert er_body["signal"] == "ATTRACTIVE"
        assert er_body["total_expected_return_pct"] > 15.0

        # 4. Expected Return: Unattractive (< 10%) via query override
        er_low = client.get(
            f"/api/v1/assets/{asset.id}/expected-return?horizon_years=5&eps_cagr_pct=5&dividend_yield_pct=0.5&target_exit_pe=18",
            headers=headers,
        )
        assert er_low.status_code == 200
        assert er_low.json()["signal"] == "UNATTRACTIVE"
        assert er_low.json()["total_expected_return_pct"] < 10.0

    # 5. Zero/Negative EPS corner case -> signal N/A cleanly
    zero_fund = AssetFundamentals(
        pe_ratio=None,
        dividend_yield=0.0,
    )
    zero_fin = AssetFinancialStatements(
        annual_pnl=[
            FinancialStatementPeriod(
                label="FY25",
                period_end="2025-03-31",
                metrics={"revenue": 115000.0, "net_profit": -500.0, "eps": -5.0},
            )
        ]
    )
    with (
        patch(
            "app.api.v1.endpoints.assets._load_fundamentals_and_financials",
            return_value=(zero_fund, zero_fin),
        ),
        patch(
            "app.api.v1.endpoints.assets.financial_data_service.get_current_prices",
            return_value={"RELIANCE": {"current_price": 1500.0}},
        ),
    ):
        er_na = client.get(
            f"/api/v1/assets/{asset.id}/expected-return", headers=headers
        )
        assert er_na.status_code == 200
        assert er_na.json()["signal"] == "N/A"
