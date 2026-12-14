"""Pure-Python + numpy risk, volatility, VaR, drawdown, and market VIX calculator."""

import json
import logging
import math
from typing import Any, Dict, List, Optional

import numpy as np
import yfinance as yf

from app.schemas.asset_detail import RiskMetrics

logger = logging.getLogger(__name__)


def fetch_market_vix(currency: str, cache_client: Optional[Any] = None) -> tuple[str, Optional[float]]:
    """Fetch India VIX (^INDIAVIX) for INR or CBOE VIX (^VIX) for USD with 15m cache."""
    is_inr = (currency or "INR").upper() == "INR"
    vix_symbol = "^INDIAVIX" if is_inr else "^VIX"
    vix_label = "India VIX" if is_inr else "CBOE VIX"
    cache_key = f"market_vix:{vix_symbol}"

    if cache_client is not None:
        try:
            cached = cache_client.get(cache_key)
            if cached is not None:
                return vix_label, float(cached)
        except Exception:
            pass

    try:
        hist = yf.Ticker(vix_symbol).history(period="5d")
        if hist is not None and not hist.empty and "Close" in hist.columns:
            val = round(float(hist["Close"].dropna().iloc[-1]), 2)
            if cache_client is not None:
                try:
                    cache_client.set(cache_key, str(val), expire=900)
                except Exception:
                    pass
            return vix_label, val
    except Exception as exc:
        logger.debug("VIX lookup failed for %s: %s", vix_symbol, exc)

    return vix_label, None


def fetch_benchmark_series_1y(
    currency: str, cache_client: Optional[Any] = None
) -> tuple[str, Optional[float], List[Dict[str, Any]]]:
    """Fetch 1Y daily close series & return % for Nifty 50 or S&P 500 with 24h cache."""
    is_inr = (currency or "INR").upper() == "INR"
    bench_symbol = "^NSEI" if is_inr else "^GSPC"
    bench_label = "Nifty 50" if is_inr else "S&P 500"
    cache_key = f"market_bench_series_1y:{bench_symbol}"

    if cache_client is not None:
        try:
            cached = cache_client.get(cache_key)
            if isinstance(cached, (str, bytes)):
                parsed = json.loads(cached)
                if isinstance(parsed, dict):
                    return bench_label, parsed.get("ret_pct"), parsed.get("points", [])
        except Exception:
            pass

    try:
        hist = yf.Ticker(bench_symbol).history(period="1y")
        if hist is not None and not hist.empty and "Close" in hist.columns:
            closes = hist["Close"].dropna()
            if len(closes) >= 2 and float(closes.iloc[0]) > 0:
                ret_pct = round(
                    ((float(closes.iloc[-1]) / float(closes.iloc[0])) - 1.0) * 100.0, 2
                )
                pts = [
                    {"date": idx.strftime("%Y-%m-%d"), "close": float(val)}
                    for idx, val in closes.items()
                ]
                if cache_client is not None:
                    try:
                        cache_client.set(
                            cache_key,
                            json.dumps({"ret_pct": ret_pct, "points": pts}),
                            expire=86400,
                        )
                    except Exception:
                        pass
                return bench_label, ret_pct, pts
    except Exception as exc:
        logger.debug("Benchmark 1Y lookup failed for %s: %s", bench_symbol, exc)

    return bench_label, None, []


