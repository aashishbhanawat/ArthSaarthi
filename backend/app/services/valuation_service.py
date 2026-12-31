"""Expert intrinsic valuation engine (Sector Playbooks, CAPM WACC, 2-Stage DCF, Reverse DCF, Monte Carlo)."""

import math
import uuid
from typing import Dict, List, Optional

import numpy as np

from app.schemas.asset_detail import (
    AssetFinancialStatements,
    AssetFundamentals,
    AssetValuationResponse,
    ExpectedReturnInput,
    ExpectedReturnResponse,
    MonteCarloResult,
    ReverseDcfResult,
    SensitivityCell,
    ThreePePrinciplesResult,
    ValuationAssumptions,
    ValuationModelResult,
    WaccBreakdown,
)

_PLAYBOOK_DEFAULT_MULTIPLES: Dict[str, tuple[float, float]] = {
    "CONSUMER_PHARMA": (25.0, 16.0),
    "IT_TECH": (22.0, 15.0),
    "INSURANCE": (20.0, 12.0),
    "BANK_NBFC": (15.0, 10.0),
    "HOLDING_CONGLOMERATE": (15.0, 10.0),
    "MANUFACTURING_CYCLICAL": (18.0, 12.0),
}


def _default_multiples(
    playbook: str,
    financials: Optional[AssetFinancialStatements],
) -> tuple[float, float]:
    """Compute default (target_pe, target_ev_ebitda) from historical median P/E + playbook."""
    pb_pe, pb_ev = _PLAYBOOK_DEFAULT_MULTIPLES.get(playbook, (18.0, 12.0))
    if financials and financials.annual_pnl:
        hist_pes: List[float] = []
        for period in financials.annual_pnl:
            if period.label == "TTM":
                continue
            hp = period.metrics.get("historical_price")
            p_eps = period.metrics.get("eps")
            if hp and p_eps and hp > 0 and p_eps > 0:
                ratio = hp / p_eps
                if 3.0 <= ratio <= 80.0:
                    hist_pes.append(ratio)
        if len(hist_pes) >= 2:
            return round(float(np.median(hist_pes)), 1), pb_ev
    return pb_pe, pb_ev


def detect_sector_playbook(
    sector: Optional[str],
    industry: Optional[str],
    latest_bs: Dict[str, Optional[float]],
) -> str:
    """Auto-detect the valuation/forensics playbook from sector, industry, and balance sheet."""
    text = f"{sector or ''} {industry or ''}".lower()
    if "insurance" in text:
        return "INSURANCE"
    if any(k in text for k in ("bank", "nbfc", "credit", "financial")):
        return "BANK_NBFC"
    if "deposits" in latest_bs:
        return "BANK_NBFC"
    if any(k in text for k in ("technology", "software", "it services", "saas")):
        return "IT_TECH"
    if any(k in text for k in ("consumer", "fmcg", "healthcare", "pharma", "retail")):
        return "CONSUMER_PHARMA"
    inv = latest_bs.get("investments")
    ta = latest_bs.get("total_assets")
    if "holding" in text or (inv and ta and ta > 0 and (inv / ta) > 0.40):
        return "HOLDING_CONGLOMERATE"
    return "MANUFACTURING_CYCLICAL"


def _estimate_revenue_cagr(
    financials: Optional[AssetFinancialStatements], default_pct: float = 10.0
) -> float:
    if not financials:
        return default_pct
    revs = [
        p.metrics.get("revenue")
        for p in financials.annual_pnl
        if p.period_end != "TTM"
        and p.metrics.get("revenue")
        and p.metrics["revenue"] > 0
    ]
    if len(revs) < 2:
        return default_pct
    cagr = ((revs[-1] / revs[0]) ** (1.0 / (len(revs) - 1)) - 1.0) * 100.0
    return round(min(20.0, max(5.0, cagr)), 1)


def _estimate_eps_cagr(financials: Optional[AssetFinancialStatements]) -> Optional[float]:
    if not financials or not financials.annual_pnl:
        return None
    bs_by_date = {b.period_end: b.metrics for b in financials.annual_balance_sheet}
    series: List[float] = []
    for p in financials.annual_pnl:
        if p.period_end == "TTM" or p.label == "TTM":
            continue
        eps_val = p.metrics.get("eps")
        if eps_val is None:
            pat = p.metrics.get("net_profit")
            sh = bs_by_date.get(p.period_end, {}).get("shares_count")
            if pat is not None and sh and sh > 0:
                eps_val = pat / sh
            elif pat is not None:
                eps_val = pat
        if eps_val is not None:
            series.append(eps_val)

    # Trim leading non-positive years so turnarounds still yield a valid CAGR
    first_pos_idx = next((i for i, v in enumerate(series) if v > 0), None)
    if first_pos_idx is None:
        return None
    pos_tail = [v for v in series[first_pos_idx:] if v > 0]
    if len(pos_tail) < 2:
        return None
    years = max(1, len(series) - 1 - first_pos_idx)
    cagr = ((pos_tail[-1] / pos_tail[0]) ** (1.0 / years) - 1.0) * 100.0
    return round(cagr, 2)


def _upside(fair_val: float, current_price: Optional[float]) -> Optional[float]:
    if current_price is None or current_price <= 0:
        return None
    return round(((fair_val - current_price) / current_price) * 100.0, 2)


