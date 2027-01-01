from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Callable, Dict
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset
from app.models.fixed_deposit import FixedDeposit
from app.models.portfolio import Portfolio
from app.models.transaction import Transaction
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def _mock_yf_download(tickers, **kwargs) -> pd.DataFrame:
    dates = pd.date_range(end=datetime(2026, 12, 1), periods=120, freq="B")
    rng = np.random.default_rng(7)
    data = {}
    for idx, t in enumerate(tickers):
        rets = rng.normal(0.0006 + idx * 0.0001, 0.012, size=len(dates))
        data[t] = 100.0 * np.exp(np.cumsum(rets))
    close_df = pd.DataFrame(data, index=dates)
    return pd.concat({"Close": close_df}, axis=1)


def test_portfolio_analytics_single_and_consolidated(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, pw = create_random_user(db, is_admin=False)
    headers = get_auth_headers(user.email, pw)

    p1 = Portfolio(name="Core Equity", user_id=user.id)
    p2 = Portfolio(name="Satellite", user_id=user.id)
    db.add_all([p1, p2])

    a1 = Asset(
        ticker_symbol="RELIANCE",
        name="Reliance Industries",
        asset_type="STOCK",
        currency="INR",
    )
    a2 = Asset(
        ticker_symbol="TCS",
        name="Tata Consultancy Services",
        asset_type="STOCK",
        currency="INR",
    )
    db.add_all([a1, a2])
    db.flush()

    dt = datetime(2026, 1, 15, tzinfo=timezone.utc)
    db.add_all(
        [
            Transaction(
                user_id=user.id,
                portfolio_id=p1.id,
                asset_id=a1.id,
                transaction_type="BUY",
                quantity=20,
                price_per_unit=1100.0,
                transaction_date=dt,
            ),
            Transaction(
                user_id=user.id,
                portfolio_id=p1.id,
                asset_id=a2.id,
                transaction_type="BUY",
                quantity=5,
                price_per_unit=3500.0,
                transaction_date=dt,
            ),
            Transaction(
                user_id=user.id,
                portfolio_id=p2.id,
                asset_id=a1.id,
                transaction_type="BUY",
                quantity=10,
                price_per_unit=1200.0,
                transaction_date=dt,
            ),
        ]
    )
    db.commit()

    assert client.get(f"/api/v1/portfolios/{p1.id}/analytics/diagnostics").status_code == 401

    with patch("app.services.portfolio_optimization_service.yf.download", side_effect=_mock_yf_download):
        # Single portfolio diagnostics with custom benchmark
        diag = client.get(
            f"/api/v1/portfolios/{p1.id}/analytics/diagnostics?benchmark_ticker=^BSESN",
            headers=headers,
        )
        assert diag.status_code == 200
        d_body = diag.json()
        assert d_body["portfolio_scope"] == "Core Equity"
        assert d_body["benchmark_ticker"] == "^BSESN"
        assert set(d_body["included_assets"]) == {"RELIANCE", "TCS"}
        assert d_body["omega_ratio"] is not None
        assert d_body["downside_deviation"] is not None
        assert d_body["tracking_error"] is not None
        assert d_body["twr_annualized"] is not None
        assert d_body["twr_cumulative"] is not None
        assert d_body["mwr_annualized"] is not None

        # Consolidated "all" portfolios merges RELIANCE across p1 + p2
        diag_all = client.get(
            "/api/v1/portfolios/all/analytics/diagnostics", headers=headers
        )
        assert diag_all.status_code == 200
        assert diag_all.json()["portfolio_scope"] == "All Portfolios (Consolidated)"
        assert len(diag_all.json()["included_assets"]) == 2

        # Optimize (HRP)
        opt = client.post(
            f"/api/v1/portfolios/{p1.id}/analytics/optimize",
            headers=headers,
            json={"model": "hrp", "min_weight": 0.1, "max_weight": 0.9},
        )
        assert opt.status_code == 200
        weights = opt.json()["weights"]
        assert abs(sum(w["target_weight"] for w in weights) - 1.0) < 1e-4

        # Infeasible bounds -> 422
        bad_opt = client.post(
            f"/api/v1/portfolios/{p1.id}/analytics/optimize",
            headers=headers,
            json={"model": "max_sharpe", "min_weight": 0.0, "max_weight": 0.3},
        )
        assert bad_opt.status_code == 422

        # Simulate
        sim = client.post(
            f"/api/v1/portfolios/{p1.id}/analytics/simulate",
            headers=headers,
            json={"horizon_years": 2, "num_simulations": 200},
        )
        assert sim.status_code == 200
        assert sim.json()["terminal_p10"] <= sim.json()["terminal_p50"] <= sim.json()["terminal_p90"]

        # Rebalance
        reb = client.post(
            f"/api/v1/portfolios/{p1.id}/analytics/rebalance",
            headers=headers,
            json={"model": "risk_parity", "min_weight": 0.1, "max_weight": 0.9},
        )
        assert reb.status_code == 200
        assert len(reb.json()["trades"]) == 2


def test_fd_excluded_and_mf_routed_to_amfi(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, pw = create_random_user(db, is_admin=False)
    headers = get_auth_headers(user.email, pw)

    p = Portfolio(name="Mixed Portfolio", user_id=user.id)
    db.add(p)
    db.flush()

    stock = Asset(
        ticker_symbol="INFY",
        name="Infosys Ltd",
        asset_type="STOCK",
        currency="INR",
    )
    mf = Asset(
        ticker_symbol="125354",
        name="Axis Small Cap Fund",
        asset_type="MUTUAL_FUND",
        currency="INR",
    )
    db.add_all([stock, mf])
    db.flush()

    fd_row = FixedDeposit(
        name="ICICI Fixed Deposit",
        account_number="60113051501",
        principal_amount=50000,
        interest_rate=7.0,
        start_date=date.today() - timedelta(days=180),
        maturity_date=date.today() + timedelta(days=185),
        portfolio_id=p.id,
        user_id=user.id,
    )
    db.add(fd_row)

    dt = datetime(2026, 1, 15, tzinfo=timezone.utc)
    db.add_all(
        [
            Transaction(
                user_id=user.id,
                portfolio_id=p.id,
                asset_id=stock.id,
                transaction_type="BUY",
                quantity=10,
                price_per_unit=1500.0,
                transaction_date=dt,
            ),
            Transaction(
                user_id=user.id,
                portfolio_id=p.id,
                asset_id=mf.id,
                transaction_type="BUY",
                quantity=100,
                price_per_unit=95.0,
                transaction_date=dt,
            ),
        ]
    )
    db.commit()

    seen_yf_tickers = []

    def _spy_yf_download(tickers, **kwargs) -> pd.DataFrame:
        seen_yf_tickers.extend(tickers)
        return _mock_yf_download(tickers, **kwargs)

    def _mock_amfi_history(assets, start_date, end_date):
        dates = pd.date_range(end=datetime(2026, 12, 1), periods=120, freq="B")
        rng = np.random.default_rng(11)
        out = {}
        for a in assets:
            tkr = a["ticker_symbol"]
            rets = rng.normal(0.0005, 0.009, size=len(dates))
            vals = 100.0 * np.exp(np.cumsum(rets))
            out[tkr] = {
                d.date() if isinstance(d, pd.Timestamp) else date.fromisoformat(str(d)): Decimal(f"{v:.4f}")
                for d, v in zip(dates, vals)
            }
        return out

    with (
        patch("app.services.portfolio_optimization_service.yf.download", side_effect=_spy_yf_download),
        patch(
            "app.services.portfolio_optimization_service.financial_data_service.get_historical_prices",
            side_effect=_mock_amfi_history,
        ),
        patch(
            "app.crud.crud_holding.financial_data_service.get_current_prices",
            return_value={
                "INFY": {"current_price": Decimal("1600.0")},
                "125354": {"current_price": Decimal("110.0")},
            },
        ),
    ):
        resp = client.get(
            f"/api/v1/portfolios/{p.id}/analytics/diagnostics", headers=headers
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "INFY" in body["included_assets"]
        assert "125354" in body["included_assets"]
        assert "60113051501" in body["excluded_assets"]
        assert "60113051501" not in seen_yf_tickers
        assert "125354" not in seen_yf_tickers
        assert set(body["correlation_matrix"]["labels"]) == {
            "INFY",
            "Axis Small Cap Fund",
        }

        # Optimize with Risk-Free / Fixed-Income Sleeve (CAL + Two-Fund Blend)
        opt = client.post(
            f"/api/v1/portfolios/{p.id}/analytics/optimize",
            headers=headers,
            json={"model": "max_sharpe", "min_weight": 0.1, "max_weight": 0.9},
        )
        assert opt.status_code == 200
        opt_body = opt.json()
        assert opt_body["fixed_income_value"] > 0
        assert abs(opt_body["effective_risk_free_rate"] - 0.07) < 1e-4
        assert len(opt_body["capital_allocation_line"]) == 6
        assert 0.0 < opt_body["blended_risk_free_weight"] < 1.0

        # PMPT Max Sortino
        pmpt = client.post(
            f"/api/v1/portfolios/{p.id}/analytics/optimize",
            headers=headers,
            json={"model": "max_sortino", "mar": 0.07, "min_weight": 0.1, "max_weight": 0.9},
        )
        assert pmpt.status_code == 200
        pmpt_body = pmpt.json()
        assert pmpt_body["sortino_ratio"] is not None
        assert pmpt_body["omega_ratio"] is not None
        assert pmpt_body["downside_deviation"] is not None

        # Rebalance with whole_share_equities & cash breakdown
        reb = client.post(
            f"/api/v1/portfolios/{p.id}/analytics/rebalance",
            headers=headers,
            json={
                "model": "max_sharpe",
                "min_weight": 0.1,
                "max_weight": 0.9,
                "whole_share_equities": True,
            },
        )
        assert reb.status_code == 200
        reb_body = reb.json()
        assert reb_body["whole_share_equities"] is True
        assert "gross_trade_cash" in reb_body
        assert "cash_after_fees" in reb_body
        assert "cash_after_fees_and_tax_reserve" in reb_body
        assert (
            abs(
                reb_body["cash_after_fees"]
                - (reb_body["gross_trade_cash"] - reb_body["total_estimated_fees"])
            )
            <= 0.02
        )
        for tr in reb_body["trades"]:
            if tr["ticker"] == "INFY" and tr["action"] != "HOLD":
                assert tr["is_fractional_estimate"] is False
                assert tr["estimated_shares"] == float(int(tr["estimated_shares"]))
