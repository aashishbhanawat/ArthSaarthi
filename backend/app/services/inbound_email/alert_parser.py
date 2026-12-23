import html
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.schemas.import_session import ParsedTransaction

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

_AMOUNT_RE = re.compile(
    r"(?:INR|Rs\.?|₹)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE
)
_ACCT_LAST4_RE = re.compile(
    r"(?:a/c|acct|account|card)\s*(?:no\.?|ending(?:\s+in)?|xx+|x+|\*+)?\s*[-:]?\s*[xX\*]*(\d{4})\b",
    re.IGNORECASE,
)
_BALANCE_RE = re.compile(
    r"(?:avl\.?\s*bal(?:ance)?|available\s+(?:bal(?:ance)?|limit))\s*(?:is|:)?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)
_MERCHANT_RE = re.compile(
    r"(?:\bat\b|\bto\b|\btowards\b|\bmerchant\b)\s+([A-Za-z0-9 &._*/-]{3,48}?)(?:\s+on\b|\s+via\b|\s+ref\b|\.|\n|$)",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}[-\s][A-Za-z]{3}[-\s]\d{2,4})\b"
)

_BANK_PATTERNS = [
    ("HDFC Bank", re.compile(r"\bhdfc\b", re.IGNORECASE)),
    ("ICICI Bank", re.compile(r"\bicici\b", re.IGNORECASE)),
    ("SBI", re.compile(r"\bsbi\b|state bank of india", re.IGNORECASE)),
    ("Axis Bank", re.compile(r"\baxis\b", re.IGNORECASE)),
    ("Kotak Mahindra Bank", re.compile(r"\bkotak\b", re.IGNORECASE)),
    ("American Express", re.compile(r"\bamex\b|american express", re.IGNORECASE)),
    ("IndusInd Bank", re.compile(r"\bindusind\b", re.IGNORECASE)),
    ("Yes Bank", re.compile(r"\byes bank\b", re.IGNORECASE)),
    ("IDFC First Bank", re.compile(r"\bidfc\b", re.IGNORECASE)),
]


def sanitize_html_to_text(raw_html: str) -> str:
    """Strip scripts, styles, and all HTML tags so raw email HTML is never stored/rendered."""
    if not raw_html:
        return ""
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def _detect_bank(haystack: str) -> Optional[str]:
    for bank_name, pattern in _BANK_PATTERNS:
        if pattern.search(haystack):
            return bank_name
    return None


_COIN_ALLOTMENT_RE = re.compile(
    r"(?:Allotment\s+success\s+(?:Fund\s+Amount\s+)?)?"
    r"(?P<fund>[A-Z0-9][A-Za-z0-9 &()\-/]+?)\s+"
    r"Folio\s+no\.:\s*[^,]+,\s*"
    r"NAV:\s*(?:₹|Rs\.?|INR)?\s*(?P<nav>[0-9,]+(?:\.[0-9]+)?)\s+"
    r"Stamp\s+Duty:\s*(?:₹|Rs\.?|INR)?\s*(?P<stamp>[0-9,]+(?:\.[0-9]+)?)\s+"
    r"(?:₹|Rs\.?|INR)?\s*(?P<amount>[0-9,]+(?:\.[0-9]+)?)\s+"
    r"(?P<units>[0-9,]+(?:\.[0-9]+)?)\s+units",
    re.IGNORECASE,
)


def parse_coin_allotment_email(
    subject: str, body_text: str, fallback_date: Optional[datetime] = None
) -> List[ParsedTransaction]:
    """Extract mutual fund allotment transactions from a Zerodha Coin allotment email."""
    if not body_text or "folio no" not in body_text.lower():
        return []

    dt = fallback_date
    if dt is None and subject:
        m_dt = re.search(r"(\d{2}-\d{2}-\d{4})", subject)
        if m_dt:
            try:
                dt = datetime.strptime(m_dt.group(1), "%d-%m-%Y")
            except ValueError:
                dt = None
    txn_dt = dt or datetime.utcnow()

    results: List[ParsedTransaction] = []
    # Strip header prefix if it got captured on the first match
    cleaned_body = re.sub(
        r"Here are your latest mutual fund updates\.\s*Allotment success\s*(?:Fund\s*Amount\s*)?",
        "",
        body_text,
        flags=re.IGNORECASE,
    )
    for m in _COIN_ALLOTMENT_RE.finditer(cleaned_body):
        fund = re.sub(r"\s+", " ", m.group("fund")).strip()
        # Trim leading 'units ' if previous match boundary left anything
        fund = re.sub(r"^units\s+", "", fund, flags=re.IGNORECASE).strip()
        nav = float(m.group("nav").replace(",", ""))
        stamp = float(m.group("stamp").replace(",", ""))
        units = float(m.group("units").replace(",", ""))
        if fund and units > 0 and nav > 0:
            results.append(
                ParsedTransaction(
                    transaction_date=txn_dt,
                    ticker_symbol=fund,
                    name=fund,
                    transaction_type="BUY",
                    quantity=units,
                    price_per_unit=nav,
                    fees=stamp,
                )
            )
    return results