def _build_capm_wacc(
    *,
    currency: str,
    fundamentals: Optional[AssetFundamentals],
    latest_pnl: Dict[str, Optional[float]],
    total_debt: float,
    unit_mult: float,
) -> WaccBreakdown:
    rf = 7.0 if currency == "INR" else 4.2
    erp = 6.0 if currency == "INR" else 4.8
    beta_raw = (fundamentals.beta if fundamentals and fundamentals.beta is not None else 1.0)
    beta_raw = max(0.3, min(2.5, float(beta_raw)))
    beta_adj = round((2.0 / 3.0) * beta_raw + (1.0 / 3.0) * 1.0, 2)
    ke = rf + beta_adj * erp

    interest_exp = (latest_pnl.get("interest") or 0.0) * unit_mult
    pbt = (latest_pnl.get("pbt") or 0.0) * unit_mult
    tax = abs(latest_pnl.get("tax_amount") or 0.0) * unit_mult
    eff_tax = min(0.35, max(0.0, tax / pbt)) if pbt > 0 else 0.25

    pre_tax_kd = (interest_exp / total_debt) * 100.0 if total_debt > 0 and interest_exp > 0 else 8.5
    pre_tax_kd = max(4.0, min(15.0, pre_tax_kd))
    kd_after_tax = pre_tax_kd * (1.0 - eff_tax)

    mcap = float(fundamentals.market_cap) if fundamentals and fundamentals.market_cap else 0.0
    total_cap = mcap + total_debt
    debt_wt = (total_debt / total_cap) if total_cap > 0 else 0.0
    wacc = ke * (1.0 - debt_wt) + kd_after_tax * debt_wt

    return WaccBreakdown(
        risk_free_rate_pct=round(rf, 2),
        beta_raw=round(beta_raw, 2),
        beta_adjusted=beta_adj,
        erp_pct=round(erp, 2),
        cost_of_equity_pct=round(ke, 2),
        cost_of_debt_after_tax_pct=round(kd_after_tax, 2),
        debt_weight_pct=round(debt_wt * 100.0, 2),
        wacc_pct=round(max(7.0, min(20.0, wacc)), 2),
    )


def _dcf_fair_value(
    base_fcf: float,
    g: float,
    r: float,
    tg: float,
    net_debt: float,
    shares: float,
    years: int = 10,
) -> float:
    """2-Stage (5Y high growth + 5Y linear fade to terminal) FCFF DCF."""
    if r <= tg or shares <= 0 or base_fcf <= 0:
        return 0.0
    pv_sum = 0.0
    fcf_t = base_fcf
    for yr in range(1, years + 1):
        if yr <= 5:
            yr_g = g
        else:
            fade = (yr - 5) / max(1, years - 5)
            yr_g = g + (tg - g) * fade
        fcf_t *= 1.0 + yr_g
        pv_sum += fcf_t / ((1.0 + r) ** yr)
    tv = (fcf_t * (1.0 + tg)) / (r - tg)
    pv_tv = tv / ((1.0 + r) ** years)
    return max(0.0, (pv_sum + pv_tv - net_debt) / shares)


def _solve_reverse_dcf_cagr(
    *,
    current_price: Optional[float],
    eps: Optional[float],
    base_fcf: Optional[float],
    shares: Optional[float],
    net_debt: float,
    r: float,
    tg: float,
    target_pe: float,
) -> ReverseDcfResult:
    """Binary search implied 5Y EPS & FCFF CAGR baked into current_price."""
    if not current_price or current_price <= 0:
        return ReverseDcfResult()

    implied_eps_cagr: Optional[float] = None
    if eps and eps > 0:
        lo, hi = -0.20, 0.60
        for _ in range(30):
            mid = (lo + hi) / 2.0
            # Tijori-style 5Y EPS * Exit P/E discounted at r
            pv = (eps * ((1.0 + mid) ** 5) * target_pe) / ((1.0 + r) ** 5)
            if pv < current_price:
                lo = mid
            else:
                hi = mid
        implied_eps_cagr = round(((lo + hi) / 2.0) * 100.0, 2)

    implied_fcff_cagr: Optional[float] = None
    if base_fcf and base_fcf > 0 and shares and shares > 0 and r > tg:
        lo, hi = -0.15, 0.50
        for _ in range(30):
            mid = (lo + hi) / 2.0
            val = _dcf_fair_value(base_fcf, mid, r, tg, net_debt, shares)
            if val < current_price:
                lo = mid
            else:
                hi = mid
        implied_fcff_cagr = round(((lo + hi) / 2.0) * 100.0, 2)

    return ReverseDcfResult(
        implied_eps_cagr_pct=implied_eps_cagr,
        implied_fcff_cagr_pct=implied_fcff_cagr,
    )


