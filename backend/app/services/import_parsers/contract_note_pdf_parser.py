import logging
import re
from datetime import datetime
from typing import List, Optional

import pdfplumber

from app.schemas.import_session import ParsedTransaction

from .base_parser import BaseParser

logger = logging.getLogger(__name__)

_ISIN_RE = re.compile(r"\b(IN[EF][A-Z0-9]{9})\b")


def _to_float(val: Optional[str]) -> float:
    if not val:
        return 0.0
    cleaned = str(val).replace(",", "").replace("−", "-").strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


class ZerodhaContractNoteParser(BaseParser):
    """Parser for Zerodha Combined Equity Contract Note PDFs."""

    def parse(
        self, file_path: str, password: Optional[str] = None
    ) -> List[ParsedTransaction]:
        transactions: List[ParsedTransaction] = []
        trade_date: Optional[datetime] = None

        with pdfplumber.open(file_path, password=password) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if trade_date is None:
                    m = re.search(r"Trade Date:\s*(\d{2}/\d{2}/\d{4})", text)
                    if m:
                        trade_date = datetime.strptime(m.group(1), "%d/%m/%Y")

                for table in page.extract_tables() or []:
                    for row in table:
                        if not row or len(row) < 11:
                            continue
                        isin = (row[0] or "").strip()
                        if not _ISIN_RE.match(isin):
                            continue
                        symbol = (row[1] or "").strip() or isin
                        buy_qty = _to_float(row[2])
                        buy_wap = _to_float(row[5]) or _to_float(row[3])
                        buy_brok = _to_float(row[4]) * buy_qty
                        sell_qty = _to_float(row[7])
                        sell_wap = _to_float(row[10]) or _to_float(row[8])
                        sell_brok = _to_float(row[9]) * sell_qty

                        dt = trade_date or datetime.utcnow()
                        if buy_qty > 0 and buy_wap > 0:
                            transactions.append(
                                ParsedTransaction(
                                    transaction_date=dt,
                                    ticker_symbol=symbol,
                                    isin=isin,
                                    transaction_type="BUY",
                                    quantity=buy_qty,
                                    price_per_unit=buy_wap,
                                    fees=round(buy_brok, 4),
                                )
                            )
                        if sell_qty > 0 and sell_wap > 0:
                            transactions.append(
                                ParsedTransaction(
                                    transaction_date=dt,
                                    ticker_symbol=symbol,
                                    isin=isin,
                                    transaction_type="SELL",
                                    quantity=sell_qty,
                                    price_per_unit=sell_wap,
                                    fees=round(sell_brok, 4),
                                )
                            )

        return transactions


class IciciContractNoteParser(BaseParser):
    """Parser for ICICI Securities (ISEC) Equity Contract Note PDFs."""

    _TRADE_LINE_RE = re.compile(
        r"(IN[EF][A-Z0-9]{9})(?:\s+(.*?))?\s+(Buy|Sell)\s+(\d+(?:\.\d+)?)\s+"
        r"(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )

    def parse(
        self, file_path: str, password: Optional[str] = None
    ) -> List[ParsedTransaction]:
        transactions: List[ParsedTransaction] = []
        trade_date: Optional[datetime] = None

        with pdfplumber.open(file_path, password=password) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if trade_date is None:
                    m = re.search(
                        r"TRADE DATE\s*:\s*(\d{2}-\d{2}-\d{4})", text, re.IGNORECASE
                    )
                    if m:
                        trade_date = datetime.strptime(m.group(1), "%d-%m-%Y")

                lines = text.splitlines()
                for idx, line in enumerate(lines):
                    m = self._TRADE_LINE_RE.search(line)
                    if not m:
                        continue
                    isin = m.group(1).strip()
                    sec_name = (m.group(2) or "").strip()
                    if not sec_name and idx > 0:
                        sec_name = lines[idx - 1].strip()
                    side = m.group(3).upper()
                    qty = _to_float(m.group(4))
                    gross_rate = _to_float(m.group(5))
                    brok_per_unit = _to_float(m.group(6))
                    net_rate = _to_float(m.group(7))

                    if qty > 0 and (net_rate > 0 or gross_rate > 0):
                        transactions.append(
                            ParsedTransaction(
                                transaction_date=trade_date or datetime.utcnow(),
                                ticker_symbol=isin,
                                isin=isin,
                                name=sec_name[:120] if sec_name else None,
                                transaction_type="BUY" if side == "BUY" else "SELL",
                                quantity=qty,
                                price_per_unit=net_rate or gross_rate,
                                fees=round(brok_per_unit * qty, 4),
                            )
                        )

        return transactions


class NseTradeDetailsParser(BaseParser):
    """Parser for NSE Alerts Trade Details PDFs (trade_details_*.pdf)."""

    def parse(
        self, file_path: str, password: Optional[str] = None
    ) -> List[ParsedTransaction]:
        transactions: List[ParsedTransaction] = []

        with pdfplumber.open(file_path, password=password) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    if not table or len(table) < 2:
                        continue
                    header = [(c or "").lower().replace("\n", " ") for c in table[0]]
                    if "symbol" not in " ".join(header):
                        continue
                    for row in table[1:]:
                        if not row or len(row) < 11:
                            continue
                        side_raw = (row[3] or "").strip().upper()
                        sec_name = (row[4] or "").strip()
                        symbol = (row[5] or "").strip()
                        trade_no = (row[7] or "").strip()
                        qty = _to_float(row[9])
                        price = _to_float(row[10])

                        dt = datetime.utcnow()
                        if len(trade_no) >= 8 and trade_no[:8].isdigit():
                            try:
                                dt = datetime.strptime(trade_no[:8], "%Y%m%d")
                            except ValueError:
                                pass

                        if symbol and qty > 0 and price > 0:
                            transactions.append(
                                ParsedTransaction(
                                    transaction_date=dt,
                                    ticker_symbol=symbol,
                                    name=sec_name or None,
                                    transaction_type=(
                                        "BUY" if side_raw.startswith("B") else "SELL"
                                    ),
                                    quantity=qty,
                                    price_per_unit=price,
                                    fees=0.0,
                                )
                            )

        return transactions


class NseIpoAllotmentParser(BaseParser):
    """Parser for NSE Public Issue IPO Allotment PDFs (*_IPO_ALLOTMENT_*.pdf)."""

    def parse(
        self, file_path: str, password: Optional[str] = None
    ) -> List[ParsedTransaction]:
        transactions: List[ParsedTransaction] = []

        with pdfplumber.open(file_path, password=password) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    if not table or len(table) < 2:
                        continue
                    header = " ".join((c or "").lower() for c in table[0])
                    if "name of security" not in header or "quantity" not in header:
                        continue
                    for row in table[1:]:
                        if not row or len(row) < 5:
                            continue
                        sec_name = (row[0] or "").strip()
                        qty = _to_float(row[3])
                        price = _to_float(row[4])
                        if sec_name and qty > 0 and price > 0:
                            transactions.append(
                                ParsedTransaction(
                                    transaction_date=datetime.utcnow(),
                                    ticker_symbol=sec_name,
                                    name=sec_name,
                                    transaction_type="BUY",
                                    quantity=qty,
                                    price_per_unit=price,
                                    fees=0.0,
                                )
                            )

        return transactions
