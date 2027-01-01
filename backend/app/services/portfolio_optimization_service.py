"""Portfolio Analysis, Risk-Return Diagnostics, Convex Optimization, Simulation & Rebalancing."""

import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf
from fastapi import HTTPException
from pyxirr import xirr
from sqlalchemy.orm import Session

from app import crud
from app.cache.factory import get_cache_client
from app.models.asset import Asset
from app.models.portfolio import Portfolio
from app.models.transaction import Transaction
from app.schemas.portfolio_optimization import (
    AssetWeightItem,
    CapitalAllocationPoint,
    CorrelationMatrixData,
    EfficientFrontierPoint,
    FactorExposureSummary,
    MonteCarloRequest,
    MonteCarloStepPoint,
    OptimizationModelType,
    OptimizationRequest,
    OptimizationResponse,
    PortfolioDiagnosticsResponse,
    RebalanceRequest,
    RebalanceResponse,
    RebalanceTradeItem,
    ScenarioShockResult,
    SimulationResponse,
)
from app.services.financial_data_service import financial_data_service
from app.services.portfolio_optimization_math import (
    compute_downside_deviation,
    compute_efficient_frontier,
    compute_ledoit_wolf_cov,
    compute_omega_ratio,
    compute_risk_contributions,
    solve_black_litterman,
    solve_hrp,
    solve_max_omega,
    solve_max_sortino,
    solve_min_cvar,
    solve_min_downside_dev,
    solve_min_variance,
    solve_risk_parity,
    solve_target_return,
)
from app.services.unrealized_tax_service import UnrealizedTaxService

logger = logging.getLogger(__name__)

TRADING_DAYS = 252
_EXCLUDED_FIXED_INCOME = {
    "FD",
    "FIXED_DEPOSIT",
    "FIXED DEPOSIT",
    "RD",
    "RECURRING_DEPOSIT",
    "RECURRING DEPOSIT",
    "PPF",
    "EPF",
    "NPS",
    "BOND",
    "CORPORATE_BOND",
    "GOVERNMENT_BOND",
    "SOVEREIGN_GOLD_BOND",
    "CASH",
}


