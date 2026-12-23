import html
import re
from typing import Any, Dict, Optional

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


def parse_transaction_alert(
    subject: str, body_text: str, sender: str = ""
) -> Optional[Dict[str, Any]]:
    """
    Extract structured fields from Indian bank / credit card transaction alert emails.
    Returns None if the email does not look like a transaction alert.
    """
    combined = f"{subject or ''}\n{body_text or ''}"
    lower = combined.lower()

    # Broker trade / MF SIP alerts (without PDF attachment)
    if "trades executed at nse" in lower or (
        "coin by zerodha" in lower and ("sip" in lower or "order" in lower or "updates" in lower)
    ):
        amt_match = _AMOUNT_RE.search(combined)
        date_match = _DATE_RE.search(combined)
        is_coin = "coin by zerodha" in lower
        return {
            "bank_name": "Zerodha Coin" if is_coin else "NSE / Broker",
            "instrument": "MF_SIP" if is_coin else "BROKER_TRADE",
            "txn_type": "SIP" if is_coin else "TRADE",
            "amount": float(amt_match.group(1).replace(",", "")) if amt_match else None,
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