def _run_monte_carlo(
    *,
    base_fcf: Optional[float],
    shares: Optional[float],
    net_debt: float,
    g_pct: float,
    r_pct: float,
    tg_pct: float,
    current_price: Optional[float],
    seed: int = 42,
    simulations: int = 2000,
) -> Optional[MonteCarloResult]:
    if not base_fcf or base_fcf <= 0 or not shares or shares <= 0:
        return None
    rng = np.random.default_rng(seed)
    g_arr = rng.triangular(max(0.0, g_pct - 5.0), g_pct, min(30.0, g_pct + 5.0), simulations) / 100.0
    r_arr = np.clip(rng.normal(r_pct, 1.2, simulations), tg_pct + 1.5, 25.0) / 100.0
    tg = tg_pct / 100.0

    # Vectorized 10Y 2-stage DCF
    pv_sum = np.zeros(simulations)
    fcf_t = np.full(simulations, float(base_fcf))
    for yr in range(1, 11):
        yr_g = g_arr if yr <= 5 else g_arr + (tg - g_arr) * ((yr - 5) / 5.0)
        fcf_t = fcf_t * (1.0 + yr_g)
        pv_sum += fcf_t / ((1.0 + r_arr) ** yr)
    tv = (fcf_t * (1.0 + tg)) / np.maximum(0.01, r_arr - tg)
    pv_tv = tv / ((1.0 + r_arr) ** 10)
    vals = np.maximum(0.0, (pv_sum + pv_tv - net_debt) / shares)

    p10, p25, p50, p75, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
    prob_under = (
        round(float(np.mean(vals > current_price) * 100.0), 1)
        if current_price and current_price > 0
        else None
    )
    return MonteCarloResult(
        simulations=simulations,
        p10=round(float(p10), 2),
        p25=round(float(p25), 2),
        p50=round(float(p50), 2),
        p75=round(float(p75), 2),
        p90=round(float(p90), 2),
        prob_undervalued_pct=prob_under,
    )


def _compute_three_pe_principles(
    *,
    g_sec_yield_pct: float,
    financials: Optional[AssetFinancialStatements],
    fallback_eps: Optional[float],
    shares: Optional[float],
    unit_mult: float,
    base_fcf: Optional[float],
    latest_pat_raw: Optional[float],
    current_price: Optional[float],
    g_pct: float,
) -> Optional[ThreePePrinciplesResult]:
    """Compute 3 P/E Principles & Maximum Investable Buy Price."""
    if g_sec_yield_pct <= 0:
        return None

    eps_series: List[float] = []
    if financials and financials.annual_pnl:
        bs_by_date = {b.period_end: b.metrics for b in financials.annual_balance_sheet}
        for p in financials.annual_pnl:
            if p.period_end == "TTM" or p.label == "TTM":
                continue
            p_eps = p.metrics.get("eps")
            if p_eps is None:
                pat_m = p.metrics.get("net_profit")
                sh_m = bs_by_date.get(p.period_end, {}).get("shares_count") or shares
                if pat_m is not None and sh_m and sh_m > 0:
                    p_eps = (pat_m * unit_mult) / sh_m
            if p_eps is not None:
                eps_series.append(float(p_eps))

    if eps_series:
        latest_annual_eps = eps_series[-1]
        recent_3 = eps_series[-3:]
        avg_3y_eps = sum(recent_3) / len(recent_3)
        cons_eps = min(latest_annual_eps, avg_3y_eps)
    elif fallback_eps is not None:
        cons_eps = float(fallback_eps)
    else:
        return None

    if cons_eps <= 0:
        return None
    cons_eps = round(cons_eps, 2)
    base_pe = round(100.0 / g_sec_yield_pct, 2)

    ssgr_cushion = 0.0
    if financials and financials.annual_pnl and financials.annual_balance_sheet:
        from app.services.forensics_service import compute_ssgr_and_sales_cagr

        ssgr_pct, _, sales_cagr_pct = compute_ssgr_and_sales_cagr(
            financials.annual_pnl, financials.annual_balance_sheet
        )
        if ssgr_pct is not None:
            ref_growth = sales_cagr_pct if sales_cagr_pct is not None else g_pct
            ssgr_cushion = max(0.0, ssgr_pct - ref_growth)
    ssgr_premium = round(ssgr_cushion / 10.0, 2)

    fcf_pct = 0.0
    if base_fcf is not None and latest_pat_raw is not None and latest_pat_raw > 0:
        pat_abs = latest_pat_raw * unit_mult
        if pat_abs > 0:
            fcf_pct = min(150.0, max(0.0, (base_fcf / pat_abs) * 100.0))
    fcf_premium = round(fcf_pct / 10.0, 2)

    curr_mkt_pe = (
        round(current_price / cons_eps, 2)
        if current_price is not None and current_price > 0
        else None
    )
    ey_pct = (
        round((1.0 / curr_mkt_pe) * 100.0, 2)
        if curr_mkt_pe is not None and curr_mkt_pe > 0
        else None
    )
    ey_gate = "PASS" if (ey_pct is not None and ey_pct > g_sec_yield_pct) else "FAIL"

    # Gates pass when SSGR provides a positive cushion AND Earnings Yield clears G-Sec (or CMP absent)
    gates_passed = (ssgr_cushion > 0.0) and (ey_pct is None or ey_pct > g_sec_yield_pct)
    if gates_passed:
        max_inv_pe = round(base_pe + ssgr_premium + fcf_premium, 2)
    else:
        max_inv_pe = round(base_pe * 0.70, 2)

    max_buy_price = round(max_inv_pe * cons_eps, 2)
    return ThreePePrinciplesResult(
        g_sec_yield_pct=round(g_sec_yield_pct, 2),
        base_investable_pe=base_pe,
        conservative_eps=cons_eps,
        ssgr_moat_pe_premium=ssgr_premium,
        fcf_moat_pe_premium=fcf_premium,
        max_investable_pe=max_inv_pe,
        gates_passed=gates_passed,
        maximum_buy_price=max_buy_price,
        current_market_pe=curr_mkt_pe,
        earnings_yield_pct=ey_pct,
        ey_vs_gsec_gate=ey_gate,
    )