def _resolve_portfolios(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    portfolio_ids: Optional[List[uuid.UUID]] = None,
) -> Tuple[List[Portfolio], str]:
    """Resolve target portfolio(s), verifying ownership."""
    if portfolio_ids:
        selected = (
            db.query(Portfolio)
            .filter(Portfolio.id.in_(portfolio_ids), Portfolio.user_id == user_id)
            .all()
        )
        if not selected:
            raise HTTPException(status_code=404, detail="No matching portfolios found.")
        scope = (
            selected[0].name
            if len(selected) == 1
            else f"{len(selected)} Selected Portfolios"
        )
        return selected, scope

    if portfolio_id_or_all.lower() == "all":
        all_p = crud.portfolio.get_multi_by_owner(db=db, user_id=user_id)
        if not all_p:
            raise HTTPException(status_code=404, detail="No portfolios found.")
        return all_p, "All Portfolios (Consolidated)"

    try:
        pid = uuid.UUID(portfolio_id_or_all)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid portfolio_id.") from exc

    portfolio = (
        db.query(Portfolio)
        .filter(Portfolio.id == pid, Portfolio.user_id == user_id)
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found.")
    return [portfolio], portfolio.name


def _aggregate_market_holdings(
    db: Session,
    portfolios: List[Portfolio],
    user_id: uuid.UUID,
) -> Tuple[List[Dict[str, Any]], float, List[str], float, Optional[float]]:
    """Aggregate market-linked holdings and fixed-income sleeve across selected portfolios."""
    merged: Dict[uuid.UUID, Dict[str, Any]] = {}
    total_mv = 0.0
    fixed_income_mv = 0.0
    fi_yield_num = 0.0
    fi_yield_den = 0.0
    excluded: List[str] = []

    if len(portfolios) > 1 and len(portfolios) == len(
        crud.portfolio.get_multi_by_owner(db=db, user_id=user_id)
    ):
        summaries = [crud.holding.get_all_portfolios_holdings_and_summary(db, user_id=user_id)]
    else:
        summaries = [
            crud.holding.get_portfolio_holdings_and_summary(db, portfolio_id=p.id)
            for p in portfolios
        ]

    for summary in summaries:
        for h in summary.holdings:
            mv = float(h.current_value or 0.0)
            if mv <= 0:
                continue
            total_mv += mv
            atype = (h.asset_type or "STOCK").upper().strip()
            if atype in _EXCLUDED_FIXED_INCOME or atype.replace("_", " ") in _EXCLUDED_FIXED_INCOME:
                excluded.append(h.ticker_symbol)
                fixed_income_mv += mv
                ir = getattr(h, "interest_rate", None)
                if ir is not None and float(ir) > 0:
                    fi_yield_num += mv * (float(ir) / 100.0)
                    fi_yield_den += mv
                continue

            if h.asset_id in merged:
                merged[h.asset_id]["quantity"] += float(h.quantity or 0.0)
                merged[h.asset_id]["current_value"] += mv
            else:
                merged[h.asset_id] = {
                    "asset_id": h.asset_id,
                    "ticker": h.ticker_symbol,
                    "name": h.asset_name or h.ticker_symbol,
                    "asset_type": atype,
                    "quantity": float(h.quantity or 0.0),
                    "current_value": mv,
                    "current_price": float(h.current_price or 0.0),
                }

    items = sorted(merged.values(), key=lambda x: x["current_value"], reverse=True)
    fi_yield = (fi_yield_num / fi_yield_den) if fi_yield_den > 0 else None
    return items, total_mv, sorted(set(excluded)), fixed_income_mv, fi_yield


def _fetch_price_history(
    db: Session,
    holdings: List[Dict[str, Any]],
    lookback_days: int,
    benchmark_ticker: str = "^NSEI",
) -> Tuple[pd.DataFrame, Optional[pd.Series], List[str]]:
    """Fetch daily adjusted close series via yfinance (cached) and align overlapping dates."""
    if not holdings:
        return pd.DataFrame(), None, []

    asset_ids = [h["asset_id"] for h in holdings]
    assets = db.query(Asset).filter(Asset.id.in_(asset_ids)).all()
    asset_map = {a.id: a for a in assets}

    mf_holdings: List[Dict[str, Any]] = []
    yf_holdings: List[Dict[str, Any]] = []
    yf_symbols: Dict[str, str] = {}
    excluded: List[str] = []

    for h in holdings:
        asset_obj = asset_map.get(h["asset_id"])
        has_yf_override = bool(asset_obj and getattr(asset_obj, "yfinance_ticker", None))
        atype_norm = h["asset_type"].upper().replace("_", " ").strip()

        if atype_norm == "MUTUAL FUND" and not has_yf_override:
            mf_holdings.append(h)
            continue

        sym = asset_obj.yfinance_ticker if has_yf_override else h["ticker"]
        # Guard against unmapped bank/FD/account numbers reaching yfinance
        if not has_yf_override and sym.isdigit() and len(sym) >= 8:
            excluded.append(h["ticker"])
            continue

        if (
            not has_yf_override
            and asset_obj
            and (asset_obj.currency or "INR").upper() == "INR"
            and not sym.endswith((".NS", ".BO"))
            and "." not in sym
            and h["asset_type"] in ("STOCK", "ETF")
        ):
            sym = f"{sym}.NS"

        yf_holdings.append(h)
        yf_symbols[h["ticker"]] = sym

    end_dt = datetime.now(timezone.utc).date()
    start_dt = end_dt - timedelta(days=int(lookback_days * 1.4) + 30)
    valid_cols: Dict[str, pd.Series] = {}

    # 1. Fetch Mutual Fund historical NAVs via AMFI (mfapi.in) instead of yfinance
    if mf_holdings:
        try:
            amfi_payload = [
                {"ticker_symbol": h["ticker"], "asset_type": "MUTUAL_FUND"}
                for h in mf_holdings
            ]
            mf_hist = financial_data_service.get_historical_prices(
                amfi_payload, start_dt, end_dt
            )
            for h in mf_holdings:
                tkr = h["ticker"]
                date_map = mf_hist.get(tkr, {})
                if date_map:
                    s = pd.Series(
                        {pd.Timestamp(d): float(v) for d, v in date_map.items()}
                    ).sort_index().dropna()
                    if len(s) >= 20:
                        valid_cols[tkr] = s
                        continue
                excluded.append(tkr)
        except Exception as exc:
            logger.warning("AMFI historical NAV fetch failed in optimization: %s", exc)
            excluded.extend(h["ticker"] for h in mf_holdings)

    # 2. Fetch Stock/ETF/Benchmark prices via yfinance (cached)
    all_tickers = list(dict.fromkeys(list(yf_symbols.values()) + [benchmark_ticker]))

    cache = get_cache_client()
    cache_key = (
        f"opt_prices:{','.join(sorted(all_tickers))}:{start_dt.isoformat()}:{end_dt.isoformat()}"
    )
    close_df: Optional[pd.DataFrame] = None

    if cache is not None:
        try:
            cached_json = cache.get(cache_key)
            if cached_json:
                close_df = pd.read_json(cached_json, orient="split")
        except Exception:
            close_df = None

    if close_df is None or close_df.empty:
        raw = yf.download(
            all_tickers,
            start=start_dt.isoformat(),
            end=(end_dt + timedelta(days=1)).isoformat(),
            progress=False,
            auto_adjust=True,
            threads=True,
        )
        if raw is not None and not raw.empty:
            if isinstance(raw.columns, pd.MultiIndex):
                close_df = raw["Close"].copy() if "Close" in raw.columns.get_level_values(0) else pd.DataFrame()
            else:
                close_df = raw[["Close"]].rename(columns={"Close": all_tickers[0]})

            if not close_df.empty and cache is not None:
                try:
                    cache.set(cache_key, close_df.to_json(orient="split", date_format="iso"), expire=86400)
                except Exception:
                    pass
        else:
            close_df = pd.DataFrame()

    bench_series: Optional[pd.Series] = None
    if benchmark_ticker in close_df.columns:
        bench_series = close_df[benchmark_ticker].dropna()

    target_trading_days = max(20, int(round(lookback_days * TRADING_DAYS / 365.0)))
    min_obs = min(60, max(20, int(target_trading_days * 0.4)))

    for h in yf_holdings:
        tkr = h["ticker"]
        sym = yf_symbols[tkr]
        if sym in close_df.columns:
            s = close_df[sym].dropna()
            if len(s) >= min_obs:
                valid_cols[tkr] = s
                continue
        excluded.append(tkr)

    if not valid_cols:
        return pd.DataFrame(), bench_series, excluded

    # Prevent a single newly-listed IPO/NFO from truncating the entire portfolio window
    if len(valid_cols) >= 3:
        lengths = [len(s) for s in valid_cols.values()]
        med_len = float(np.median(lengths))
        if med_len >= 100:
            cutoff_len = int(med_len * 0.5)
            for tkr in list(valid_cols.keys()):
                if len(valid_cols[tkr]) < cutoff_len:
                    valid_cols.pop(tkr)
                    excluded.append(tkr)

    aligned = pd.DataFrame(valid_cols).sort_index().ffill().dropna()
    if len(aligned) > target_trading_days:
        aligned = aligned.iloc[-target_trading_days:]
    return aligned, bench_series, sorted(set(excluded))


def _compute_portfolio_context(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    lookback_days: int,
    portfolio_ids: Optional[List[uuid.UUID]] = None,
    benchmark_ticker: str = "^NSEI",
) -> Dict[str, Any]:
    portfolios, scope_label = _resolve_portfolios(
        db, user_id, portfolio_id_or_all, portfolio_ids
    )
    holdings, total_mv, fi_excluded, fixed_income_mv, fi_yield = _aggregate_market_holdings(
        db, portfolios, user_id
    )
    if not holdings:
        raise HTTPException(
            status_code=422,
            detail="No market-linked equity/MF/ETF holdings found in the selected portfolio scope.",
        )

    prices_df, bench_series, price_excluded = _fetch_price_history(
        db, holdings, lookback_days, benchmark_ticker=benchmark_ticker
    )
    excluded_all = sorted(set(fi_excluded + price_excluded))

    included_holdings = [h for h in holdings if h["ticker"] in prices_df.columns]
    if not included_holdings or len(prices_df) < 15:
        raise HTTPException(
            status_code=422,
            detail="Insufficient overlapping historical price data (>=15 days required).",
        )

    returns_df = prices_df[[h["ticker"] for h in included_holdings]].pct_change().dropna()
    analyzed_value = float(sum(h["current_value"] for h in included_holdings))
    cur_weights = np.array(
        [h["current_value"] / analyzed_value for h in included_holdings], dtype=float
    )

    return {
        "portfolios": portfolios,
        "scope_label": scope_label,
        "holdings": included_holdings,
        "total_mv": total_mv,
        "fixed_income_mv": fixed_income_mv,
        "fi_yield": fi_yield,
        "analyzed_value": analyzed_value,
        "current_weights": cur_weights,
        "prices_df": prices_df[[h["ticker"] for h in included_holdings]],
        "returns_df": returns_df,
        "bench_series": bench_series,
        "excluded_assets": excluded_all,
    }


def _resolve_display_labels(holdings: List[Dict[str, Any]]) -> List[str]:
    """Return human-readable labels: ticker for stocks, scheme/asset name for non-stocks."""
    raw_labels: List[str] = []
    for h in holdings:
        tkr = str(h.get("ticker") or "")
        name = str(h.get("name") or "").strip()
        atype = str(h.get("asset_type") or "STOCK").upper()

        if atype == "STOCK" and not tkr.isdigit():
            raw_labels.append(tkr)
            continue

        if not name or name == tkr or name.isdigit():
            try:
                details = financial_data_service.get_asset_details(
                    tkr, asset_type=h.get("asset_type")
                )
                if details and details.get("name"):
                    name = str(details["name"]).strip()
            except Exception:
                pass
        raw_labels.append(name if name and not name.isdigit() else tkr)

    counts: Dict[str, int] = {}
    for lbl in raw_labels:
        counts[lbl] = counts.get(lbl, 0) + 1

    final_labels: List[str] = []
    for h, lbl in zip(holdings, raw_labels):
        if counts[lbl] > 1 and lbl != h["ticker"]:
            final_labels.append(f"{lbl} ({h['ticker']})")
        else:
            final_labels.append(lbl)
    return final_labels


def _compute_twr_and_mwr(
    db: Session,
    portfolios: List[Portfolio],
    holdings: List[Dict[str, Any]],
    prices_df: pd.DataFrame,
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Compute True Time-Weighted Return (TWR) and Period Money-Weighted Return (MWR / XIRR)."""
    if prices_df.empty or len(prices_df) < 2 or not holdings:
        return None, None, None

    p_ids = [p.id for p in portfolios]
    a_ids = [h["asset_id"] for h in holdings]
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.portfolio_id.in_(p_ids),
            Transaction.asset_id.in_(a_ids),
        )
        .order_by(Transaction.transaction_date.asc())
        .all()
    )

    aid_to_ticker = {h["asset_id"]: h["ticker"] for h in holdings}
    tickers = [h["ticker"] for h in holdings]
    dates = [pd.Timestamp(d).date() for d in prices_df.index]
    last_dt = dates[-1]

    # Walk backwards from current held quantities to reconstruct daily quantities
    qty_by_tkr: Dict[str, float] = {h["ticker"]: float(h["quantity"]) for h in holdings}
    tx_by_date: Dict[Any, List[Transaction]] = {}
    for tx in txs:
        d = tx.transaction_date.date() if isinstance(tx.transaction_date, datetime) else tx.transaction_date
        tx_by_date.setdefault(d, []).append(tx)

    # Undo any transactions strictly after last_dt if any exist
    for d, day_txs in tx_by_date.items():
        if d > last_dt:
            for tx in day_txs:
                tkr = aid_to_ticker.get(tx.asset_id)
                if not tkr:
                    continue
                ttype = str(tx.transaction_type or "").upper()
                q = float(tx.quantity or 0.0)
                if ttype in ("BUY", "ESPP_PURCHASE", "RSU_VEST", "BONUS"):
                    qty_by_tkr[tkr] = max(0.0, qty_by_tkr[tkr] - q)
                elif ttype == "SELL":
                    qty_by_tkr[tkr] += q

    daily_values: List[float] = [0.0] * len(dates)
    daily_qty: List[List[float]] = [[] for _ in dates]
    daily_cf: List[float] = [0.0] * len(dates)
    price_mat = prices_df[tickers].values

    for idx in range(len(dates) - 1, -1, -1):
        d = dates[idx]
        q_snap = [max(0.0, qty_by_tkr[tkr]) for tkr in tickers]
        daily_qty[idx] = q_snap
        # End-of-day value on date d
        daily_values[idx] = sum(q_snap[j] * float(price_mat[idx, j]) for j in range(len(tickers)))

        # Undo transactions on date d to reconstruct prior-day quantities
        for tx in tx_by_date.get(d, []):
            tkr = aid_to_ticker.get(tx.asset_id)
            if not tkr:
                continue
            ttype = str(tx.transaction_type or "").upper()
            q = float(tx.quantity or 0.0)
            if ttype in ("BUY", "ESPP_PURCHASE", "RSU_VEST", "BONUS"):
                qty_by_tkr[tkr] = max(0.0, qty_by_tkr[tkr] - q)
            elif ttype == "SELL":
                qty_by_tkr[tkr] += q

    # Chain-link sub-period returns using start-of-day quantities at market prices
    # (immune to deposit/withdrawal timing, execution slippage, and split price bases)
    twr_factor = 1.0
    active_start_idx: Optional[int] = None
    for idx in range(1, len(dates)):
        v_prev = daily_values[idx - 1]
        if v_prev <= 1e-6:
            continue
        if active_start_idx is None:
            active_start_idx = idx - 1
        q_prev = daily_qty[idx - 1]
        v_cur_on_prev_q = sum(
            q_prev[j] * float(price_mat[idx, j]) for j in range(len(tickers))
        )
        sub_ret = v_cur_on_prev_q / v_prev - 1.0
        sub_ret = max(-0.99, min(sub_ret, 5.0))
        twr_factor *= 1.0 + sub_ret

        # Consistent split-adjusted external cashflow on day idx for Period MWR
        daily_cf[idx] = sum(
            (daily_qty[idx][j] - q_prev[j]) * float(price_mat[idx, j])
            for j in range(len(tickers))
        )

    if active_start_idx is None:
        return None, None, None

    twr_cum = twr_factor - 1.0
    span_days = max((dates[-1] - dates[active_start_idx]).days, 1)
    twr_ann = (twr_factor ** (365.0 / float(span_days)) - 1.0) if span_days >= 15 else twr_cum

    # Period MWR (XIRR) over [active_start_idx, last_dt]
    mwr_ann: Optional[float] = None
    cf_dates: List[Any] = [dates[active_start_idx]]
    cf_amounts: List[float] = [-daily_values[active_start_idx]]
    for idx in range(active_start_idx + 1, len(dates)):
        if abs(daily_cf[idx]) > 1e-6:
            cf_dates.append(dates[idx])
            cf_amounts.append(-daily_cf[idx])
    cf_dates.append(dates[-1])
    cf_amounts.append(daily_values[-1])

    if any(a < 0 for a in cf_amounts) and any(a > 0 for a in cf_amounts) and span_days >= 15:
        try:
            x = xirr(cf_dates, cf_amounts)
            if x is not None and math.isfinite(float(x)):
                mwr_ann = float(x)
        except Exception:
            mwr_ann = None

    return twr_ann, twr_cum, mwr_ann


def get_diagnostics(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    lookback_days: int = 365,
    portfolio_ids: Optional[List[uuid.UUID]] = None,
    benchmark_ticker: str = "^NSEI",
) -> PortfolioDiagnosticsResponse:
    ctx = _compute_portfolio_context(
        db, user_id, portfolio_id_or_all, lookback_days, portfolio_ids, benchmark_ticker
    )
    returns_df: pd.DataFrame = ctx["returns_df"]
    w: np.ndarray = ctx["current_weights"]
    holdings: List[Dict[str, Any]] = ctx["holdings"]
    rf = 0.065

    port_daily = returns_df.values @ w
    ann_ret = float(np.mean(port_daily) * TRADING_DAYS)
    twr_ann, twr_cum, mwr_ann = _compute_twr_and_mwr(
        db, ctx["portfolios"], holdings, ctx["prices_df"]
    )
    ann_vol = float(np.std(port_daily, ddof=1) * np.sqrt(TRADING_DAYS))
    ann_vol = max(ann_vol, 1e-8)
    sharpe = (ann_ret - rf) / ann_vol

    downside = port_daily[port_daily < 0]
    down_vol = (
        float(np.std(downside, ddof=1) * np.sqrt(TRADING_DAYS))
        if len(downside) > 1
        else ann_vol
    )
    sortino = (ann_ret - rf) / max(down_vol, 1e-8)

    # Drawdown & Time Under Water
    cum = np.cumprod(1.0 + port_daily)
    peaks = np.maximum.accumulate(cum)
    dd = (cum - peaks) / peaks
    max_dd = float(np.min(dd))
    tuw = 0
    cur_tuw = 0
    for val in dd:
        if val < -1e-6:
            cur_tuw += 1
            tuw = max(tuw, cur_tuw)
        else:
            cur_tuw = 0

    # Tail Risk (VaR / CVaR)
    var_95 = float(np.percentile(port_daily, 5))
    var_99 = float(np.percentile(port_daily, 1))
    tail_95 = port_daily[port_daily <= var_95]
    tail_99 = port_daily[port_daily <= var_99]
    cvar_95 = float(np.mean(tail_95)) if len(tail_95) > 0 else var_95
    cvar_99 = float(np.mean(tail_99)) if len(tail_99) > 0 else var_99

    # Structural Diagnostics
    hhi = float(np.sum(w ** 2))
    enb = 1.0 / max(hhi, 1e-8)

    cov_daily = compute_ledoit_wolf_cov(returns_df.values)
    cov_annual = cov_daily * TRADING_DAYS
    stds = np.sqrt(np.diag(cov_daily))
    corr_mat = np.clip(cov_daily / np.outer(stds, stds), -1.0, 1.0)

    eigvals = np.maximum(np.linalg.eigvalsh(corr_mat), 0.0)
    eig_probs = eigvals / max(float(np.sum(eigvals)), 1e-8)
    pca_enb = float(1.0 / max(float(np.sum(eig_probs ** 2)), 1e-8))

    n = len(holdings)
    if n > 1:
        upper_idx = np.triu_indices(n, k=1)
        normal_corr = float(np.mean(corr_mat[upper_idx]))
        # Stress window: worst 10% portfolio days
        stress_thresh = float(np.percentile(port_daily, 10))
        stress_rows = returns_df.values[port_daily <= stress_thresh]
        if len(stress_rows) >= 5:
            s_cov = compute_ledoit_wolf_cov(stress_rows)
            s_stds = np.sqrt(np.diag(s_cov))
            s_corr = np.clip(s_cov / np.outer(s_stds, s_stds), -1.0, 1.0)
            stress_corr = float(np.mean(s_corr[upper_idx]))
        else:
            stress_corr = normal_corr
    else:
        normal_corr = 1.0
        stress_corr = 1.0

    # Benchmark comparison
    tracking_error = info_ratio = active_ret = beta = alpha = up_cap = down_cap = None
    bench_series: Optional[pd.Series] = ctx["bench_series"]
    if bench_series is not None and len(bench_series) > 20:
        b_ret = bench_series.pct_change().dropna()
        joined = pd.concat(
            [pd.Series(port_daily, index=returns_df.index, name="p"), b_ret.rename("b")],
            axis=1,
        ).dropna()
        if len(joined) >= 15:
            p_arr = joined["p"].values
            b_arr = joined["b"].values
            diff = p_arr - b_arr
            active_ret = float(np.mean(diff) * TRADING_DAYS)
            te = float(np.std(diff, ddof=1) * np.sqrt(TRADING_DAYS))
            tracking_error = te
            info_ratio = active_ret / max(te, 1e-8)
            b_var = float(np.var(b_arr, ddof=1))
            if b_var > 1e-12:
                beta = float(np.cov(p_arr, b_arr)[0, 1] / b_var)
                b_ann = float(np.mean(b_arr) * TRADING_DAYS)
                alpha = ann_ret - (rf + beta * (b_ann - rf))
            up_mask = b_arr > 0
            dn_mask = b_arr < 0
            if np.any(up_mask):
                up_cap = float(np.mean(p_arr[up_mask]) / max(float(np.mean(b_arr[up_mask])), 1e-8))
            if np.any(dn_mask):
                down_cap = float(np.mean(p_arr[dn_mask]) / min(float(np.mean(b_arr[dn_mask])), -1e-8))

    rc_pct = compute_risk_contributions(w, cov_annual)
    weight_items = [
        AssetWeightItem(
            asset_id=h["asset_id"],
            ticker=h["ticker"],
            name=h["name"],
            asset_type=h["asset_type"],
            current_weight=round(float(w[i]), 6),
            target_weight=round(float(w[i]), 6),
            delta_weight=0.0,
            current_value=round(float(h["current_value"]), 2),
            target_value=round(float(h["current_value"]), 2),
            risk_contribution_pct=round(float(rc_pct[i]), 2),
        )
        for i, h in enumerate(holdings)
    ]

    return PortfolioDiagnosticsResponse(
        portfolio_scope=ctx["scope_label"],
        lookback_days=lookback_days,
        benchmark_ticker=benchmark_ticker,
        risk_free_rate=rf,
        total_market_value=round(ctx["total_mv"], 2),
        analyzed_value=round(ctx["analyzed_value"], 2),
        included_assets=[h["ticker"] for h in holdings],
        excluded_assets=ctx["excluded_assets"],
        annualized_return=round(ann_ret, 4),
        annualized_volatility=round(ann_vol, 4),
        twr_annualized=round(twr_ann, 4) if twr_ann is not None else None,
        twr_cumulative=round(twr_cum, 4) if twr_cum is not None else None,
        mwr_annualized=round(mwr_ann, 4) if mwr_ann is not None else None,
        sharpe_ratio=round(sharpe, 3),
        sortino_ratio=round(sortino, 3),
        downside_deviation=round(compute_downside_deviation(port_daily, rf), 4),
        omega_ratio=round(compute_omega_ratio(port_daily, rf), 3),
        tracking_error=round(tracking_error, 4) if tracking_error is not None else None,
        information_ratio=round(info_ratio, 3) if info_ratio is not None else None,
        active_return=round(active_ret, 4) if active_ret is not None else None,
        beta=round(beta, 3) if beta is not None else None,
        alpha=round(alpha, 4) if alpha is not None else None,
        upside_capture=round(up_cap, 3) if up_cap is not None else None,
        downside_capture=round(down_cap, 3) if down_cap is not None else None,
        max_drawdown=round(max_dd, 4),
        time_under_water_days=tuw,
        var_95_daily=round(var_95, 4),
        var_99_daily=round(var_99, 4),
        cvar_95_daily=round(cvar_95, 4),
        cvar_99_daily=round(cvar_99, 4),
        hhi_concentration=round(hhi, 4),
        effective_num_bets=round(enb, 2),
        pca_effective_bets=round(pca_enb, 2),
        normal_avg_correlation=round(normal_corr, 3),
        stress_avg_correlation=round(stress_corr, 3),
        correlation_matrix=CorrelationMatrixData(
            labels=_resolve_display_labels(holdings),
            matrix=[[round(float(v), 3) for v in row] for row in corr_mat],
        ),
        factor_attribution=FactorExposureSummary(beta=round(beta, 3) if beta is not None else None, alpha=round(alpha, 4) if alpha is not None else None),
        current_weights=weight_items,
    )


def optimize_portfolio(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    req: OptimizationRequest,
) -> OptimizationResponse:
    ctx = _compute_portfolio_context(
        db, user_id, portfolio_id_or_all, req.lookback_days, req.portfolio_ids
    )
    returns_df: pd.DataFrame = ctx["returns_df"]
    holdings: List[Dict[str, Any]] = ctx["holdings"]
    cur_w: np.ndarray = ctx["current_weights"]
    n = len(holdings)
    rf = (
        req.risk_free_rate
        if req.risk_free_rate is not None
        else (ctx["fi_yield"] if ctx["fi_yield"] is not None else 0.065)
    )

    if req.min_weight * n > 1.0 + 1e-6 or req.max_weight * n < 1.0 - 1e-6:
        min_feasible_max = math.ceil((1.0 / max(n, 1)) * 100.0) / 100.0
        raise HTTPException(
            status_code=422,
            detail=(
                f"Infeasible weight bounds [{req.min_weight}, {req.max_weight}] for {n} asset(s): "
                f"max weights sum to at most {req.max_weight * n * 100:.0f}% (< 100%). "
                f"Increase max_weight to at least {min_feasible_max:.2f}."
            ),
        )

    ret_mat = returns_df.values
    mu_annual = np.mean(ret_mat, axis=0) * TRADING_DAYS
    cov_daily = (
        compute_ledoit_wolf_cov(ret_mat)
        if req.use_shrinkage
        else np.cov(ret_mat, rowvar=False)
    )
    if np.ndim(cov_daily) == 0:
        cov_daily = np.array([[float(cov_daily)]])
    cov_annual = cov_daily * TRADING_DAYS

    max_sharpe_w, frontier_raw = compute_efficient_frontier(
        mu_annual, cov_annual, rf, req.min_weight, req.max_weight
    )

    notes: List[str] = []
    if req.model == OptimizationModelType.MAX_SHARPE:
        opt_w = max_sharpe_w
    elif req.model == OptimizationModelType.MIN_VARIANCE:
        opt_w = solve_min_variance(cov_annual, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.TARGET_RETURN:
        target = req.target_return if req.target_return is not None else float(np.mean(mu_annual))
        opt_w = solve_target_return(mu_annual, cov_annual, target, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.BLACK_LITTERMAN:
        ticker_idx = {h["ticker"]: i for i, h in enumerate(holdings)}
        bl_views = [
            (ticker_idx[v.ticker], v.expected_annual_return, v.confidence)
            for v in req.views
            if v.ticker in ticker_idx
        ]
        opt_w, mu_bl, cov_bl = solve_black_litterman(
            cov_annual, cur_w, bl_views, rf, req.min_weight, req.max_weight
        )
        mu_annual = mu_bl
        cov_annual = cov_bl
        if not bl_views:
            notes.append("No matching views provided; used CAPM equilibrium prior returns.")
    elif req.model == OptimizationModelType.RISK_PARITY:
        opt_w = solve_risk_parity(cov_annual, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.HRP:
        opt_w = solve_hrp(ret_mat, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.MAX_SORTINO:
        mar = req.mar if req.mar is not None else rf
        opt_w = solve_max_sortino(ret_mat, mar, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.MIN_DOWNSIDE_DEV:
        mar = req.mar if req.mar is not None else rf
        opt_w = solve_min_downside_dev(ret_mat, mar, req.min_weight, req.max_weight)
    elif req.model == OptimizationModelType.MAX_OMEGA:
        mar = req.mar if req.mar is not None else rf
        opt_w = solve_max_omega(ret_mat, mar, req.min_weight, req.max_weight)
    else:  # MIN_CVAR
        opt_w = solve_min_cvar(ret_mat, req.cvar_alpha, req.min_weight, req.max_weight)

    mar_val = req.mar if req.mar is not None else rf
    exp_ret = float(mu_annual @ opt_w)
    exp_vol = float(np.sqrt(max(opt_w @ cov_annual @ opt_w, 1e-12)))
    sharpe = (exp_ret - rf) / exp_vol
    port_daily_opt = ret_mat @ opt_w
    opt_down_dev = compute_downside_deviation(port_daily_opt, mar_val)
    opt_sortino = (exp_ret - mar_val) / max(opt_down_dev, 1e-8)
    opt_omega = compute_omega_ratio(port_daily_opt, mar_val)
    var_95 = float(np.percentile(port_daily_opt, 5))
    tail_95 = port_daily_opt[port_daily_opt <= var_95]
    cvar_95 = float(np.mean(tail_95)) if len(tail_95) > 0 else var_95
    enb = 1.0 / max(float(np.sum(opt_w ** 2)), 1e-8)
    rc_pct = compute_risk_contributions(opt_w, cov_annual)
    analyzed_val = ctx["analyzed_value"]

    weight_items = [
        AssetWeightItem(
            asset_id=h["asset_id"],
            ticker=h["ticker"],
            name=h["name"],
            asset_type=h["asset_type"],
            current_weight=round(float(cur_w[i]), 6),
            target_weight=round(float(opt_w[i]), 6),
            delta_weight=round(float(opt_w[i] - cur_w[i]), 6),
            current_value=round(float(h["current_value"]), 2),
            target_value=round(float(opt_w[i] * analyzed_val), 2),
            risk_contribution_pct=round(float(rc_pct[i]), 2),
        )
        for i, h in enumerate(holdings)
    ]

    frontier_pts = [
        EfficientFrontierPoint(
            expected_return=round(pt["expected_return"], 4),
            volatility=round(pt["volatility"], 4),
            sharpe_ratio=round(pt["sharpe_ratio"], 3),
            weights={
                holdings[i]["ticker"]: round(float(pt["weights"][i]), 4)
                for i in range(n)
            },
        )
        for pt in frontier_raw
    ]

    # Capital Allocation Line (Tobin's Separation Theorem): Risk-Free + Tangency Portfolio
    tan_ret = float(mu_annual @ max_sharpe_w)
    tan_vol = float(np.sqrt(max(max_sharpe_w @ cov_annual @ max_sharpe_w, 1e-12)))
    tan_sharpe = (tan_ret - rf) / tan_vol

    cal_points: List[CapitalAllocationPoint] = []
    for w_rf in (1.0, 0.75, 0.50, 0.25, 0.0, -0.25):
        w_risky = 1.0 - w_rf
        cal_ret = w_rf * rf + w_risky * tan_ret
        cal_vol = abs(w_risky) * tan_vol
        cal_points.append(
            CapitalAllocationPoint(
                risk_free_weight=round(w_rf, 4),
                risky_weight=round(w_risky, 4),
                expected_return=round(cal_ret, 4),
                volatility=round(cal_vol, 4),
                sharpe_ratio=round(tan_sharpe, 3),
            )
        )

    total_mv = max(float(ctx["total_mv"]), 1e-8)
    fixed_income_val = float(ctx["fixed_income_mv"])
    actual_rf_weight = min(max(fixed_income_val / total_mv, 0.0), 1.0)
    blend_rf_w = (
        (req.risk_free_allocation_pct / 100.0)
        if req.risk_free_allocation_pct is not None
        else actual_rf_weight
    )
    blended_ret = blend_rf_w * rf + (1.0 - blend_rf_w) * exp_ret
    blended_vol = (1.0 - blend_rf_w) * exp_vol
    blended_sharpe = (
        (blended_ret - rf) / blended_vol if blended_vol > 1e-8 else sharpe
    )

    return OptimizationResponse(
        model=req.model,
        expected_return=round(exp_ret, 4),
        expected_volatility=round(exp_vol, 4),
        sharpe_ratio=round(sharpe, 3),
        downside_deviation=round(opt_down_dev, 4),
        sortino_ratio=round(opt_sortino, 3),
        omega_ratio=round(opt_omega, 3),
        cvar_95_daily=round(cvar_95, 4),
        effective_num_bets=round(enb, 2),
        weights=weight_items,
        efficient_frontier=frontier_pts,
        fixed_income_value=round(fixed_income_val, 2),
        actual_risk_free_weight=round(actual_rf_weight, 4),
        effective_risk_free_rate=round(rf, 4),
        blended_risk_free_weight=round(blend_rf_w, 4),
        blended_expected_return=round(blended_ret, 4),
        blended_volatility=round(blended_vol, 4),
        blended_sharpe_ratio=round(blended_sharpe, 3),
        capital_allocation_line=cal_points,
        excluded_assets=ctx["excluded_assets"],
        notes=notes,
    )


def simulate_portfolio(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    req: MonteCarloRequest,
) -> SimulationResponse:
    ctx = _compute_portfolio_context(
        db, user_id, portfolio_id_or_all, req.lookback_days, req.portfolio_ids
    )
    ret_mat = ctx["returns_df"].values
    w = ctx["current_weights"]
    v0 = ctx["analyzed_value"]

    port_daily = ret_mat @ w
    mu_m = float(np.mean(port_daily) * 21.0)
    sig_m = float(np.std(port_daily, ddof=1) * np.sqrt(21.0))
    months = req.horizon_years * 12

    rng = np.random.default_rng(seed=42)
    shocks = rng.normal(
        loc=mu_m - 0.5 * sig_m * sig_m,
        scale=max(sig_m, 1e-6),
        size=(req.num_simulations, months),
    )
    paths = v0 * np.exp(np.cumsum(shocks, axis=1))
    paths = np.hstack([np.full((req.num_simulations, 1), v0), paths])

    fan_chart = [
        MonteCarloStepPoint(
            month=m,
            p10=round(float(np.percentile(paths[:, m], 10)), 2),
            p50=round(float(np.percentile(paths[:, m], 50)), 2),
            p90=round(float(np.percentile(paths[:, m], 90)), 2),
        )
        for m in range(months + 1)
    ]
    terminal = paths[:, -1]
    prob_loss = float(np.mean(terminal < v0) * 100.0)

    # Macro scenario shocks
    scenarios = [
        ("Equity Crash (-20%)", "Broad market equity drawdown of -20%", -0.20),
        ("Mid/Smallcap Correction (-25%)", "High-beta risk-off shock (-25% equity)", -0.25),
        ("Rate Hike (+100 bps)", "Discount-rate tightening shock (-7% equity/reit)", -0.07),
        ("Bull Rally (+20%)", "Risk-on earnings expansion (+20% equity)", 0.20),
    ]
    shock_results = [
        ScenarioShockResult(
            scenario_name=name,
            description=desc,
            estimated_impact_pct=round(pct * 100.0, 2),
            estimated_impact_value=round(v0 * pct, 2),
            post_shock_value=round(v0 * (1.0 + pct), 2),
        )
        for name, desc, pct in scenarios
    ]

    return SimulationResponse(
        initial_value=round(v0, 2),
        horizon_years=req.horizon_years,
        num_simulations=req.num_simulations,
        terminal_p10=round(float(np.percentile(terminal, 10)), 2),
        terminal_p50=round(float(np.percentile(terminal, 50)), 2),
        terminal_p90=round(float(np.percentile(terminal, 90)), 2),
        prob_loss_pct=round(prob_loss, 2),
        fan_chart=fan_chart,
        scenario_shocks=shock_results,
    )


def generate_rebalance_plan(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id_or_all: str,
    req: RebalanceRequest,
) -> RebalanceResponse:
    opt_res = optimize_portfolio(
        db,
        user_id,
        portfolio_id_or_all,
        OptimizationRequest(
            model=req.model,
            lookback_days=req.lookback_days,
            min_weight=req.min_weight,
            max_weight=req.max_weight,
            mar=req.mar,
            views=req.views,
            portfolio_ids=req.portfolio_ids,
        ),
    )

    portfolios, _ = _resolve_portfolios(
        db, user_id, portfolio_id_or_all, req.portfolio_ids
    )
    holdings, _, _, _, _ = _aggregate_market_holdings(db, portfolios, user_id)
    price_by_ticker = {h["ticker"]: h["current_price"] for h in holdings}
    qty_by_ticker = {h["ticker"]: h["quantity"] for h in holdings}
    asset_type_by_ticker = {
        h["ticker"]: str(h.get("asset_type", "")).upper() for h in holdings
    }

    # Fetch unrealized tax lots to estimate STCG/LTCG drag on SELLs
    tax_svc = UnrealizedTaxService(db)
    pid_single = portfolios[0].id if len(portfolios) == 1 else None
    unrealized = tax_svc.calculate_unrealized_gains(
        user_id=user_id, portfolio_id=pid_single
    )
    lots_by_ticker: Dict[str, List[Any]] = {}
    for lot in unrealized.lots:
        lots_by_ticker.setdefault(lot.asset_ticker, []).append(lot)

    trades: List[RebalanceTradeItem] = []
    total_buy = total_sell = total_fees = total_tax = 0.0
    analyzed_val = sum(w.current_value for w in opt_res.weights)

    for item in opt_res.weights:
        cur_pct = item.current_weight * 100.0
        tgt_pct = item.target_weight * 100.0
        drift_pct = tgt_pct - cur_pct
        diff_val = item.target_value - item.current_value
        unit_price = max(price_by_ticker.get(item.ticker, 0.0), 1e-6)
        held_qty = qty_by_ticker.get(item.ticker, 0.0)

        is_equity = asset_type_by_ticker.get(item.ticker, "") in ("STOCK", "ETF")
        is_fractional = not (req.whole_share_equities and is_equity)

        if abs(drift_pct) < req.drift_threshold_pct:
            action = "HOLD"
            trade_val = 0.0
            est_shares = 0.0
            fee = 0.0
            tax_drag = 0.0
            tax_note = "Within drift band"
        elif diff_val > 0:
            action = "BUY"
            raw_shares = diff_val / unit_price
            est_shares = (
                float(math.floor(raw_shares))
                if (req.whole_share_equities and is_equity)
                else raw_shares
            )
            trade_val = est_shares * unit_price
            if est_shares <= 0:
                action = "HOLD"
                fee = 0.0
                tax_drag = 0.0
                tax_note = "Below 1 whole share"
            else:
                fee = trade_val * (req.transaction_fee_bps / 10000.0)
                tax_drag = 0.0
                tax_note = None
                total_buy += trade_val
        else:
            action = "SELL"
            raw_shares = min(held_qty, abs(diff_val) / unit_price)
            est_shares = (
                min(held_qty, float(math.floor(raw_shares)))
                if (req.whole_share_equities and is_equity)
                else raw_shares
            )
            trade_val = est_shares * unit_price
            if est_shares <= 0:
                action = "HOLD"
                fee = 0.0
                tax_drag = 0.0
                tax_note = "Below 1 whole share"
            else:
                fee = trade_val * (req.transaction_fee_bps / 10000.0)
                total_sell += trade_val

                # Estimate FIFO tax drag from unrealized lots
                rem_shares = est_shares
                stcg_gain = 0.0
                ltcg_gain = 0.0
                for lot in lots_by_ticker.get(item.ticker, []):
                    if rem_shares <= 0:
                        break
                    take = min(rem_shares, float(lot.quantity))
                    gain_per_unit = float(lot.current_price) - float(lot.buy_price)
                    if gain_per_unit > 0:
                        if str(lot.gain_type).upper() == "LTCG":
                            ltcg_gain += take * gain_per_unit
                        else:
                            stcg_gain += take * gain_per_unit
                    rem_shares -= take
                tax_drag = stcg_gain * req.stcg_tax_rate + ltcg_gain * req.ltcg_tax_rate
                tax_note = (
                    f"Est. STCG ₹{stcg_gain:,.0f} / LTCG ₹{ltcg_gain:,.0f}"
                    if (stcg_gain > 0 or ltcg_gain > 0)
                    else "No taxable gain"
                )

        total_fees += fee
        total_tax += tax_drag

        trades.append(
            RebalanceTradeItem(
                ticker=item.ticker,
                name=item.name,
                action=action,
                current_weight_pct=round(cur_pct, 2),
                target_weight_pct=round(tgt_pct, 2),
                drift_pct=round(drift_pct, 2),
                current_value=round(item.current_value, 2),
                target_value=round(item.target_value, 2),
                trade_value=round(trade_val, 2),
                estimated_shares=round(est_shares, 4),
                is_fractional_estimate=is_fractional,
                estimated_fee=round(fee, 2),
                estimated_tax_drag=round(tax_drag, 2),
                tax_note=tax_note,
                source_portfolio_name=portfolios[0].name if len(portfolios) == 1 else "Consolidated",
            )
        )

    turnover_pct = (
        ((total_buy + total_sell) / 2.0) / max(analyzed_val, 1e-6)
    ) * 100.0
    gross_trade_cash = total_sell - total_buy
    cash_after_fees = gross_trade_cash - total_fees
    cash_after_fees_and_tax_reserve = cash_after_fees - total_tax

    return RebalanceResponse(
        model=req.model,
        whole_share_equities=req.whole_share_equities,
        total_analyzed_value=round(analyzed_val, 2),
        total_buy_value=round(total_buy, 2),
        total_sell_value=round(total_sell, 2),
        gross_trade_cash=round(gross_trade_cash, 2),
        total_estimated_fees=round(total_fees, 2),
        cash_after_fees=round(cash_after_fees, 2),
        total_estimated_tax_drag=round(total_tax, 2),
        cash_after_fees_and_tax_reserve=round(cash_after_fees_and_tax_reserve, 2),
        turnover_pct=round(turnover_pct, 2),
        trades=trades,
    )
