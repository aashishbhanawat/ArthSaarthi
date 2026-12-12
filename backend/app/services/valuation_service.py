"""Pure-Python intrinsic valuation engine (DCF, Graham Number, Multiples, Justified P/B)."""

import math
import uuid
from typing import List, Optional

from app.schemas.asset_detail import (
    AssetFinancialStatements,
    AssetFundamentals,
    AssetValuationResponse,
    ValuationAssumptions,
    ValuationModelResult,
)


def _estimate_revenue_cagr(
    financials: Optional[AssetFinancialStatements], default_pct: float = 10.0
) -> float:
    """Estimate conservative annual growth % from historical annual revenue."""
    if not financials:
        return default_pct
    revs = [
        p.metrics.get("revenue")
        for p in financials.annual_pnl
        if p.period_end != "TTM" and p.metrics.get("revenue") and p.metrics["revenue"] > 0
    ]
    if len(revs) < 2:
        return default_pct
    n_years = len(revs) - 1
    cagr = ((revs[-1] / revs[0]) ** (1.0 / n_years) - 1.0) * 100.0
    return round(min(20.0, max(5.0, cagr)), 1)


def _upside(fair_val: float, current_price: Optional[float]) -> Optional[float]:
    if current_price is None or current_price <= 0:
        return None
    return round(((fair_val - current_price) / current_price) * 100.0, 2)