def calculate_asset_risk_metrics(
    points: List[Dict[str, Any]],
    currency: str = "INR",
    vix_label: str = "India VIX",
    vix_value: Optional[float] = None,
    benchmark_label: str = "Nifty 50",
    benchmark_return_1y_pct: Optional[float] = None,
    benchmark_points: Optional[List[Dict[str, Any]]] = None,
    beta: Optional[float] = None,
    market_cap: Optional[float] = None,
    price_to_book: Optional[float] = None,
    pe_ratio: Optional[float] = None,
    roe: Optional[float] = None,
    asset_growth_pct: Optional[float] = None,
    institutional_pct: Optional[float] = None,
) -> Optional[RiskMetrics]:
    """Compute 1Y Risk/Return metrics, Fama-French 3-Factor, and Baker-Haugen (24M Vol + Crowding)."""
    all_closes = [
        float(p["close"])
        for p in points
        if p.get("close") is not None and float(p["close"]) > 0
    ]
    if len(all_closes) < 20:
        if vix_value is None:
            return None
        return RiskMetrics(
            trading_days=len(all_closes),
            vix_label=vix_label,
            vix_value=vix_value,
        )

    # 1Y slice (~252 trading days) for 1Y VaR, Drawdown, Sharpe/Sortino/Calmar
    closes = all_closes[-252:]
    arr = np.asarray(closes, dtype=float)
    returns = np.diff(arr) / arr[:-1]
    if len(returns) < 10:
        return None

    daily_std = float(np.std(returns, ddof=1))
    ann_vol_pct = round(daily_std * math.sqrt(252.0) * 100.0, 2)

    # Baker & Haugen (2012) 24-month volatility window (~504 trading days)
    arr_24m = np.asarray(all_closes[-504:], dtype=float)
    rets_24m = np.diff(arr_24m) / arr_24m[:-1]
    vol_24m_pct = (
        round(float(np.std(rets_24m, ddof=1)) * math.sqrt(252.0) * 100.0, 2)
        if len(rets_24m) >= 260
        else ann_vol_pct
    )

    p5 = float(np.percentile(returns, 5))
    var_95_pct = round(abs(min(0.0, p5)) * 100.0, 2)

    tail = returns[returns <= p5]
    cvar_95_pct = (
        round(abs(min(0.0, float(np.mean(tail)))) * 100.0, 2)
        if len(tail) > 0
        else var_95_pct
    )

    running_max = np.maximum.accumulate(arr)
    drawdowns = (arr / running_max) - 1.0
    max_dd_pct = round(float(np.min(drawdowns)) * 100.0, 2)

    rf = 0.0675 if (currency or "INR").upper() == "INR" else 0.0425
    total_ret_pct = round(((arr[-1] / arr[0]) - 1.0) * 100.0, 2)
    ann_ret = float(np.mean(returns)) * 252.0
    ann_vol = daily_std * math.sqrt(252.0)
    sharpe = round((ann_ret - rf) / ann_vol, 2) if ann_vol > 0 else None

    neg_rets = returns[returns < 0]
    downside_std = float(np.std(neg_rets, ddof=1)) if len(neg_rets) > 1 else 0.0
    downside_vol = downside_std * math.sqrt(252.0)
    sortino = round((ann_ret - rf) / downside_vol, 2) if downside_vol > 0 else None

    calmar = (
        round(total_ret_pct / abs(max_dd_pct), 2)
        if max_dd_pct < 0
        else None
    )
    excess_ret = (
        round(total_ret_pct - benchmark_return_1y_pct, 2)
        if benchmark_return_1y_pct is not None
        else None
    )

    # Fama-French 3-Factor Expected Return: Rf + b_mkt*ERP + b_smb*SMB + b_hml*HML
    is_inr = (currency or "INR").upper() == "INR"
    erp = 0.060 if is_inr else 0.050
    smb_prem = 0.025 if is_inr else 0.020
    hml_prem = 0.030 if is_inr else 0.025
    adj_beta = (0.67 * (beta if beta is not None else 1.0)) + 0.33
    adj_beta = min(2.0, max(0.4, adj_beta))

    # Size factor loading (SMB)
    if market_cap is not None and market_cap > 0:
        cap_cr = market_cap / 1e7 if is_inr else market_cap / 1e6
        small_thresh = 5000.0 if is_inr else 2000.0
        large_thresh = 20000.0 if is_inr else 10000.0
        if cap_cr < small_thresh:
            b_smb, size_lbl = 0.70, "Small Cap (+)"
        elif cap_cr < large_thresh:
            b_smb, size_lbl = 0.30, "Mid Cap (+)"
        else:
            b_smb, size_lbl = -0.15, "Large Cap (-)"
    else:
        b_smb, size_lbl = 0.0, "Neutral"

    # Value factor loading (HML) from Book-to-Market (1 / P/B)
    if price_to_book is not None and price_to_book > 0:
        if price_to_book <= 2.0:
            b_hml, val_lbl = 0.60, "Value (+)"
        elif price_to_book <= 4.5:
            b_hml, val_lbl = 0.10, "Blend"
        else:
            b_hml, val_lbl = -0.40, "Growth (-)"
    else:
        b_hml, val_lbl = 0.0, "Neutral"

    ff3_ret_pct = round(
        (rf + adj_beta * erp + b_smb * smb_prem + b_hml * hml_prem) * 100.0, 2
    )

    # Fama-French 5-Factor + Carhart Momentum (RMW + CMA + WML)
    rmw_prem = 0.025 if is_inr else 0.020
    cma_prem = 0.020 if is_inr else 0.015
    wml_prem = 0.030 if is_inr else 0.025
    b_rmw, qual_lbl = 0.0, "Neutral"
    if roe is not None:
        roe_v = roe * 100.0 if abs(roe) <= 1.5 else roe
        if roe_v >= 15.0:
            b_rmw, qual_lbl = 0.50, "Robust (+)"
        elif roe_v < 8.0:
            b_rmw, qual_lbl = -0.40, "Weak (-)"
    b_cma = 0.0
    if asset_growth_pct is not None:
        if asset_growth_pct <= 12.0:
            b_cma = 0.40
        elif asset_growth_pct >= 25.0:
            b_cma = -0.35
    if total_ret_pct >= 15.0:
        b_wml, mom_lbl = 0.50, "Positive (+)"
    elif total_ret_pct <= -10.0:
        b_wml, mom_lbl = -0.40, "Negative (-)"
    else:
        b_wml, mom_lbl = 0.0, "Neutral"

    ff5_ret_pct = round(
        (
            rf
            + adj_beta * erp
            + b_smb * smb_prem
            + b_hml * hml_prem
            + b_rmw * rmw_prem
            + b_cma * cma_prem
            + b_wml * wml_prem
        )
        * 100.0,
        2,
    )

    # Systematic vs. Idiosyncratic Risk Decomposition + Tracking Error + Capture Ratios
    r_squared_pct: Optional[float] = None
    tracking_error_pct: Optional[float] = None
    specific_risk_pct: Optional[float] = None
    up_capture_pct: Optional[float] = None
    down_capture_pct: Optional[float] = None
    if benchmark_points and len(benchmark_points) >= 20:
        b_map = {
            str(p.get("date")): float(p["close"])
            for p in benchmark_points
            if p.get("date") and p.get("close") and float(p["close"]) > 0
        }
        s_map = {
            str(p.get("date")): float(p["close"])
            for p in points[-252:]
            if p.get("date") and p.get("close") and float(p["close"]) > 0
        }
        common_dates = sorted(set(b_map.keys()) & set(s_map.keys()))
        if len(common_dates) >= 20:
            s_arr = np.asarray([s_map[d] for d in common_dates], dtype=float)
            b_arr = np.asarray([b_map[d] for d in common_dates], dtype=float)
            s_ret = np.diff(s_arr) / s_arr[:-1]
            b_ret = np.diff(b_arr) / b_arr[:-1]
            if len(s_ret) >= 15 and float(np.std(b_ret)) > 0:
                corr = float(np.corrcoef(s_ret, b_ret)[0, 1])
                if not math.isnan(corr):
                    r2 = min(1.0, max(0.0, corr ** 2))
                    r_squared_pct = round(r2 * 100.0, 1)
                    specific_risk_pct = round(ann_vol_pct * math.sqrt(1.0 - r2), 2)
                te = float(np.std(s_ret - b_ret, ddof=1)) * math.sqrt(252.0) * 100.0
                tracking_error_pct = round(te, 2)
                up_mask = b_ret > 0
                if np.any(up_mask) and float(np.mean(b_ret[up_mask])) > 0:
                    up_capture_pct = round(
                        (float(np.mean(s_ret[up_mask])) / float(np.mean(b_ret[up_mask]))) * 100.0,
                        1,
                    )
                down_mask = b_ret < 0
                if np.any(down_mask) and float(np.mean(b_ret[down_mask])) < 0:
                    down_capture_pct = round(
                        (float(np.mean(s_ret[down_mask])) / float(np.mean(b_ret[down_mask]))) * 100.0,
                        1,
                    )

    skew_val: Optional[float] = None
    if daily_std > 0 and len(returns) >= 20:
        mean_r = float(np.mean(returns))
        skew_val = round(float(np.mean(((returns - mean_r) / daily_std) ** 3)), 2)

    # Baker & Haugen (2012) Behavioral Expected Return Model:
    # 24M Low-Vol + Institutional Crowding + Profitability (ROE) + Glamour Penalty + 1Y Stability
    h_score = 50
    if vol_24m_pct < 22.0:
        h_score += 20
    elif vol_24m_pct <= 32.0:
        h_score += 5
    else:
        h_score -= 15

    if institutional_pct is not None:
        if vol_24m_pct > 28.0 and institutional_pct > 35.0:
            h_score -= 10  # Agency-driven crowding into volatile glamour stocks
        elif vol_24m_pct < 22.0 and institutional_pct < 25.0:
            h_score += 5  # Under-owned low-volatility stock

    if roe is not None:
        roe_pct = roe * 100.0 if abs(roe) <= 1.5 else roe
        if roe_pct >= 15.0:
            h_score += 15
        elif roe_pct < 8.0:
            h_score -= 10

    if pe_ratio is not None and pe_ratio > 0:
        if pe_ratio <= 18.0:
            h_score += 10
        elif pe_ratio >= 35.0:
            h_score -= 10

    if total_ret_pct > 5.0:
        h_score += 5
    elif total_ret_pct < -15.0:
        h_score -= 5

    h_score = max(0, min(100, h_score))
    if h_score >= 65:
        h_signal = "LOW-VOL QUALITY"
    elif h_score >= 45:
        h_signal = "BALANCED"
    else:
        h_signal = "HIGH-VOL GLAMOUR"
    # Haugen expected return tilts around CAPM baseline by behavioral alpha (-3% to +4%)
    haugen_ret_pct = round(
        (rf + adj_beta * erp) * 100.0 + ((h_score - 50) / 50.0) * 3.5, 2
    )

    return RiskMetrics(
        trading_days=len(closes),
        annualized_return_1y_pct=total_ret_pct,
        annualized_volatility_pct=ann_vol_pct,
        var_95_1d_pct=var_95_pct,
        cvar_95_1d_pct=cvar_95_pct,
        max_drawdown_1y_pct=max_dd_pct,
        sharpe_ratio_1y=sharpe,
        sortino_ratio_1y=sortino,
        calmar_ratio_1y=calmar,
        benchmark_label=benchmark_label,
        benchmark_return_1y_pct=benchmark_return_1y_pct,
        excess_return_1y_pct=excess_ret,
        vix_label=vix_label,
        vix_value=vix_value,
        r_squared_pct=r_squared_pct,
        tracking_error_pct=tracking_error_pct,
        specific_risk_pct=specific_risk_pct,
        up_capture_pct=up_capture_pct,
        down_capture_pct=down_capture_pct,
        skewness=skew_val,
        ff3_expected_return_pct=ff3_ret_pct,
        ff3_size_factor=size_lbl,
        ff3_value_factor=val_lbl,
        ff5_expected_return_pct=ff5_ret_pct,
        ff5_quality_factor=qual_lbl,
        ff5_momentum_factor=mom_lbl,
        haugen_score=h_score,
        haugen_signal=h_signal,
        haugen_expected_return_pct=haugen_ret_pct,
    )