def calculate_asset_valuation(
    *,
    asset_id: uuid.UUID,
    ticker_symbol: str,
    currency: str,
    sector: Optional[str],
    industry: Optional[str] = None,
    current_price: Optional[float],
    fundamentals: Optional[AssetFundamentals],
    financials: Optional[AssetFinancialStatements],
    playbook_override: Optional[str] = None,
    growth_rate_pct: Optional[float] = None,
    discount_rate_pct: Optional[float] = None,
    terminal_growth_pct: Optional[float] = None,
    target_pe: Optional[float] = None,
    target_ev_ebitda: Optional[float] = None,
    holding_discount_pct: float = 40.0,
    capex_override: Optional[float] = None,
) -> AssetValuationResponse:
    """Compute sector-aware intrinsic valuation models, CAPM WACC, Reverse DCF, and Monte Carlo."""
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

    playbook = playbook_override or detect_sector_playbook(sector, industry, latest_bs)
    is_financial = playbook in ("BANK_NBFC", "INSURANCE")

    share_source = "unavailable"
    shares = fundamentals.shares_outstanding if fundamentals else None
    if shares and shares > 0:
        share_source = "fundamentals.shares_outstanding"
    elif fundamentals and fundamentals.market_cap and current_price and current_price > 0:
        shares = fundamentals.market_cap / current_price
        share_source = "fundamentals.market_cap / current_price"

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

    wacc_breakdown = _build_capm_wacc(
        currency=currency,
        fundamentals=fundamentals,
        latest_pnl=latest_pnl,
        total_debt=total_debt,
        unit_mult=unit_mult,
    )

    default_term = 4.5 if currency == "INR" else 3.0
    g_pct = growth_rate_pct if growth_rate_pct is not None else _estimate_revenue_cagr(financials)
    r_pct = discount_rate_pct if discount_rate_pct is not None else wacc_breakdown.wacc_pct
    tg_pct = terminal_growth_pct if terminal_growth_pct is not None else default_term
    if tg_pct >= r_pct:
        tg_pct = max(1.0, r_pct - 2.0)

    default_pe, default_ev = _default_multiples(playbook, financials)
    pe_mult = target_pe if target_pe is not None else default_pe
    ev_ebitda_mult = target_ev_ebitda if target_ev_ebitda is not None else default_ev

    assumptions = ValuationAssumptions(
        growth_rate_pct=round(g_pct, 2),
        discount_rate_pct=round(r_pct, 2),
        terminal_growth_pct=round(tg_pct, 2),
        target_pe=round(pe_mult, 2),
        target_ev_ebitda=round(ev_ebitda_mult, 2),
    )

    eps = latest_pnl.get("eps")
    if eps is None and fundamentals and fundamentals.pe_ratio and current_price and fundamentals.pe_ratio > 0:
        eps = current_price / fundamentals.pe_ratio

    bvps = fundamentals.book_value if fundamentals else None
    if bvps is None and latest_bs.get("equity") is not None and shares and shares > 0:
        bvps = (latest_bs["equity"] * unit_mult) / shares

    cf_source = financials.source if financials else "fundamentals"
    cf_period = (
        financials.annual_cash_flow[-1].label
        if (financials and financials.annual_cash_flow)
        else "N/A"
    )
    unit_label = "Cr" if (financials and financials.unit == "INR_CR") else currency
    dcf_status = "NOT_APPLICABLE" if is_financial else "OK"
    dcf_status_reason: Optional[str] = None
    dcf_inputs_note: Optional[str] = None

    base_fcf: Optional[float] = None
    if not is_financial:
        if capex_override is not None and latest_cf.get("operating_cash_flow") is not None:
            cfo_val = latest_cf["operating_cash_flow"]
            capex_val = abs(capex_override)
            base_fcf = (cfo_val - capex_val) * unit_mult
            dcf_inputs_note = (
                f"Source: {cf_source} ({cf_period}) CFO {cfo_val:,.2f} {unit_label} "
                f"- User Capex {capex_val:,.2f} {unit_label} = {base_fcf / unit_mult:,.2f} {unit_label} | "
                f"Shares: {shares:,.0f} ({share_source})"
                if shares
                else None
            )
        elif latest_cf.get("free_cash_flow") is not None:
            base_fcf = latest_cf["free_cash_flow"] * unit_mult
            dcf_inputs_note = (
                f"Source: {cf_source} ({cf_period}) Reported FCF {latest_cf['free_cash_flow']:,.2f} {unit_label} | "
                f"Shares: {shares:,.0f} ({share_source})"
                if shares
                else None
            )
        elif latest_cf.get("operating_cash_flow") is not None and latest_cf.get("capex") is not None:
            cfo_val = latest_cf["operating_cash_flow"]
            capex_val = abs(latest_cf["capex"])
            base_fcf = (cfo_val - capex_val) * unit_mult
            dcf_inputs_note = (
                f"Source: {cf_source} ({cf_period}) CFO {cfo_val:,.2f} {unit_label} "
                f"- Capex {capex_val:,.2f} {unit_label} = {base_fcf / unit_mult:,.2f} {unit_label} | "
                f"Shares: {shares:,.0f} ({share_source})"
                if shares
                else None
            )
        elif latest_cf.get("operating_cash_flow") is not None:
            # Missing capex must not be silently treated as 0.0
            dcf_status = "CAPEX_UNAVAILABLE"
            dcf_status_reason = (
                f"Capex unavailable in {cf_source} ({cf_period}) cash-flow statement "
                f"(CFO {latest_cf['operating_cash_flow']:,.2f} {unit_label} present, but Capex and FCF are missing). "
                "Default DCF, Reverse DCF (FCFF), Sensitivity, and Monte Carlo are withheld. "
                "Enter a Capex override to run a scenario."
            )
        elif not latest_cf and fundamentals and fundamentals.free_cash_flow is not None:
            base_fcf = fundamentals.free_cash_flow
            dcf_inputs_note = (
                f"Source: yfinance fundamentals FCF {base_fcf / unit_mult:,.2f} {unit_label} | "
                f"Shares: {shares:,.0f} ({share_source})"
                if shares
                else None
            )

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

    # 1. 2-Stage 10Y DCF (FCFF)
    if not is_financial and base_fcf and base_fcf > 0 and shares and shares > 0 and r > tg:
        dcf_price = round(_dcf_fair_value(base_fcf, g, r, tg, net_debt, shares), 2)
        models.append(
            ValuationModelResult(
                model_name="2-Stage DCF (10Y FCFF)",
                intrinsic_value=dcf_price,
                upside_pct=_upside(dcf_price, current_price),
                summary=f"5Y @ {g_pct:.1f}% fading to {tg_pct:.1f}%, {r_pct:.1f}% WACC",
            )
        )

        # 1b. SSGR-Based Intrinsic Value (Dr. Vijay Malik sustainable growth DCF)
        if financials and financials.annual_pnl and financials.annual_balance_sheet:
            from app.services.forensics_service import compute_ssgr_and_sales_cagr

            ssgr_pct, ssgr_yrs, _ = compute_ssgr_and_sales_cagr(
                financials.annual_pnl, financials.annual_balance_sheet
            )
            if ssgr_pct is not None and ssgr_pct > 0:
                g_ssgr = min(0.25, max(0.03, ssgr_pct / 100.0))
                ssgr_dcf = round(
                    _dcf_fair_value(
                        base_fcf=base_fcf,
                        g=g_ssgr,
                        r=r,
                        tg=tg,
                        net_debt=net_debt,
                        shares=shares,
                    ),
                    2,
                )
                models.append(
                    ValuationModelResult(
                        model_name="SSGR Intrinsic Value",
                        intrinsic_value=ssgr_dcf,
                        upside_pct=_upside(ssgr_dcf, current_price),
                        summary=f"10Y DCF @ {ssgr_pct:.1f}% Self-Sustainable Growth ({ssgr_yrs}Y median)",
                    )
                )

    # 2. Residual Income (10Y with ROE Persistence omega=0.7) for Banks/NBFCs/Insurance
    if is_financial and roe is not None and bvps and bvps > 0 and r > tg:
        omega = 0.70
        ri_pv = 0.0
        ri_t = bvps * (roe - r)
        for yr in range(1, 11):
            ri_pv += (ri_t * (omega ** (yr - 1))) / ((1.0 + r) ** yr)
        term_ri = (ri_t * (omega ** 10)) / max(0.01, (r + 1.0 - omega) * ((1.0 + r) ** 10))
        ri_price = round(max(0.0, bvps + ri_pv + term_ri), 2)
        models.append(
            ValuationModelResult(
                model_name="Residual Income (ROE ω=0.7)",
                intrinsic_value=ri_price,
                upside_pct=_upside(ri_price, current_price),
                summary=f"BVPS {bvps:.1f} + 10Y PV Excess Return ({roe * 100:.1f}% ROE)",
            )
        )

    # 3. Graham Number & Graham Growth
    if eps and eps > 0 and bvps and bvps > 0:
        graham = round(math.sqrt(22.5 * eps * bvps), 2)
        models.append(
            ValuationModelResult(
                model_name="Graham Number",
                intrinsic_value=graham,
                upside_pct=_upside(graham, current_price),
                summary=f"SQRT(22.5 × EPS {eps:.2f} × BVPS {bvps:.2f})",
            )
        )
    if eps and eps > 0:
        aaa_yield = 7.5 if currency == "INR" else 5.0
        g_cap = min(15.0, max(0.0, g_pct))
        graham_growth = round(eps * (8.5 + 2.0 * g_cap) * (4.4 / aaa_yield), 2)
        models.append(
            ValuationModelResult(
                model_name="Graham Growth",
                intrinsic_value=graham_growth,
                upside_pct=_upside(graham_growth, current_price),
                summary=f"EPS {eps:.2f} × (8.5 + 2×{g_cap:.1f}%) × (4.4/{aaa_yield:.1f}% AAA)",
            )
        )

    # 3b. Dhandho Owner Earnings (for non-financials)
    if not is_financial and shares and shares > 0:
        cfo_raw = latest_cf.get("operating_cash_flow")
        capex_raw = latest_cf.get("capex")
        pat_raw = latest_pnl.get("net_profit")
        depr_raw = latest_pnl.get("depreciation")
        owner_earnings: Optional[float] = None
        if cfo_raw is not None and capex_raw is not None:
            owner_earnings = (cfo_raw - abs(capex_raw)) * unit_mult
        elif pat_raw is not None and depr_raw is not None:
            owner_earnings = (pat_raw + depr_raw * 0.5) * unit_mult
        if owner_earnings and owner_earnings > 0 and r > tg:
            oe_g = min(g, 0.08)
            oe_val = max(0.0, (owner_earnings * (1.0 + oe_g) / max(0.03, r - tg)) - net_debt)
            oe_price = round(oe_val / shares, 2)
            models.append(
                ValuationModelResult(
                    model_name="Dhandho Owner Earnings",
                    intrinsic_value=oe_price,
                    upside_pct=_upside(oe_price, current_price),
                    summary=f"Owner Earnings @ {oe_g * 100:.1f}% growth, {r_pct:.1f}% WACC",
                )
            )

    # 3c. 3 P/E Principles & Maximum Investable Buy Price
    three_pe = _compute_three_pe_principles(
        g_sec_yield_pct=wacc_breakdown.risk_free_rate_pct,
        financials=financials,
        fallback_eps=eps,
        shares=shares,
        unit_mult=unit_mult,
        base_fcf=base_fcf,
        latest_pat_raw=latest_pnl.get("net_profit"),
        current_price=current_price,
        g_pct=g_pct,
    )
    if three_pe is not None:
        models.append(
            ValuationModelResult(
                model_name="3 P/E Investable Buy Price",
                intrinsic_value=three_pe.maximum_buy_price,
                upside_pct=_upside(three_pe.maximum_buy_price, current_price),
                summary=(
                    f"Max Inv. P/E {three_pe.max_investable_pe:.2f}x × Cons. EPS {three_pe.conservative_eps:.2f} "
                    f"({'Gates PASS' if three_pe.gates_passed else '30% Gate Discount'})"
                ),
            )
        )

    # 4. Peter Lynch Fair Value & DDM
    div_yield_pct = (fundamentals.dividend_yield or 0.0) if fundamentals else 0.0
    ke = wacc_breakdown.cost_of_equity_pct / 100.0
    dps: Optional[float] = None
    if latest_pnl.get("dividend_amount") and shares and shares > 0:
        dps = (latest_pnl["dividend_amount"] * unit_mult) / shares
    elif current_price and div_yield_pct > 0:
        dps = current_price * (div_yield_pct / 100.0)
    if dps and dps > 0 and (div_yield_pct >= 1.0 or playbook in ("INSURANCE", "BANK_NBFC")):
        ddm_g = min(max(0.02, g * 0.5), 0.06, max(0.01, ke - 0.02))
        if ke > ddm_g:
            ddm_price = round(dps * (1.0 + ddm_g) / (ke - ddm_g), 2)
            models.append(
                ValuationModelResult(
                    model_name="DDM (Gordon Growth)",
                    intrinsic_value=ddm_price,
                    upside_pct=_upside(ddm_price, current_price),
                    summary=f"DPS {dps:.2f} @ {ddm_g * 100:.1f}% div growth, {ke * 100:.1f}% Ke",
                )
            )
    if eps and eps > 0:
        lynch_pe = min(30.0, max(8.0, g_pct + div_yield_pct))
        lynch_val = round(eps * lynch_pe, 2)
        models.append(
            ValuationModelResult(
                model_name="Peter Lynch Fair Value",
                intrinsic_value=lynch_val,
                upside_pct=_upside(lynch_val, current_price),
                summary=f"EPS {eps:.2f} × ({g_pct:.1f}% growth + {div_yield_pct:.1f}% div yield)",
            )
        )

        pe_val = round(eps * pe_mult, 2)
        models.append(
            ValuationModelResult(
                model_name=f"Earnings Multiple ({pe_mult:.1f}x P/E)",
                intrinsic_value=pe_val,
                upside_pct=_upside(pe_val, current_price),
                summary=f"EPS {eps:.2f} × {pe_mult:.1f}x target P/E",
            )
        )

    # 5. EV / EBITDA & Growth EV/Sales (Rule of 40)
    if not is_financial and ebitda and ebitda > 0 and shares and shares > 0:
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

    rev_latest = (latest_pnl.get("revenue") or 0.0) * unit_mult
    if not is_financial and rev_latest > 0 and shares and shares > 0:
        ebitda_margin_pct = (ebitda / rev_latest) * 100.0 if ebitda and ebitda > 0 else 15.0
        rule_of_40 = g_pct + ebitda_margin_pct
        target_ev_sales = round(min(10.0, max(1.2, rule_of_40 / 10.0)), 2)
        ev_sales_eq = max(0.0, (rev_latest * target_ev_sales) - net_debt)
        ev_sales_price = round(ev_sales_eq / shares, 2)
        models.append(
            ValuationModelResult(
                model_name=f"EV/Sales (Rule of 40: {target_ev_sales:.1f}x)",
                intrinsic_value=ev_sales_price,
                upside_pct=_upside(ev_sales_price, current_price),
                summary=f"Growth {g_pct:.1f}% + Margin {ebitda_margin_pct:.1f}% = Rule of {rule_of_40:.0f}",
            )
        )

    # 6. SOTP for Holding Companies / Conglomerates
    inv_val = (latest_bs.get("investments") or 0.0) * unit_mult
    if playbook == "HOLDING_CONGLOMERATE" and inv_val > 0 and shares and shares > 0:
        core_ev = (ebitda * ev_ebitda_mult) if (ebitda and ebitda > 0) else 0.0
        sotp_eq = max(0.0, core_ev + inv_val * (1.0 - holding_discount_pct / 100.0) - net_debt)
        sotp_price = round(sotp_eq / shares, 2)
        models.append(
            ValuationModelResult(
                model_name=f"SOTP ({holding_discount_pct:.0f}% HoldCo Disc.)",
                intrinsic_value=sotp_price,
                upside_pct=_upside(sotp_price, current_price),
                summary=f"Core EV + Investments × (1 - {holding_discount_pct:.0f}%) - Net Debt",
            )
        )

    # Reverse DCF
    hist_eps_cagr = _estimate_eps_cagr(financials)
    rev_dcf = _solve_reverse_dcf_cagr(
        current_price=current_price,
        eps=eps,
        base_fcf=base_fcf if not is_financial else None,
        shares=shares,
        net_debt=net_debt,
        r=r,
        tg=tg,
        target_pe=pe_mult,
    )
    rev_dcf.historical_eps_cagr_pct = hist_eps_cagr
    if rev_dcf.implied_eps_cagr_pct is not None and hist_eps_cagr is not None:
        rev_dcf.verdict = (
            "CONSERVATIVE"
            if rev_dcf.implied_eps_cagr_pct <= hist_eps_cagr
            else "PRICING_IN_ACCELERATION"
        )

    # Monte Carlo & Sensitivity Matrix (non-financial DCF)
    mc = (
        _run_monte_carlo(
            base_fcf=base_fcf,
            shares=shares,
            net_debt=net_debt,
            g_pct=g_pct,
            r_pct=r_pct,
            tg_pct=tg_pct,
            current_price=current_price,
        )
        if not is_financial
        else None
    )

    sens: List[SensitivityCell] = []
    if not is_financial and base_fcf and base_fcf > 0 and shares and shares > 0:
        for dw in (-1.5, 0.0, 1.5):
            for dt in (-0.5, 0.0, 0.5):
                w_i = max(tg_pct + 1.0, r_pct + dw)
                t_i = max(1.0, tg_pct + dt)
                fv = round(_dcf_fair_value(base_fcf, g, w_i / 100.0, t_i / 100.0, net_debt, shares), 2)
                sens.append(
                    SensitivityCell(
                        wacc_pct=round(w_i, 2),
                        terminal_growth_pct=round(t_i, 2),
                        fair_value=fv,
                    )
                )

    composite = round(sum(m.intrinsic_value for m in models) / len(models), 2) if models else None
    comp_upside = _upside(composite, current_price) if composite is not None else None
    if comp_upside is None:
        verdict = "INSUFFICIENT_DATA"
    elif comp_upside >= 15.0:
        verdict = "UNDERVALUED"
    elif comp_upside <= -15.0:
        verdict = "OVERVALUED"
    else:
        verdict = "FAIRLY_VALUED"

    # Investment Style Classification (VALUE | GROWTH | BLEND)
    pe_cur = fundamentals.pe_ratio if fundamentals else None
    pb_cur = fundamentals.price_to_book if fundamentals else None
    if g_pct >= 14.0 or (pe_cur is not None and pe_cur >= 28.0) or (pb_cur is not None and pb_cur >= 4.5):
        if div_yield_pct < 1.5:
            inv_style = "GROWTH"
            style_rationale = f"High growth ({g_pct:.1f}% CAGR) / premium multiples with reinvestment focus"
        else:
            inv_style = "BLEND"
            style_rationale = f"GARP profile: {g_pct:.1f}% growth with {div_yield_pct:.1f}% dividend yield"
    elif (
        (pe_cur is not None and pe_cur <= 16.0)
        or (pb_cur is not None and pb_cur <= 2.0)
        or div_yield_pct >= 2.0
    ):
        inv_style = "VALUE"
        style_rationale = "Modest valuation multiples / strong dividend yield relative to book & earnings"
    else:
        inv_style = "BLEND"
        style_rationale = f"Balanced GARP profile ({g_pct:.1f}% growth, {pe_cur:.1f}x P/E)" if pe_cur else "Balanced Growth & Value characteristics"

    return AssetValuationResponse(
        asset_id=asset_id,
        ticker_symbol=ticker_symbol,
        currency=currency,
        current_price=current_price,
        is_financial_sector=is_financial,
        playbook=playbook,
        investment_style=inv_style,
        style_rationale=style_rationale,
        assumptions=assumptions,
        wacc_breakdown=wacc_breakdown,
        models=models,
        reverse_dcf=rev_dcf if (rev_dcf.implied_eps_cagr_pct or rev_dcf.implied_fcff_cagr_pct) else None,
        three_pe_principles=three_pe,
        monte_carlo=mc,
        sensitivity_matrix=sens,
        composite_fair_value=composite,
        composite_upside_pct=comp_upside,
        verdict=verdict,
        dcf_status=dcf_status,
        dcf_status_reason=dcf_status_reason,
        dcf_inputs_note=dcf_inputs_note,
    )