def calculate_asset_valuation(
    *,
    asset_id: uuid.UUID,
    ticker_symbol: str,
    currency: str,
    sector: Optional[str],
    current_price: Optional[float],
    fundamentals: Optional[AssetFundamentals],
    financials: Optional[AssetFinancialStatements],
    growth_rate_pct: Optional[float] = None,
    discount_rate_pct: Optional[float] = None,
    terminal_growth_pct: Optional[float] = None,
    target_pe: Optional[float] = None,
    target_ev_ebitda: Optional[float] = None,
) -> AssetValuationResponse:
    """Compute intrinsic valuation models from fundamentals and financial statements."""
    unit_mult = 1e7 if (financials and financials.unit == "INR_CR") else 1.0
    latest_pnl = financials.annual_pnl[-1].metrics if (financials and financials.annual_pnl) else {}
    latest_bs = (
        financials.annual_balance_sheet[-1].metrics
        if (financials and financials.annual_balance_sheet)
        else {}
    )
    latest_cf = (
        financials.annual_cash_flow[-1].metrics
        if (financials and financials.annual_cash_flow)
        else {}
    )

    sector_lower = (sector or "").lower()
    is_financial = (
        any(k in sector_lower for k in ("financial", "bank", "insurance"))
        or "deposits" in latest_bs
    )

    default_disc = 12.0 if currency == "INR" else 10.0
    default_term = 4.5 if currency == "INR" else 3.0
    g_pct = growth_rate_pct if growth_rate_pct is not None else _estimate_revenue_cagr(financials)
    r_pct = discount_rate_pct if discount_rate_pct is not None else default_disc
    tg_pct = terminal_growth_pct if terminal_growth_pct is not None else default_term
    if tg_pct >= r_pct:
        tg_pct = max(1.0, r_pct - 2.0)

    pe_mult = target_pe if target_pe is not None else 18.0
    ev_ebitda_mult = target_ev_ebitda if target_ev_ebitda is not None else 12.0

    assumptions = ValuationAssumptions(
        growth_rate_pct=round(g_pct, 2),
        discount_rate_pct=round(r_pct, 2),
        terminal_growth_pct=round(tg_pct, 2),
        target_pe=round(pe_mult, 2),
        target_ev_ebitda=round(ev_ebitda_mult, 2),
    )

    shares = fundamentals.shares_outstanding if fundamentals else None
    if (not shares or shares <= 0) and fundamentals and fundamentals.market_cap and current_price and current_price > 0:
        shares = fundamentals.market_cap / current_price

    eps = latest_pnl.get("eps")
    if eps is None and fundamentals and fundamentals.pe_ratio and current_price and fundamentals.pe_ratio > 0:
        eps = current_price / fundamentals.pe_ratio

    bvps = fundamentals.book_value if fundamentals else None
    if bvps is None and latest_bs.get("equity") is not None and shares and shares > 0:
        bvps = (latest_bs["equity"] * unit_mult) / shares

    total_debt = (
        latest_bs["total_debt"] * unit_mult
        if latest_bs.get("total_debt") is not None
        else (fundamentals.total_debt if fundamentals else None)
    ) or 0.0
    total_cash = (
        latest_bs["cash_and_equivalents"] * unit_mult
        if latest_bs.get("cash_and_equivalents") is not None
        else (fundamentals.total_cash if fundamentals else None)
    ) or 0.0
    net_debt = total_debt - total_cash

    base_fcf: Optional[float] = None
    if latest_cf.get("free_cash_flow") is not None:
        base_fcf = latest_cf["free_cash_flow"] * unit_mult
    elif latest_cf.get("operating_cash_flow") is not None:
        capex = abs(latest_cf.get("capex") or 0.0)
        base_fcf = (latest_cf["operating_cash_flow"] - capex) * unit_mult
    elif fundamentals and fundamentals.free_cash_flow is not None:
        base_fcf = fundamentals.free_cash_flow

    ebitda: Optional[float] = (
        latest_pnl["ebitda"] * unit_mult
        if latest_pnl.get("ebitda") is not None
        else (fundamentals.ebitda if fundamentals else None)
    )

    roe: Optional[float] = fundamentals.roe if fundamentals else None
    if roe is None and latest_pnl.get("net_profit") is not None and latest_bs.get("equity"):
        eq_raw = latest_bs["equity"] * unit_mult
        if eq_raw > 0:
            roe = (latest_pnl["net_profit"] * unit_mult) / eq_raw

    models: List[ValuationModelResult] = []
    g = g_pct / 100.0
    r = r_pct / 100.0
    tg = tg_pct / 100.0

    # 1. DCF (FCFF) for non-financial corporates
    if not is_financial and base_fcf is not None and base_fcf > 0 and shares and shares > 0 and r > tg:
        pv_sum = 0.0
        fcf_t = base_fcf
        for yr in range(1, 6):
            fcf_t *= 1.0 + g
            pv_sum += fcf_t / ((1.0 + r) ** yr)
        terminal_val = (fcf_t * (1.0 + tg)) / (r - tg)
        pv_terminal = terminal_val / ((1.0 + r) ** 5)
        equity_val = max(0.0, pv_sum + pv_terminal - net_debt)
        dcf_price = round(equity_val / shares, 2)
        models.append(
            ValuationModelResult(
                model_name="DCF (5Y FCFF)",
                intrinsic_value=dcf_price,
                upside_pct=_upside(dcf_price, current_price),
                summary=f"5Y FCF @ {g_pct:.1f}% growth, {r_pct:.1f}% WACC, {tg_pct:.1f}% terminal",
            )
        )

    # 2. Justified P/B for Banks / NBFCs / Financial Services
    if is_financial and roe is not None and roe > tg and bvps is not None and bvps > 0 and r > tg:
        fair_pb = (roe - tg) / (r - tg)
        pb_price = round(max(0.0, fair_pb * bvps), 2)
        models.append(
            ValuationModelResult(
                model_name="Justified P/B (ROE)",
                intrinsic_value=pb_price,
                upside_pct=_upside(pb_price, current_price),
                summary=f"Fair P/B {fair_pb:.2f}x based on {roe * 100:.1f}% ROE & {r_pct:.1f}% CoE",
            )
        )

    # 3. Graham Number
    if eps is not None and eps > 0 and bvps is not None and bvps > 0:
        graham = round(math.sqrt(22.5 * eps * bvps), 2)
        models.append(
            ValuationModelResult(
                model_name="Graham Number",
                intrinsic_value=graham,
                upside_pct=_upside(graham, current_price),
                summary=f"Defensive value using EPS {eps:.2f} & BVPS {bvps:.2f}",
            )
        )

    # 4. Fair P/E Multiple
    if eps is not None and eps > 0:
        pe_val = round(eps * pe_mult, 2)
        models.append(
            ValuationModelResult(
                model_name=f"Earnings Multiple ({pe_mult:.1f}x P/E)",
                intrinsic_value=pe_val,
                upside_pct=_upside(pe_val, current_price),
                summary=f"EPS {eps:.2f} × {pe_mult:.1f}x target P/E",
            )
        )

    # 5. EV / EBITDA Multiple
    if not is_financial and ebitda is not None and ebitda > 0 and shares and shares > 0:
        ev_val = max(0.0, (ebitda * ev_ebitda_mult) - net_debt)
        ev_price = round(ev_val / shares, 2)
        models.append(
            ValuationModelResult(
                model_name=f"EV/EBITDA ({ev_ebitda_mult:.1f}x)",
                intrinsic_value=ev_price,
                upside_pct=_upside(ev_price, current_price),
                summary=f"Target {ev_ebitda_mult:.1f}x EV/EBITDA less net debt",
            )
        )

    composite = (
        round(sum(m.intrinsic_value for m in models) / len(models), 2)
        if models
        else None
    )
    comp_upside = _upside(composite, current_price) if composite is not None else None

    if comp_upside is None:
        verdict = "INSUFFICIENT_DATA"
    elif comp_upside >= 15.0:
        verdict = "UNDERVALUED"
    elif comp_upside <= -15.0:
        verdict = "OVERVALUED"
    else:
        verdict = "FAIRLY_VALUED"

    return AssetValuationResponse(
        asset_id=asset_id,
        ticker_symbol=ticker_symbol,
        currency=currency,
        current_price=current_price,
        is_financial_sector=is_financial,
        assumptions=assumptions,
        models=models,
        composite_fair_value=composite,
        composite_upside_pct=comp_upside,
        verdict=verdict,
    )
