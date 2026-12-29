"""Quant forensics, quality scoring, capital allocation, and common-size engine."""

import uuid
from statistics import median
from typing import Dict, List, Optional

from app.schemas.asset_detail import (
    AssetFinancialStatements,
    AssetForensicsResponse,
    AssetFundamentals,
    CommonSizePeriod,
    ForensicsMetric,
    ManagementQualityChecklistInput,
    ManagementQualityChecklistResponse,
    ManagementQualityItem,
    ValuationBand,
)
from app.services.valuation_service import detect_sector_playbook


def compute_ssgr_and_sales_cagr(
    annual_pnl: List,
    annual_bs: List,
) -> tuple[Optional[float], int, Optional[float]]:
    """Compute Dr. Vijay Malik SSGR (median up to 7Y) and matching-window Sales CAGR."""
    latest_bs = annual_bs[-1].metrics if annual_bs else {}
    bs_by_date = {b.period_end: b.metrics for b in annual_bs}
    window_pnl = [p for p in annual_pnl if p.label != "TTM"][-7:]
    if not window_pnl and annual_pnl:
        window_pnl = annual_pnl[-7:]

    ssgr_samples: List[float] = []
    revs: List[float] = []
    prev_fa: Optional[float] = None
    if len(annual_pnl) > len(window_pnl):
        prior_p = annual_pnl[len(annual_pnl) - len(window_pnl) - 1]
        prior_bs = bs_by_date.get(prior_p.period_end)
        if prior_bs and prior_bs.get("fixed_assets") and prior_bs["fixed_assets"] > 0:
            prev_fa = prior_bs["fixed_assets"]

    for pnl_p in window_pnl:
        rev = pnl_p.metrics.get("revenue")
        if rev and rev > 0:
            revs.append(rev)
        bs_m = bs_by_date.get(pnl_p.period_end) or (latest_bs if pnl_p is window_pnl[-1] else None)
        if not bs_m:
            continue
        fa = bs_m.get("fixed_assets")
        avg_fa = (prev_fa + fa) / 2.0 if (prev_fa and fa and fa > 0) else fa
        if fa and fa > 0:
            prev_fa = fa
        pat = pnl_p.metrics.get("net_profit")
        depr = pnl_p.metrics.get("depreciation") or 0.0
        div = pnl_p.metrics.get("dividend_amount") or 0.0
        if avg_fa and avg_fa > 0 and rev and rev > 0 and pat is not None and pat > 0:
            nfat = rev / avg_fa
            npm = pat / rev
            dpr = min(1.0, max(0.0, div / pat))
            depr_rate = depr / avg_fa
            ssgr_samples.append((nfat * npm * (1.0 - dpr) - depr_rate) * 100.0)

    ssgr_pct = round(float(median(ssgr_samples)), 2) if ssgr_samples else None
    sales_cagr_pct: Optional[float] = None
    if len(revs) >= 2:
        sales_cagr_pct = round(((revs[-1] / revs[0]) ** (1.0 / (len(revs) - 1)) - 1.0) * 100.0, 2)
    return ssgr_pct, len(ssgr_samples), sales_cagr_pct


def _compute_piotroski(
    pnl_curr: Dict[str, Optional[float]],
    pnl_prev: Dict[str, Optional[float]],
    bs_curr: Dict[str, Optional[float]],
    bs_prev: Dict[str, Optional[float]],
    cf_curr: Dict[str, Optional[float]],
) -> Optional[int]:
    """Compute Piotroski F-Score (0-9) from 2 consecutive annual periods."""
    ta_c = bs_curr.get("total_assets")
    ta_p = bs_prev.get("total_assets")
    pat_c = pnl_curr.get("net_profit")
    pat_p = pnl_prev.get("net_profit")
    cfo_c = cf_curr.get("operating_cash_flow")
    if not ta_c or ta_c <= 0 or not ta_p or ta_p <= 0 or pat_c is None or cfo_c is None:
        return None

    score = 0
    roa_c = pat_c / ta_c
    roa_p = (pat_p / ta_p) if pat_p is not None else 0.0
    score += int(roa_c > 0)
    score += int(cfo_c > 0)
    score += int(roa_c > roa_p)
    score += int(cfo_c > pat_c)

    debt_c = bs_curr.get("total_debt") or 0.0
    debt_p = bs_prev.get("total_debt") or 0.0
    score += int((debt_c / ta_c) <= (debt_p / ta_p))

    ca_c, cl_c = bs_curr.get("current_assets"), bs_curr.get("current_liabilities")
    ca_p, cl_p = bs_prev.get("current_assets"), bs_prev.get("current_liabilities")
    if ca_c and cl_c and ca_p and cl_p and cl_c > 0 and cl_p > 0:
        score += int((ca_c / cl_c) > (ca_p / cl_p))
    else:
        score += 1  # Neutral pass when current breakdown is absent (e.g. Screener Data Sheet)

    sh_c, sh_p = bs_curr.get("shares_count"), bs_prev.get("shares_count")
    score += int(sh_c is None or sh_p is None or sh_c <= sh_p * 1.01)

    rev_c, rev_p = pnl_curr.get("revenue"), pnl_prev.get("revenue")
    op_c, op_p = pnl_curr.get("operating_profit"), pnl_prev.get("operating_profit")
    if rev_c and rev_p and rev_c > 0 and rev_p > 0:
        if op_c is not None and op_p is not None:
            score += int((op_c / rev_c) > (op_p / rev_p))
        score += int((rev_c / ta_c) > (rev_p / ta_p))
    return score


