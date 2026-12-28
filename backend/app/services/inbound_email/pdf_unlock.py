import io
import logging
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


class PdfPasswordRequiredError(Exception):
    """Raised when a PDF is password-protected and no configured password matched."""


def extract_pdf_text_in_memory(
    pdf_bytes: bytes, passwords: Optional[List[str]] = None
) -> Tuple[str, Optional[str]]:
    """
    Attempt to open and extract text from a PDF strictly in memory (io.BytesIO).
    Never writes unencrypted PDFs to disk.

    Returns (extracted_text, matched_password_or_None).
    Raises PdfPasswordRequiredError if encrypted and none of the candidate passwords work.
    """
    import pdfplumber

    candidates: List[Optional[str]] = [None]
    for pwd in passwords or []:
        if pwd and pwd not in candidates:
            candidates.append(pwd)

    last_exc: Optional[Exception] = None
    for candidate in candidates:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes), password=candidate) as pdf:
                pages_text = [page.extract_text() or "" for page in pdf.pages]
                return "\n".join(pages_text), candidate
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            if "password" in msg or "encrypted" in msg or "incorrect" in msg:
                continue
            # Some pdfminer errors wrap PdfPasswordIncorrect cleanly; keep trying candidates
            if type(exc).__name__ in ("PDFPasswordIncorrect", "PdfPasswordIncorrect"):
                continue
            # Non-password parse failure on first try still warrants checking candidates if encrypted
            continue

    err_name = type(last_exc).__name__ if last_exc else ""
    err_msg = str(last_exc).lower() if last_exc else ""
    if (
        "password" in err_msg
        or "encrypted" in err_msg
        or "incorrect" in err_msg
        or "PDFPasswordIncorrect" in err_name
    ):
        raise PdfPasswordRequiredError(
            "PDF is password-protected and none of the configured passwords matched."
        )

    if last_exc:
        raise last_exc
    return "", None


def classify_statement_attachment(
    filename: str, sender: str = "", subject: str = "", text_preview: str = ""
) -> Tuple[str, Optional[str]]:
    """
    Classify an email attachment into (category, import_source_type).
    Returns ('IGNORED', None) if not a recognized financial statement.
    """
    lower_name = (filename or "").lower()
    norm_name = lower_name.replace("_", " ").replace("-", " ")
    haystack = f"{norm_name} {sender.lower()} {subject.lower()} {text_preview[:1500].lower()}"

    if not any(lower_name.endswith(ext) for ext in (".pdf", ".csv", ".xls", ".xlsx")):
        return "IGNORED", None

    # Explicitly ignore broker fund statements
    if "statement of accounts for funds" in haystack:
        return "IGNORED", None

    # Mutual Fund / CAS statements
    if "cams" in haystack and ("cas" in haystack or "statement" in haystack):
        return "CAS_OR_CONTRACT_NOTE", "CAMS Statement"
    if "mfcentral" in haystack or "consolidated account statement" in haystack:
        return "CAS_OR_CONTRACT_NOTE", "MFCentral CAS"
    if "nsdl cas" in haystack or ("nsdl" in haystack and "cas" in haystack):
        return "CAS_OR_CONTRACT_NOTE", None
    if "kfintech" in haystack or "karvy" in haystack:
        if lower_name.endswith((".xls", ".xlsx")):
            return "CAS_OR_CONTRACT_NOTE", "KFintech XLS"
        return "CAS_OR_CONTRACT_NOTE", "KFintech Statement"

    # NSE IPO Allotment & NSE Trade Details PDFs
    if "ipo_allotment" in lower_name or (
        "public issue" in haystack and "allotment" in haystack
    ):
        return "CAS_OR_CONTRACT_NOTE", "NSE IPO Allotment PDF"
    if "trade_details_" in lower_name or "trades executed at nse" in haystack:
        return "CAS_OR_CONTRACT_NOTE", "NSE Trade Details PDF"

    # Zerodha Coin MF CSV/Excel attachments
    if "coin by zerodha" in haystack or ("coin" in haystack and "allotment" in haystack):
        return (
            "CAS_OR_CONTRACT_NOTE",
            None if lower_name.endswith(".pdf") else "Zerodha Coin",
        )

    # Broker tradebooks / contract notes
    if "zerodha" in haystack and (
        "contract note" in haystack
        or "tradebook" in haystack
        or "equity_contract" in lower_name
    ):
        return (
            "CAS_OR_CONTRACT_NOTE",
            "Zerodha Contract Note PDF"
            if lower_name.endswith(".pdf")
            else "Zerodha Tradebook",
        )
    if "icici" in haystack or "isec" in haystack:
        if (
            "contract note" in haystack
            or "icicidirect" in haystack
            or "icicisecurities" in haystack
            or "order and trade confirmations" in haystack
            or "ordertrades" in lower_name
        ):
            return (
                "CAS_OR_CONTRACT_NOTE",
                "ICICI Contract Note PDF"
                if lower_name.endswith(".pdf")
                else "ICICI Direct Tradebook",
            )
    if any(
        k in haystack
        for k in (
            "combined equity contract note",
            "digital contract note",
            "order and trade confirmations",
        )
    ):
        return "CAS_OR_CONTRACT_NOTE", None

    # Credit Card / Bank Statements (checked before FD_STATEMENT since combined bank statements list linked FDs)
    if (
        ("credit card" in norm_name or "credit card" in subject.lower())
        or ("credit card" in haystack and ("statement" in haystack or "bill" in haystack) and "bank statement" not in norm_name)
        or ("total amount due" in haystack and "minimum amount due" in haystack)
        or "pixel card" in haystack
    ):
        return "CC_STATEMENT", None
    if any(
        k in haystack
        for k in (
            "bank statement",
            "account statement",
            "e-account statement",
            "e account statement",
            "e-statement",
            "e statement",
            "combined email statement",
            "account relationship summary",
            "statement summary for customer id",
            "savings account balance",
        )
    ):
        # HDFC, ICICI, and SBI combined bank statements also contain FD tables and
        # are supported by our dedicated FD Statement parsers for ImportSession staging.
        if "hdfc" in haystack:
            return "FD_STATEMENT", "HDFC Bank FD Statement"
        if "icici" in haystack:
            return "FD_STATEMENT", "ICICI Bank FD Statement"
        if "sbi" in haystack or "state bank" in haystack:
            return "FD_STATEMENT", "SBI FD Statement"
        return "BANK_STATEMENT", None

    # Fixed Deposit statements
    if "fixed deposit" in haystack or "fd advice" in haystack or "term deposit" in haystack:
        if "hdfc" in haystack:
            return "FD_STATEMENT", "HDFC Bank FD Statement"
        if "icici" in haystack:
            return "FD_STATEMENT", "ICICI Bank FD Statement"
        if "sbi" in haystack or "state bank" in haystack:
            return "FD_STATEMENT", "SBI FD Statement"

    return "IGNORED", None
