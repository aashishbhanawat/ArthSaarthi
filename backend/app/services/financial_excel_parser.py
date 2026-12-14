"""Parser for user-uploaded Screener.in and Trendlyne Excel financial exports."""

import io
import logging
from calendar import monthrange
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

logger = logging.getLogger(__name__)

# Canonical row label mappings across Corporate, Insurance, Banking, and NBFC templates
_PNL_MAP: Dict[str, str] = {
    "sales": "revenue",
    "revenue": "revenue",
    "total revenue": "revenue",
    "operating revenue": "revenue",
    "raw material cost": "raw_material_cost",
    "change in inventory": "change_in_inventory",
    "power and fuel": "power_and_fuel",
    "other mfr. exp": "other_mfr_exp",
    "employee cost": "employee_cost",
    "selling and admin": "selling_and_admin",
    "other expenses": "other_expenses",
    "expenses": "expenses",
    "total expenses": "expenses",
    "operating profit": "operating_profit",
    "financing profit": "operating_profit",
    "ebitda": "operating_profit",
    "opm %": "operating_margin_pct",
    "opm": "operating_margin_pct",
    "financing margin %": "operating_margin_pct",
    "other income": "other_income",
    "interest": "interest",
    "depreciation": "depreciation",
    "profit before tax": "pbt",
    "tax %": "tax_pct",
    "tax": "tax_amount",
    "net profit": "net_profit",
    "net income": "net_profit",
    "dividend amount": "dividend_amount",
    "eps in rs": "eps",
    "eps": "eps",
    "gross npa %": "gross_npa_pct",
    "net npa %": "net_npa_pct",
    "dividend payout %": "dividend_payout_pct",
}

_BS_MAP: Dict[str, str] = {
    "equity capital": "equity_capital",
    "equity share capital": "equity_capital",
    "share capital": "equity_capital",
    "reserves": "reserves",
    "reserves & surplus": "reserves",
    "deposits": "deposits",
    "borrowings": "total_debt",
    "borrowing": "total_debt",
    "total debt": "total_debt",
    "other liabilities": "other_liabilities",
    "total liabilities": "total_liabilities",
    "fixed assets": "fixed_assets",
    "net block": "fixed_assets",
    "cwip": "cwip",
    "capital work in progress": "cwip",
    "investments": "investments",
    "other assets": "other_assets",
    "total assets": "total_assets",
    "total": "total_assets",
    "receivables": "receivables",
    "inventory": "inventory",
    "cash & bank": "cash_and_equivalents",
    "no. of equity shares": "shares_count",
}

_CF_MAP: Dict[str, str] = {
    "cash from operating activity": "operating_cash_flow",
    "operating cash flow": "operating_cash_flow",
    "cash from investing activity": "investing_cash_flow",
    "investing cash flow": "investing_cash_flow",
    "cash from financing activity": "financing_cash_flow",
    "financing cash flow": "financing_cash_flow",
    "net cash flow": "net_cash_flow",
    "free cash flow": "free_cash_flow",
}

_SECTION_MAPS: Dict[str, Dict[str, str]] = {
    "PNL": _PNL_MAP,
    "BALANCE_SHEET": _BS_MAP,
    "CASH_FLOW": _CF_MAP,
}