def _compute_altman_z(
    pnl_curr: Dict[str, Optional[float]],
    bs_curr: Dict[str, Optional[float]],
    market_cap_raw: Optional[float],
    unit_mult: float,
) -> Optional[float]:
    ta = bs_curr.get("total_assets")
    rev = pnl_curr.get("revenue")
    ebit = pnl_curr.get("operating_profit")
    reserves = bs_curr.get("reserves") or bs_curr.get("equity")
    debt = bs_curr.get("total_debt") or 0.0
    other_liab = bs_curr.get("other_liabilities") or bs_curr.get("current_liabilities") or 0.0
    tl = debt + other_liab
    if not ta or ta <= 0 or tl <= 0 or rev is None or ebit is None or reserves is None or not market_cap_raw:
        return None

    ca = bs_curr.get("current_assets")
    cl = bs_curr.get("current_liabilities")
    if ca is not None and cl is not None:
        wc = ca - cl
    else:
        wc = (bs_curr.get("other_assets") or 0.0) - (bs_curr.get("other_liabilities") or 0.0)

    x1 = wc / ta
    x2 = reserves / ta
    x3 = ebit / ta
    x4 = (market_cap_raw / unit_mult) / tl
    x5 = rev / ta
    return round(1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5, 2)


def _compute_beneish_m(
    pnl_curr: Dict[str, Optional[float]],
    pnl_prev: Dict[str, Optional[float]],
    bs_curr: Dict[str, Optional[float]],
    bs_prev: Dict[str, Optional[float]],
    cf_curr: Dict[str, Optional[float]],
) -> Optional[float]:
    rev_c, rev_p = pnl_curr.get("revenue"), pnl_prev.get("revenue")
    rec_c, rec_p = bs_curr.get("receivables"), bs_prev.get("receivables")
    ta_c, ta_p = bs_curr.get("total_assets"), bs_prev.get("total_assets")
    pat_c = pnl_curr.get("net_profit")
    cfo_c = cf_curr.get("operating_cash_flow")
    if not rev_c or not rev_p or rev_c <= 0 or rev_p <= 0 or not ta_c or not ta_p or rec_c is None or rec_p is None:
        return None
    if rec_p <= 0:
        return None

    dsri = (rec_c / rev_c) / (rec_p / rev_p)
    sgi = rev_c / rev_p
    op_c, op_p = pnl_curr.get("operating_profit"), pnl_prev.get("operating_profit")
    gmi = ((op_p / rev_p) / (op_c / rev_c)) if (op_c and op_p and op_c > 0) else 1.0
    tata = ((pat_c - cfo_c) / ta_c) if (pat_c is not None and cfo_c is not None) else 0.0
    # 5-variable Beneish M-Score approximation when SG&A/PPE breakdown is partial
    m_score = -4.84 + 0.92 * dsri + 0.528 * gmi + 0.892 * sgi + 4.679 * tata
    return round(m_score, 2)