def parse_bank_or_cc_statement_summary(
    category: str, text: str, filename: str = "", sender: str = ""
) -> Dict[str, Any]:
    """Extract key summary metrics (balance, total due, due date, card/acct) from Bank/CC PDFs."""
    summary: Dict[str, Any] = {
        "filename": filename,
        "bank_name": _detect_bank(f"{sender} {filename} {text[:1500]}") or "Unknown Bank",
    }
    if not text:
        return summary

    # Statement date
    m_stmt_dt = re.search(
        r"(?:Statement\s+(?:Date|as\s+on)|STATEMENT\s+DATE|As\s+on)\s*[:\-]?\s*"
        r"([0-9]{1,2}[-/\s][A-Za-z0-9]{2,9}[-/,\s]{1,2}[0-9]{2,4}|[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4})",
        text[:2000],
        re.IGNORECASE,
    )
    if m_stmt_dt:
        summary["statement_date"] = m_stmt_dt.group(1).strip()

    if category == "CC_STATEMENT":
        m_card = re.search(r"xxxxxx(\d{4})\b", text[:1500], re.IGNORECASE)
        if m_card:
            summary["card_last4"] = m_card.group(1)

        m_due_dt = re.search(
            r"(?:PAYMENT\s+DUE\s+DATE|DUE\s+DATE)\s*[:\-]?\s*\n?\s*(?:[₹`C]?\s*[0-9,]+\.\d{2}\s+)?"
            r"(\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4})",
            text[:2500],
            re.IGNORECASE,
        )
        if m_due_dt:
            summary["due_date"] = m_due_dt.group(1).strip()

        m_total_due = re.search(
            r"Total\s+Amount\s+[dD]ue[\s\S]{0,120}?[₹`C]\s*([0-9,]+\.\d{2})",
            text[:2500],
        )
        if not m_total_due:
            m_total_due = re.search(
                r"TOTAL\s+AMOUNT\s+DUE[\s\S]{0,120}?[₹`C]\s*([0-9,]+\.\d{2})",
                text[:2500],
            )
        if m_total_due:
            summary["total_amount_due"] = float(m_total_due.group(1).replace(",", ""))

    elif category == "BANK_STATEMENT":
        m_sav = re.search(
            r"(?:SAVINGS\s+ACCOUNTS?|Savings\s+Account\s+Balance)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+\.\d{2})",
            text[:2500],
            re.IGNORECASE,
        )
        if m_sav:
            summary["savings_balance"] = float(m_sav.group(1).replace(",", ""))

        m_fd = re.search(
            r"(?:TERM\s+DEPOSITS|Linked\s+Fixed\s+Deposits\*?)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+\.\d{2})",
            text[:2500],
            re.IGNORECASE,
        )
        if m_fd:
            summary["fd_balance"] = float(m_fd.group(1).replace(",", ""))

    return summary


def parse_transaction_alert(
    subject: str, body_text: str, sender: str = ""
) -> Optional[Dict[str, Any]]:
    """
    Extract structured fields from Indian bank / credit card transaction alert emails.
    Returns None if the email does not look like a transaction alert.
    """
    combined = f"{subject or ''}\n{body_text or ''}"
    lower = combined.lower()

    # Broker trade / MF SIP / Coin Allotment alerts (without PDF attachment)
    if "trades executed at nse" in lower or (
        "coin by zerodha" in lower
        and any(k in lower for k in ("sip", "order", "updates", "allotment"))
    ):
        amt_match = _AMOUNT_RE.search(combined)
        date_match = _DATE_RE.search(combined)
        units_match = re.search(
            r"units?\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)", combined, re.IGNORECASE
        )
        nav_match = re.search(
            r"\bnav\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+(?:\.[0-9]+)?)",
            combined,
            re.IGNORECASE,
        )
        is_coin = "coin by zerodha" in lower
        txn_type = "MF_ALLOTMENT" if (is_coin and "allotment" in lower) else ("SIP" if is_coin else "TRADE")
        return {
            "bank_name": "Zerodha Coin" if is_coin else "NSE / Broker",
            "instrument": "MF_SIP" if is_coin else "BROKER_TRADE",
            "txn_type": txn_type,
            "amount": float(amt_match.group(1).replace(",", "")) if amt_match else None,
            "units": float(units_match.group(1)) if units_match else None,
            "nav": float(nav_match.group(1).replace(",", "")) if nav_match else None,
            "currency": "INR",
            "account_last4": None,
            "merchant": subject.strip()[:80] if subject else None,
            "txn_date": date_match.group(1) if date_match else None,
            "available_balance": None,
        }

    is_debit = any(
        kw in lower
        for kw in (
            "debited",
            "spent",
            "charged",
            "withdrawn",
            "purchase",
            "paid",
            "txn of",
        )
    )
    is_credit = any(
        kw in lower
        for kw in ("credited", "received", "refund", "reversed", "deposited")
    )
    if not (is_debit or is_credit):
        return None

    amt_match = _AMOUNT_RE.search(combined)
    if not amt_match:
        return None

    amount_val = float(amt_match.group(1).replace(",", ""))
    acct_match = _ACCT_LAST4_RE.search(combined)
    bal_match = _BALANCE_RE.search(combined)
    merch_match = _MERCHANT_RE.search(combined)
    date_match = _DATE_RE.search(combined)

    is_credit_card = any(
        kw in lower for kw in ("credit card", "card ending", "cc txn", "amex")
    )

    txn_type = "CREDIT" if (is_credit and not is_debit) else "DEBIT"
    return {
        "bank_name": _detect_bank(f"{sender} {combined}") or "Unknown Bank",
        "instrument": "CREDIT_CARD" if is_credit_card else "BANK_ACCOUNT",
        "txn_type": txn_type,
        "amount": amount_val,
        "currency": "INR",
        "account_last4": acct_match.group(1) if acct_match else None,
        "merchant": merch_match.group(1).strip() if merch_match else None,
        "txn_date": date_match.group(1) if date_match else None,
        "available_balance": (
            float(bal_match.group(1).replace(",", "")) if bal_match else None
        ),
    }