def _parse_period_date(val: Any) -> Optional[date]:
    """Parse Excel header cell (datetime, date, or 'Mar-26' / 'Mar 2026') to month-end date."""
    if val is None:
        return None
    if isinstance(val, datetime):
        d = val.date()
        return date(d.year, d.month, monthrange(d.year, d.month)[1])
    if isinstance(val, date):
        return date(val.year, val.month, monthrange(val.year, val.month)[1])

    s = str(val).strip()
    if not s or s.upper() == "TTM":
        return None

    for fmt in ("%Y-%m-%d", "%b-%Y", "%b %Y", "%b-%y", "%b %y", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(s, fmt).date()
            return date(dt.year, dt.month, monthrange(dt.year, dt.month)[1])
        except ValueError:
            continue
    return None


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").rstrip("%")
    if not s or s in ("-", "--", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _finalize_records(records: List[Dict[str, Any]]) -> None:
    """Compute derived equity (Balance Sheet) and operating_profit (Annual P&L)."""
    for rec in records:
        m = rec["data_json"]
        if rec["statement_type"] == "BALANCE_SHEET":
            eq_cap = m.get("equity_capital")
            res = m.get("reserves")
            if eq_cap is not None or res is not None:
                m["equity"] = (eq_cap or 0.0) + (res or 0.0)
        elif rec["statement_type"] == "PNL":
            if m.get("operating_profit") is None:
                pbt = m.get("pbt")
                if pbt is not None:
                    m["operating_profit"] = round(
                        pbt
                        + (m.get("interest") or 0.0)
                        + (m.get("depreciation") or 0.0)
                        - (m.get("other_income") or 0.0),
                        2,
                    )
            rev = m.get("revenue")
            op = m.get("operating_profit")
            if rev is not None and op is not None:
                if m.get("expenses") is None:
                    m["expenses"] = round(rev - op, 2)
                if m.get("operating_margin_pct") is None and rev > 0:
                    m["operating_margin_pct"] = round((op / rev) * 100.0, 2)


def _normalize_company_tokens(text: str) -> set[str]:
    """Normalize company/ticker text into meaningful uppercase tokens."""
    stop_words = {
        "THE",
        "LTD",
        "LIMITED",
        "CORP",
        "CORPORATION",
        "INC",
        "PVT",
        "PRIVATE",
        "CO",
        "COMPANY",
        "OF",
        "AND",
        "INDIA",
    }
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.upper())
    tokens = {t for t in cleaned.split() if len(t) >= 2 and t not in stop_words}
    return tokens


def _company_matches(
    excel_company: str, expected_name: Optional[str], expected_ticker: Optional[str]
) -> bool:
    """Return True if Excel COMPANY NAME reasonably matches the target asset."""
    excel_tokens = _normalize_company_tokens(excel_company)
    if not excel_tokens:
        return True
    target_tokens = set()
    if expected_name:
        target_tokens |= _normalize_company_tokens(expected_name)
    if expected_ticker:
        target_tokens |= _normalize_company_tokens(expected_ticker)
    if not target_tokens:
        return True
    if excel_tokens & target_tokens:
        return True
    # Also allow substring match for compact tickers (e.g. HDFCBANK vs HDFC BANK)
    compact_excel = "".join(ch for ch in excel_company.upper() if ch.isalnum())
    if expected_ticker:
        compact_ticker = "".join(
            ch for ch in expected_ticker.upper() if ch.isalnum()
        )
        if compact_ticker and compact_ticker in compact_excel:
            return True
    return False


def parse_screener_excel(
    content: bytes,
    expected_name: Optional[str] = None,
    expected_ticker: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Parse Screener.in exported .xlsx using ONLY the 'Data Sheet' tab,
    ignoring all other user-customized tabs.
    """
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    target_sheet = None
    for name in wb.sheetnames:
        if name.strip().lower() == "data sheet":
            target_sheet = wb[name]
            break

    if target_sheet is None:
        wb.close()
        raise ValueError(
            "Screener 'Data Sheet' tab not found. Please upload an unmodified Screener.in Excel export."
        )

    section_headers: Dict[str, Tuple[str, str]] = {
        "PROFIT & LOSS": ("ANNUAL", "PNL"),
        "QUARTERS": ("QUARTERLY", "PNL"),
        "BALANCE SHEET": ("ANNUAL", "BALANCE_SHEET"),
        "CASH FLOW": ("ANNUAL", "CASH_FLOW"),
    }

    records_map: Dict[Tuple[str, str, date], Dict[str, Optional[float]]] = {}
    current_section: Optional[Tuple[str, str]] = None
    period_cols: List[Tuple[int, date]] = []
    annual_pnl_cols: List[Tuple[int, date]] = []

    for row in target_sheet.iter_rows(values_only=True):
        if not row or row[0] is None:
            continue
        col_a = str(row[0]).strip()
        upper_a = col_a.upper().rstrip(":").strip()

        if upper_a == "COMPANY NAME" and len(row) > 1 and row[1] is not None:
            excel_company = str(row[1]).strip()
            if (expected_name or expected_ticker) and not _company_matches(
                excel_company, expected_name, expected_ticker
            ):
                wb.close()
                raise ValueError(
                    f"Uploaded Screener Excel is for '{excel_company}', "
                    f"which does not match '{expected_name or expected_ticker}'."
                )
            continue

        if upper_a == "PRICE" and annual_pnl_cols:
            for col_idx, p_date in annual_pnl_cols:
                if col_idx < len(row):
                    val = _to_float(row[col_idx])
                    if val is not None:
                        key = ("ANNUAL", "PNL", p_date)
                        if key in records_map:
                            records_map[key]["historical_price"] = val
            current_section = None
            period_cols = []
            continue

        if upper_a in section_headers:
            current_section = section_headers[upper_a]
            period_cols = []
            continue

        if upper_a in ("PRICE", "DERIVED", "META"):
            current_section = None
            period_cols = []
            continue

        if current_section is None:
            continue

        if upper_a in ("NARRATION", "REPORT DATE"):
            period_cols = []
            for idx, cell_val in enumerate(row[1:], start=1):
                p_date = _parse_period_date(cell_val)
                if p_date is not None:
                    period_cols.append((idx, p_date))
            if current_section == ("ANNUAL", "PNL") and period_cols:
                annual_pnl_cols = list(period_cols)
            continue

        if not period_cols:
            continue

        period_type, stmt_type = current_section
        canon_key = _SECTION_MAPS[stmt_type].get(col_a.lower().rstrip("+").strip())
        if not canon_key:
            continue

        for col_idx, p_date in period_cols:
            if col_idx >= len(row):
                continue
            val = _to_float(row[col_idx])
            if val is None:
                continue
            key = (period_type, stmt_type, p_date)
            if key not in records_map:
                records_map[key] = {}
            records_map[key][canon_key] = val

    wb.close()
    records = [
        {
            "source": "SCREENER_EXCEL",
            "period_type": p_type,
            "statement_type": s_type,
            "period_end_date": p_date,
            "data_json": metrics,
            "unit": "INR_CR",
        }
        for (p_type, s_type, p_date), metrics in records_map.items()
        if metrics
    ]
    _finalize_records(records)
    return records


def parse_trendlyne_excel(content: bytes) -> List[Dict[str, Any]]:
    """
    Parse Trendlyne exported .xlsx financial statements, ignoring unrecognized tabs.
    """
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    sheet_targets: Dict[str, Tuple[str, str]] = {
        "annual": ("ANNUAL", "PNL"),
        "profit & loss": ("ANNUAL", "PNL"),
        "quarterly": ("QUARTERLY", "PNL"),
        "quarters": ("QUARTERLY", "PNL"),
        "balance sheet": ("ANNUAL", "BALANCE_SHEET"),
        "cash flow": ("ANNUAL", "CASH_FLOW"),
    }

    records_map: Dict[Tuple[str, str, date], Dict[str, Optional[float]]] = {}

    for sheet_name in wb.sheetnames:
        norm_name = sheet_name.strip().lower()
        target = next(
            (val for key, val in sheet_targets.items() if key in norm_name), None
        )
        if target is None:
            continue

        period_type, stmt_type = target
        ws = wb[sheet_name]
        period_cols: List[Tuple[int, date]] = []

        for row in ws.iter_rows(values_only=True):
            if not row or row[0] is None:
                continue
            col_a = str(row[0]).strip()
            if not period_cols:
                parsed = [
                    (idx, _parse_period_date(c))
                    for idx, c in enumerate(row[1:], start=1)
                ]
                valid = [(idx, d) for idx, d in parsed if d is not None]
                if valid:
                    period_cols = valid
                continue

            canon_key = _SECTION_MAPS[stmt_type].get(col_a.lower().strip())
            if not canon_key:
                continue

            for col_idx, p_date in period_cols:
                if col_idx >= len(row):
                    continue
                val = _to_float(row[col_idx])
                if val is None:
                    continue
                key = (period_type, stmt_type, p_date)
                if key not in records_map:
                    records_map[key] = {}
                records_map[key][canon_key] = val

    wb.close()
    if not records_map:
        raise ValueError("No valid financial statement tables found in Trendlyne Excel.")

    records = [
        {
            "source": "TRENDLYNE_EXCEL",
            "period_type": p_type,
            "statement_type": s_type,
            "period_end_date": p_date,
            "data_json": metrics,
            "unit": "INR_CR",
        }
        for (p_type, s_type, p_date), metrics in records_map.items()
        if metrics
    ]
    _finalize_records(records)
    return records