def calculate_asset_forensics(
    *,
    asset_id: uuid.UUID,
    ticker_symbol: str,
    sector: Optional[str],
    industry: Optional[str],
    fundamentals: Optional[AssetFundamentals],
    financials: Optional[AssetFinancialStatements],
    wacc_pct: float = 12.0,
) -> AssetForensicsResponse:
    """Compute Piotroski F-Score, Altman Z, Beneish M, Sloan STA, SSGR, ROIIC & Common-Size P&L."""
    annual_pnl = [p for p in (financials.annual_pnl if financials else []) if p.period_end != "TTM"]
    annual_bs = financials.annual_balance_sheet if financials else []
    annual_cf = financials.annual_cash_flow if financials else []

    latest_bs = annual_bs[-1].metrics if annual_bs else {}
    playbook = detect_sector_playbook(sector, industry, latest_bs)
    is_financial = playbook in ("BANK_NBFC", "INSURANCE")
    unit_mult = 1e7 if (financials and financials.unit == "INR_CR") else 1.0
    mcap_raw = float(fundamentals.market_cap) if fundamentals and fundamentals.market_cap else None

    piotroski = (
        _compute_piotroski(
            annual_pnl[-1].metrics,
            annual_pnl[-2].metrics,
            annual_bs[-1].metrics,
            annual_bs[-2].metrics,
            annual_cf[-1].metrics,
        )
        if len(annual_pnl) >= 2 and len(annual_bs) >= 2 and len(annual_cf) >= 1
        else None
    )

    altman_z = (
        _compute_altman_z(annual_pnl[-1].metrics, latest_bs, mcap_raw, unit_mult)
        if not is_financial and annual_pnl and annual_bs
        else None
    )

    beneish_m = (
        _compute_beneish_m(
            annual_pnl[-1].metrics,
            annual_pnl[-2].metrics,
            annual_bs[-1].metrics,
            annual_bs[-2].metrics,
            annual_cf[-1].metrics,
        )
        if not is_financial and len(annual_pnl) >= 2 and len(annual_bs) >= 2 and len(annual_cf) >= 1
        else None
    )

    # Sloan Ratio (STA) = (PAT - CFO) / Total Assets
    sloan_sta: Optional[float] = None
    if annual_pnl and annual_cf and latest_bs.get("total_assets"):
        pat = annual_pnl[-1].metrics.get("net_profit")
        cfo = annual_cf[-1].metrics.get("operating_cash_flow")
        ta = latest_bs["total_assets"]
        if pat is not None and cfo is not None and ta > 0:
            sloan_sta = round((pat - cfo) / ta, 3)

    # ROIC & ROIC vs WACC Spread
    roic_pct: Optional[float] = None
    roic_spread: Optional[float] = None
    if annual_pnl and latest_bs:
        ebit = annual_pnl[-1].metrics.get("operating_profit")
        eq = latest_bs.get("equity") or 0.0
        debt = latest_bs.get("total_debt") or 0.0
        cash = latest_bs.get("cash_and_equivalents") or 0.0
        inv_cap = eq + debt - cash
        if ebit is not None and inv_cap > 0:
            nopat = ebit * 0.75
            roic_pct = round((nopat / inv_cap) * 100.0, 2)
            roic_spread = round(roic_pct - wacc_pct, 2)

    # Dr. Vijay Malik SSGR (median across up to last 7 annual periods)
    ssgr_pct, ssgr_years, sales_cagr_pct = compute_ssgr_and_sales_cagr(annual_pnl, annual_bs)

    # Capital Allocation: ROIIC & Wealth Creation Ratio
    roiic_pct: Optional[float] = None
    wealth_ratio: Optional[float] = None
    if len(annual_pnl) >= 3 and len(annual_bs) >= 3:
        ebit_start = annual_pnl[0].metrics.get("operating_profit")
        ebit_end = annual_pnl[-1].metrics.get("operating_profit")
        ic_start = (annual_bs[0].metrics.get("equity") or 0.0) + (annual_bs[0].metrics.get("total_debt") or 0.0)
        ic_end = (annual_bs[-1].metrics.get("equity") or 0.0) + (annual_bs[-1].metrics.get("total_debt") or 0.0)
        delta_ic = ic_end - ic_start
        if ebit_start is not None and ebit_end is not None and delta_ic > 0:
            roiic_pct = round(((ebit_end - ebit_start) * 0.75 / delta_ic) * 100.0, 2)

        retained = sum(
            max(0.0, (p.metrics.get("net_profit") or 0.0) - (p.metrics.get("dividend_amount") or 0.0))
            for p in annual_pnl
        )
        p_start = annual_pnl[0].metrics.get("historical_price")
        sh_start = annual_bs[0].metrics.get("shares_count")
        if p_start and sh_start and mcap_raw and retained > 0:
            mcap_start_cr = (p_start * sh_start) / unit_mult
            mcap_end_cr = mcap_raw / unit_mult
            wealth_ratio = round((mcap_end_cr - mcap_start_cr) / retained, 2)

    metrics: List[ForensicsMetric] = [
        ForensicsMetric(
            name="Piotroski F-Score",
            value=float(piotroski) if piotroski is not None else None,
            display_value=f"{piotroski}/9" if piotroski is not None else "N/A",
            status="PASS" if (piotroski is not None and piotroski >= 7) else ("WATCH" if (piotroski is not None and piotroski >= 4) else ("FAIL" if piotroski is not None else "N/A")),
            description="9-signal profitability, leverage, and operating efficiency score",
        ),
        ForensicsMetric(
            name="ROIC vs. WACC Spread",
            value=roic_spread,
            display_value=f"{roic_spread:+.1f}% (ROIC {roic_pct:.1f}%)" if roic_spread is not None and roic_pct is not None else "N/A",
            status="PASS" if (roic_spread is not None and roic_spread > 0) else ("FAIL" if roic_spread is not None else "N/A"),
            description="Positive spread indicates capital allocation creates shareholder value",
        ),
        ForensicsMetric(
            name="Sloan Accruals (STA)",
            value=sloan_sta,
            display_value=f"{sloan_sta:.3f}" if sloan_sta is not None else "N/A",
            status="PASS" if (sloan_sta is not None and sloan_sta <= 0.05) else ("WATCH" if sloan_sta is not None else "N/A"),
            description="(PAT − CFO) / Total Assets; ≤ 0.05 confirms cash-backed earnings",
        ),
        ForensicsMetric(
            name="Altman Z-Score",
            value=altman_z,
            display_value=f"{altman_z:.2f}" if altman_z is not None else "N/A",
            status="PASS" if (altman_z is not None and altman_z >= 3.0) else ("WATCH" if (altman_z is not None and altman_z >= 1.8) else ("FAIL" if altman_z is not None else "N/A")),
            description="Solvency screen (>3.0 Safe, 1.8–3.0 Grey, <1.8 Distress)",
        ),
        ForensicsMetric(
            name="Beneish M-Score",
            value=beneish_m,
            display_value=f"{beneish_m:.2f}" if beneish_m is not None else "N/A",
            status="PASS" if (beneish_m is not None and beneish_m < -1.78) else ("FAIL" if beneish_m is not None else "N/A"),
            description="Earnings manipulation screen (< -1.78 indicates low manipulation risk)",
        ),
        ForensicsMetric(
            name="Self-Sustainable Growth (SSGR)",
            value=ssgr_pct,
            display_value=(
                f"{ssgr_pct:.1f}% (Sales {sales_cagr_pct:.1f}%)"
                if ssgr_pct is not None and sales_cagr_pct is not None
                else (f"{ssgr_pct:.1f}%" if ssgr_pct is not None else "N/A")
            ),
            status=(
                "N/A"
                if ssgr_pct is None
                else (
                    "PASS"
                    if (
                        (sales_cagr_pct is not None and ssgr_pct >= sales_cagr_pct)
                        or (sales_cagr_pct is None and ssgr_pct >= 10.0)
                    )
                    else "WATCH"
                )
            ),
            description=(
                f"Dr. Vijay Malik SSGR ({ssgr_years}Y median): "
                + (
                    "Self-funded (SSGR ≥ Sales growth — no extra debt needed)"
                    if (ssgr_pct is not None and sales_cagr_pct is not None and ssgr_pct >= sales_cagr_pct)
                    else (
                        "Sales growing faster than SSGR — watch for debt/dilution"
                        if (ssgr_pct is not None and sales_cagr_pct is not None)
                        else "Growth achievable without external debt or equity"
                    )
                )
            ),
        ),
        ForensicsMetric(
            name="Incremental ROIC (ROIIC)",
            value=roiic_pct,
            display_value=f"{roiic_pct:.1f}%" if roiic_pct is not None else "N/A",
            status="PASS" if (roiic_pct is not None and roiic_pct >= 12.0) else ("WATCH" if roiic_pct is not None else "N/A"),
            description="After-tax ΔEBIT / ΔInvested Capital over available multi-year history",
        ),
        ForensicsMetric(
            name="Wealth Creation Ratio",
            value=wealth_ratio,
            display_value=f"{wealth_ratio:.2f}x" if wealth_ratio is not None else "N/A",
            status="PASS" if (wealth_ratio is not None and wealth_ratio >= 1.0) else ("FAIL" if wealth_ratio is not None else "N/A"),
            description="ΔMarket Cap / Retained Profits (≥ 1.0x means ₹1 retained created ≥ ₹1 value)",
        ),
    ]

    # Common-size P&L (% of Sales)
    common_size: List[CommonSizePeriod] = []
    cs_keys = (
        "raw_material_cost",
        "power_and_fuel",
        "employee_cost",
        "selling_and_admin",
        "depreciation",
        "interest",
        "operating_profit",
        "net_profit",
    )
    for p in annual_pnl[-5:]:
        rev = p.metrics.get("revenue")
        if not rev or rev <= 0:
            continue
        items_pct = {
            k: round((p.metrics[k] / rev) * 100.0, 2)
            for k in cs_keys
            if p.metrics.get(k) is not None
        }
        if items_pct:
            common_size.append(CommonSizePeriod(label=p.label, items_pct=items_pct))

    # Efficiency, Financial Ratios & Sector KPIs
    ratios: List[ForensicsMetric] = []
    latest_pnl_m = annual_pnl[-1].metrics if annual_pnl else {}
    latest_cf_m = annual_cf[-1].metrics if annual_cf else {}
    rev_latest = latest_pnl_m.get("revenue")
    pat_latest = latest_pnl_m.get("net_profit")
    ebit_latest = latest_pnl_m.get("operating_profit")
    int_latest = latest_pnl_m.get("interest")
    eq_latest = latest_bs.get("equity")
    debt_latest = latest_bs.get("total_debt")
    ta_latest = latest_bs.get("total_assets")
    rec_latest = latest_bs.get("receivables")
    inv_latest = latest_bs.get("inventory")
    cfo_latest = latest_cf_m.get("operating_cash_flow")
    capex_latest = latest_cf_m.get("capex")
    fcf_latest = latest_cf_m.get("free_cash_flow")
    if fcf_latest is None and cfo_latest is not None and capex_latest is not None:
        fcf_latest = cfo_latest - abs(capex_latest)

    rec_days = (
        round((rec_latest / rev_latest) * 365.0, 1)
        if (not is_financial and rec_latest is not None and rev_latest and rev_latest > 0)
        else None
    )
    inv_days = (
        round((inv_latest / rev_latest) * 365.0, 1)
        if (not is_financial and playbook != "IT_TECH" and inv_latest is not None and rev_latest and rev_latest > 0)
        else None
    )
    if rec_days is not None:
        ratios.append(
            ForensicsMetric(
                name="Receivable Days",
                value=rec_days,
                display_value=f"{rec_days:.1f} d",
                status="PASS" if rec_days <= 60 else ("WATCH" if rec_days <= 120 else "FAIL"),
                description="Average collection period (Receivables / Revenue × 365)",
            )
        )
    if inv_days is not None:
        ratios.append(
            ForensicsMetric(
                name="Inventory Days",
                value=inv_days,
                display_value=f"{inv_days:.1f} d",
                status="PASS" if inv_days <= 90 else ("WATCH" if inv_days <= 150 else "FAIL"),
                description="Inventory holding period (Inventory / Revenue × 365)",
            )
        )
    if rec_days is not None and inv_days is not None:
        ccc = round(rec_days + inv_days, 1)
        ratios.append(
            ForensicsMetric(
                name="Working Capital Days",
                value=ccc,
                display_value=f"{ccc:.1f} d",
                status="PASS" if ccc <= 120 else ("WATCH" if ccc <= 200 else "FAIL"),
                description="Receivable Days + Inventory Days",
            )
        )
    if fcf_latest is not None and pat_latest and pat_latest > 0:
        fcf_pat = round((fcf_latest / pat_latest) * 100.0, 1)
        ratios.append(
            ForensicsMetric(
                name="FCF / PAT",
                value=fcf_pat,
                display_value=f"{fcf_pat:.1f}%",
                status="PASS" if fcf_pat >= 70.0 else ("WATCH" if fcf_pat >= 30.0 else "FAIL"),
                description="Cash conversion of accounting profit into Free Cash Flow",
            )
        )
    if capex_latest is not None and cfo_latest and cfo_latest > 0:
        capex_cfo = round((abs(capex_latest) / cfo_latest) * 100.0, 1)
        ratios.append(
            ForensicsMetric(
                name="CapEx / CFO",
                value=capex_cfo,
                display_value=f"{capex_cfo:.1f}%",
                status="PASS" if capex_cfo <= 60.0 else ("WATCH" if capex_cfo <= 100.0 else "FAIL"),
                description="Share of Operating Cash Flow reinvested in CapEx",
            )
        )
    if debt_latest is not None and eq_latest and eq_latest > 0 and not is_financial:
        de_ratio = round(debt_latest / eq_latest, 2)
        ratios.append(
            ForensicsMetric(
                name="Debt / Equity",
                value=de_ratio,
                display_value=f"{de_ratio:.2f}x",
                status="PASS" if de_ratio <= 0.5 else ("WATCH" if de_ratio <= 1.0 else "FAIL"),
                description="Total Borrowings / Shareholders' Equity",
            )
        )
    if ebit_latest is not None and int_latest and int_latest > 0 and not is_financial:
        icr = round(ebit_latest / int_latest, 1)
        ratios.append(
            ForensicsMetric(
                name="Interest Coverage",
                value=icr,
                display_value=f"{icr:.1f}x",
                status="PASS" if icr >= 4.0 else ("WATCH" if icr >= 2.0 else "FAIL"),
                description="Operating Profit / Interest Expense",
            )
        )
    if pat_latest is not None and eq_latest and eq_latest > 0:
        roe_val = round((pat_latest / eq_latest) * 100.0, 1)
        ratios.append(
            ForensicsMetric(
                name="ROE %",
                value=roe_val,
                display_value=f"{roe_val:.1f}%",
                status="PASS" if roe_val >= 15.0 else ("WATCH" if roe_val >= 10.0 else "FAIL"),
                description="Return on Equity (Net Profit / Equity)",
            )
        )
    # Effective / Marginal Tax Rate %
    tax_pct_val = latest_pnl_m.get("tax_pct")
    if tax_pct_val is None:
        tax_amt = latest_pnl_m.get("tax_amount")
        if tax_amt is None:
            tax_amt = latest_pnl_m.get("tax")
        pbt_val = latest_pnl_m.get("pbt")
        if pbt_val is None:
            pbt_val = latest_pnl_m.get("ebt")
        if tax_amt is not None and pbt_val and pbt_val > 0 and tax_amt >= 0:
            tax_pct_val = round((tax_amt / pbt_val) * 100.0, 1)
    if tax_pct_val is not None:
        ratios.append(
            ForensicsMetric(
                name="Tax Rate %",
                value=tax_pct_val,
                display_value=f"{tax_pct_val:.1f}%",
                status="PASS" if 15.0 <= tax_pct_val <= 30.0 else "WATCH",
                description="Effective Tax Rate (Tax / PBT)",
            )
        )
    # Dividend Payout %
    div_payout_val = latest_pnl_m.get("dividend_payout_pct")
    if div_payout_val is None:
        div_amt = latest_pnl_m.get("dividend_amount")
        if div_amt is not None and pat_latest and pat_latest > 0 and div_amt >= 0:
            div_payout_val = round((div_amt / pat_latest) * 100.0, 1)
    if div_payout_val is not None:
        ratios.append(
            ForensicsMetric(
                name="Dividend Payout %",
                value=div_payout_val,
                display_value=f"{div_payout_val:.1f}%",
                status="PASS" if div_payout_val <= 70.0 else "WATCH",
                description="Share of Net Profit distributed as dividends",
            )
        )
    # Peter Lynch Ratio = (Growth % + Dividend Yield %) / P/E
    pe_curr = fundamentals.pe_ratio if fundamentals else None
    div_y_pct = (fundamentals.dividend_yield or 0.0) if fundamentals else 0.0
    if pe_curr and pe_curr > 0:
        revs_for_lynch = [
            p.metrics.get("revenue")
            for p in annual_pnl
            if p.metrics.get("revenue") and p.metrics["revenue"] > 0
        ]
        if len(revs_for_lynch) >= 2:
            g_lynch = ((revs_for_lynch[-1] / revs_for_lynch[0]) ** (1.0 / (len(revs_for_lynch) - 1)) - 1.0) * 100.0
            g_lynch = min(25.0, max(0.0, g_lynch))
            lynch_ratio = round((g_lynch + div_y_pct) / pe_curr, 2)
            ratios.append(
                ForensicsMetric(
                    name="Peter Lynch Ratio",
                    value=lynch_ratio,
                    display_value=f"{lynch_ratio:.2f}x",
                    status="PASS" if lynch_ratio >= 1.5 else ("WATCH" if lynch_ratio >= 1.0 else "FAIL"),
                    description="(Growth % + Dividend Yield %) / P/E (> 1.5x attractive, ≥ 2.0x strong)",
                )
            )
    # Sector-specific KPIs
    if playbook == "BANK_NBFC":
        if latest_bs.get("gross_npa_pct") is not None:
            gnpa = latest_bs["gross_npa_pct"]
            ratios.append(
                ForensicsMetric(
                    name="Gross NPA %",
                    value=gnpa,
                    display_value=f"{gnpa:.2f}%",
                    status="PASS" if gnpa <= 2.5 else ("WATCH" if gnpa <= 5.0 else "FAIL"),
                    description="Gross Non-Performing Assets %",
                )
            )
        if ta_latest and eq_latest and eq_latest > 0:
            lev = round(ta_latest / eq_latest, 2)
            ratios.append(
                ForensicsMetric(
                    name="Financial Leverage",
                    value=lev,
                    display_value=f"{lev:.2f}x",
                    status="PASS" if lev <= 8.0 else ("WATCH" if lev <= 12.0 else "FAIL"),
                    description="Total Assets / Shareholders' Equity",
                )
            )
    elif playbook == "INSURANCE" and latest_bs.get("investments") and eq_latest and eq_latest > 0:
        flt = round(latest_bs["investments"] / eq_latest, 2)
        ratios.append(
            ForensicsMetric(
                name="Investments / Equity (Float)",
                value=flt,
                display_value=f"{flt:.2f}x",
                status="PASS" if flt >= 2.0 else "WATCH",
                description="Investment book leverage relative to net worth",
            )
        )
    elif playbook == "IT_TECH" and latest_pnl_m.get("employee_cost") and rev_latest and rev_latest > 0:
        emp_pct = round((latest_pnl_m["employee_cost"] / rev_latest) * 100.0, 1)
        ratios.append(
            ForensicsMetric(
                name="Employee Cost %",
                value=emp_pct,
                display_value=f"{emp_pct:.1f}%",
                status="PASS" if emp_pct <= 55.0 else "WATCH",
                description="Employee Cost as % of Revenue",
            )
        )

    # 10Y Historical Valuation Bands (P/E & P/B)
    bs_by_date = {b.period_end: b.metrics for b in annual_bs}
    valuation_bands: List[ValuationBand] = []
    hist_pes: List[float] = []
    hist_pbs: List[float] = []
    for pnl_p in annual_pnl[-10:]:
        if pnl_p.label == "TTM":
            continue
        hp = pnl_p.metrics.get("historical_price")
        if not hp or hp <= 0:
            continue
        p_eps = pnl_p.metrics.get("eps")
        if p_eps and p_eps > 0:
            pe_r = hp / p_eps
            if 3.0 <= pe_r <= 100.0:
                hist_pes.append(pe_r)
        bs_m = bs_by_date.get(pnl_p.period_end)
        if bs_m and bs_m.get("equity") and bs_m.get("shares_count") and bs_m["shares_count"] > 0:
            bvps_p = bs_m["equity"] / bs_m["shares_count"]
            if bvps_p > 0:
                pb_r = hp / bvps_p
                if 0.2 <= pb_r <= 30.0:
                    hist_pbs.append(pb_r)
    if len(hist_pes) >= 2:
        valuation_bands.append(
            ValuationBand(
                metric="P/E Ratio",
                min_val=round(min(hist_pes), 1),
                median_val=round(float(median(hist_pes)), 1),
                max_val=round(max(hist_pes), 1),
                current_val=round(fundamentals.pe_ratio, 1) if fundamentals and fundamentals.pe_ratio else None,
                years=len(hist_pes),
            )
        )
    if len(hist_pbs) >= 2:
        valuation_bands.append(
            ValuationBand(
                metric="P/B Ratio",
                min_val=round(min(hist_pbs), 2),
                median_val=round(float(median(hist_pbs)), 2),
                max_val=round(max(hist_pbs), 2),
                current_val=round(fundamentals.price_to_book, 2) if fundamentals and fundamentals.price_to_book else None,
                years=len(hist_pbs),
            )
        )

    return AssetForensicsResponse(
        asset_id=asset_id,
        ticker_symbol=ticker_symbol,
        playbook=playbook,
        piotroski_score=piotroski,
        altman_z_score=altman_z,
        beneish_m_score=beneish_m,
        sloan_sta=sloan_sta,
        roic_pct=roic_pct,
        roic_wacc_spread_pct=roic_spread,
        ssgr_pct=ssgr_pct,
        roiic_pct=roiic_pct,
        wealth_creation_ratio=wealth_ratio,
        metrics=metrics,
        ratios=ratios,
        valuation_bands=valuation_bands,
        common_size_pnl=common_size,
    )