def compute_expected_return(
    asset_id: uuid.UUID,
    ticker_symbol: str,
    currency: str,
    current_price: Optional[float],
    fundamentals: Optional[AssetFundamentals],
    financials: Optional[AssetFinancialStatements],
    inputs: Optional[ExpectedReturnInput] = None,
    updated_at: Optional[str] = None,
) -> ExpectedReturnResponse:
    """Compute N-year annualized expected return from EPS growth, exit P/E, and dividend yield."""
    inp = inputs or ExpectedReturnInput()
    horizon = inp.horizon_years

    ttm_eps: Optional[float] = None
    if current_price and fundamentals and fundamentals.pe_ratio and fundamentals.pe_ratio > 0:
        ttm_eps = current_price / float(fundamentals.pe_ratio)
    elif financials and financials.annual_pnl:
        latest_eps = financials.annual_pnl[-1].metrics.get("eps")
        if latest_eps is not None:
            ttm_eps = float(latest_eps)

    current_pe: Optional[float] = None
    if current_price and current_price > 0 and ttm_eps and ttm_eps > 0:
        current_pe = round(current_price / ttm_eps, 2)
    elif fundamentals and fundamentals.pe_ratio and fundamentals.pe_ratio > 0:
        current_pe = round(float(fundamentals.pe_ratio), 2)

    eps_cagr = inp.eps_cagr_pct
    if eps_cagr is None:
        est = _estimate_eps_cagr(financials)
        eps_cagr = round(min(40.0, max(-20.0, est)), 1) if est is not None else 12.0

    div_yield = inp.dividend_yield_pct
    if div_yield is None:
        div_yield = round(float(fundamentals.dividend_yield or 0.0), 2) if fundamentals else 0.0

    latest_bs = (
        financials.annual_balance_sheet[-1].metrics
        if financials and financials.annual_balance_sheet
        else {}
    )
    playbook = detect_sector_playbook(None, None, latest_bs)
    default_pe, _ = _default_multiples(playbook, financials)
    target_pe = inp.target_exit_pe
    if target_pe is None:
        target_pe = round(min(60.0, current_pe), 1) if current_pe else default_pe

    if not current_price or current_price <= 0 or not ttm_eps or ttm_eps <= 0:
        return ExpectedReturnResponse(
            asset_id=asset_id,
            ticker_symbol=ticker_symbol,
            currency=currency,
            current_price=current_price,
            ttm_eps=round(ttm_eps, 2) if ttm_eps is not None else None,
            current_pe=current_pe,
            horizon_years=horizon,
            eps_cagr_pct=eps_cagr,
            dividend_yield_pct=div_yield,
            target_exit_pe=target_pe,
            signal="N/A",
            rationale="Positive TTM EPS and current market price are required to project exit P/E return.",
            updated_at=updated_at,
        )

    terminal_eps = ttm_eps * ((1.0 + eps_cagr / 100.0) ** horizon)
    if terminal_eps <= 0:
        return ExpectedReturnResponse(
            asset_id=asset_id,
            ticker_symbol=ticker_symbol,
            currency=currency,
            current_price=current_price,
            ttm_eps=round(ttm_eps, 2),
            current_pe=current_pe,
            horizon_years=horizon,
            eps_cagr_pct=eps_cagr,
            dividend_yield_pct=div_yield,
            target_exit_pe=target_pe,
            projected_eps_terminal=round(terminal_eps, 2),
            signal="UNATTRACTIVE",
            rationale="Projected terminal EPS is non-positive under the assumed EPS growth rate.",
            updated_at=updated_at,
        )

    exit_price = terminal_eps * target_pe
    price_cagr_pct = (((exit_price / current_price) ** (1.0 / horizon)) - 1.0) * 100.0
    total_ret = price_cagr_pct + div_yield
    rerating_pct = (
        ((((target_pe / current_pe) ** (1.0 / horizon)) - 1.0) * 100.0)
        if current_pe and current_pe > 0
        else 0.0
    )

    if total_ret >= 15.0:
        signal = "ATTRACTIVE"
        rationale = f"Projected {total_ret:.1f}% p.a. meets >=15% hurdle rate over {horizon}Y."
    elif total_ret >= 10.0:
        signal = "REASONABLE"
        rationale = f"Projected {total_ret:.1f}% p.a. offers reasonable 10–15% annualized compounding."
    else:
        signal = "UNATTRACTIVE"
        rationale = f"Projected {total_ret:.1f}% p.a. falls below 10% hurdle rate at {target_pe:.1f}x exit P/E."

    return ExpectedReturnResponse(
        asset_id=asset_id,
        ticker_symbol=ticker_symbol,
        currency=currency,
        current_price=round(current_price, 2),
        ttm_eps=round(ttm_eps, 2),
        current_pe=current_pe,
        horizon_years=horizon,
        eps_cagr_pct=round(eps_cagr, 2),
        dividend_yield_pct=round(div_yield, 2),
        target_exit_pe=round(target_pe, 2),
        projected_eps_terminal=round(terminal_eps, 2),
        projected_exit_price=round(exit_price, 2),
        price_cagr_pct=round(price_cagr_pct, 2),
        total_expected_return_pct=round(total_ret, 2),
        eps_growth_contribution_pct=round(eps_cagr, 2),
        multiple_rerating_contribution_pct=round(rerating_pct, 2),
        dividend_contribution_pct=round(div_yield, 2),
        signal=signal,
        rationale=rationale,
        updated_at=updated_at,
    )