def evaluate_management_quality(
    asset_id: uuid.UUID,
    ticker_symbol: str,
    financials: Optional[AssetFinancialStatements],
    inputs: ManagementQualityChecklistInput,
    updated_at: Optional[str] = None,
) -> ManagementQualityChecklistResponse:
    """Evaluate 6 Screener / Annual Report management quality & governance checks."""
    annual_pnl = financials.annual_pnl if financials else []
    annual_bs = financials.annual_balance_sheet if financials else []
    latest_pnl = annual_pnl[-1].metrics if annual_pnl else {}
    latest_bs = annual_bs[-1].metrics if annual_bs else {}

    pat = latest_pnl.get("net_profit")
    revenue = latest_pnl.get("revenue")
    net_worth = latest_bs.get("total_equity") or latest_bs.get("net_worth")

    # 1. MD/CEO Remuneration / PAT (%)
    rem_pct = inputs.md_remuneration_pct_pat
    if rem_pct is None and inputs.md_remuneration is not None and pat and pat > 0:
        rem_pct = round((inputs.md_remuneration / pat) * 100.0, 2)

    if rem_pct is not None:
        rem_status = "PASS" if rem_pct <= 3.0 else ("WARN" if rem_pct <= 5.0 else "FAIL")
        rem_disp = f"{rem_pct:.2f}%"
    elif inputs.md_remuneration is not None and (pat is None or pat <= 0):
        rem_status = "WARN"
        rem_disp = "N/A (PAT <= 0)"
    else:
        rem_status = "MISSING"
        rem_disp = "Not entered"

    # 2. Board Independence (%)
    ind_pct = inputs.independent_directors_pct
    if ind_pct is not None:
        ind_status = "PASS" if ind_pct >= 50.0 else ("WARN" if ind_pct >= 33.0 else "FAIL")
        ind_disp = f"{ind_pct:.1f}%"
    else:
        ind_status = "MISSING"
        ind_disp = "Not entered"

    # 3. Audit Firm Quality
    tier = (inputs.audit_firm_tier or "").upper().strip()
    if tier == "BIG4_REPUTED":
        aud_status = "PASS"
        aud_disp = inputs.audit_firm_name or "Big 4 / Reputed"
    elif tier == "MID_TIER":
        aud_status = "WARN"
        aud_disp = inputs.audit_firm_name or "Mid-Tier Firm"
    elif tier == "QUALIFIED_OR_TURNOVER":
        aud_status = "FAIL"
        aud_disp = inputs.audit_firm_name or "Qualified / Turnover"
    else:
        aud_status = "MISSING"
        aud_disp = inputs.audit_firm_name or "Not entered"

    # 4. RPT % of Sales
    rpt_pct = inputs.rpt_pct_sales
    if rpt_pct is None and inputs.rpt_amount is not None and revenue and revenue > 0:
        rpt_pct = round((inputs.rpt_amount / revenue) * 100.0, 2)

    if rpt_pct is not None:
        rpt_status = "PASS" if rpt_pct <= 5.0 else ("WARN" if rpt_pct <= 10.0 else "FAIL")
        rpt_disp = f"{rpt_pct:.2f}%"
    else:
        rpt_status = "MISSING"
        rpt_disp = "Not entered"

    # 5. Contingent Liabilities / Net Worth (%)
    cl_pct = inputs.contingent_liab_pct_nw
    if cl_pct is None and inputs.contingent_liabilities is not None and net_worth and net_worth > 0:
        cl_pct = round((inputs.contingent_liabilities / net_worth) * 100.0, 2)

    if cl_pct is not None:
        cl_status = "PASS" if cl_pct <= 25.0 else ("WARN" if cl_pct <= 50.0 else "FAIL")
        cl_disp = f"{cl_pct:.2f}%"
    elif inputs.contingent_liabilities is not None and (net_worth is None or net_worth <= 0):
        cl_status = "WARN"
        cl_disp = "N/A (Net Worth <= 0)"
    else:
        cl_status = "MISSING"
        cl_disp = "Not entered"

    # 6. Subsidiaries & AGM Quality
    agm_q = (inputs.agm_quality or "").upper().strip()
    subs = inputs.subsidiaries_count
    if agm_q or subs is not None:
        if agm_q == "WEAK" or (subs is not None and subs > 50):
            agm_status = "FAIL" if agm_q == "WEAK" else "WARN"
        elif agm_q == "AVERAGE" or (subs is not None and subs > 20):
            agm_status = "WARN"
        else:
            agm_status = "PASS"
        parts = []
        if subs is not None:
            parts.append(f"{subs} subs")
        if agm_q:
            parts.append(f"AGM: {agm_q.title()}")
        agm_disp = " | ".join(parts)
    else:
        agm_status = "MISSING"
        agm_disp = "Not entered"

    items = [
        ManagementQualityItem(
            key="md_remuneration_pct_pat",
            label="MD/CEO Remuneration / PAT",
            value_display=rem_disp,
            threshold="<= 3.0% (Pass) | <= 5.0% (Warn)",
            status=rem_status,
            description="Checks whether executive compensation is reasonable relative to Net Profit.",
        ),
        ManagementQualityItem(
            key="independent_directors_pct",
            label="Board Independence",
            value_display=ind_disp,
            threshold=">= 50% Independent Directors",
            status=ind_status,
            description="Share of independent directors overseeing promoter/management decisions.",
        ),
        ManagementQualityItem(
            key="audit_firm_tier",
            label="Audit Firm Quality",
            value_display=aud_disp,
            threshold="Big 4 / Reputed National Firm",
            status=aud_status,
            description="Assesses statutory auditor reputation and continuity.",
        ),
        ManagementQualityItem(
            key="rpt_pct_sales",
            label="Related Party Transactions (RPT / Sales)",
            value_display=rpt_disp,
            threshold="<= 5.0% of Revenue",
            status=rpt_status,
            description="Flags potential value leakage via promoter/group entity transactions.",
        ),
        ManagementQualityItem(
            key="contingent_liab_pct_nw",
            label="Contingent Liabilities / Net Worth",
            value_display=cl_disp,
            threshold="<= 25.0% of Net Worth",
            status=cl_status,
            description="Measures off-balance-sheet legal, tax, and guarantee exposure.",
        ),
        ManagementQualityItem(
            key="subsidiaries_agm",
            label="Subsidiaries & AGM Quality",
            value_display=agm_disp,
            threshold="Clean structure & transparent AGM",
            status=agm_status,
            description="Tracks corporate structure complexity and minority-shareholder AGM disclosures.",
        ),
    ]

    score_map = {"PASS": 100.0, "WARN": 50.0, "FAIL": 0.0}
    evaluated = [score_map[i.status] for i in items if i.status in score_map]
    gov_score = round(sum(evaluated) / len(evaluated)) if evaluated else None

    return ManagementQualityChecklistResponse(
        asset_id=asset_id,
        ticker_symbol=ticker_symbol,
        governance_score=gov_score,
        evaluated_count=len(evaluated),
        total_checks=len(items),
        pat_used=round(pat, 2) if pat is not None else None,
        revenue_used=round(revenue, 2) if revenue is not None else None,
        net_worth_used=round(net_worth, 2) if net_worth is not None else None,
        inputs=inputs,
        items=items,
        updated_at=updated_at,
    )
