"""Provider for fetching shareholding pattern & promoter pledge data (NSE -> BSE -> yfinance)."""

import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx
import yfinance as yf

from app.cache.base import CacheClient
from app.schemas.asset_detail import (
    InsiderTradeItem,
    InsiderTradingSummary,
    ShareholdingPatternResponse,
    ShareholdingQuarter,
)

logger = logging.getLogger(__name__)

NSE_HOME_URL = "https://www.nseindia.in"
NSE_SHP_URL = "https://www.nseindia.in/api/corporate-share-holdings-master"
NSE_PLEDGE_URL = "https://www.nseindia.in/api/corporate-pledgedata"
NSE_PIT_URL = "https://www.nseindia.in/api/corporates-pit"

BSE_SUGGEST_URL = "https://api.bseindia.com/BseIndiaAPI/api/Suggest/w"
BSE_SHP_URL = "https://api.bseindia.com/BseIndiaAPI/api/ShareholdingPattern/w"
BSE_PLEDGE_URL = "https://api.bseindia.com/BseIndiaAPI/api/SastPledge/w"

CACHE_TTL_SECONDS = 86400  # 24 hours

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.in/companies-listing/corporate-filings-shareholding-pattern",
}

BSE_HEADERS = {
    "User-Agent": NSE_HEADERS["User-Agent"],
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").rstrip("%")
    if not s or s in ("-", "--", "N/A", "NA"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _compute_pledge_status(pledged_pct: Optional[float]) -> str:
    if pledged_pct is None:
        return "N/A"
    if pledged_pct <= 5.0:
        return "SAFE"
    if pledged_pct <= 20.0:
        return "WATCH"
    return "HIGH_RISK"


class ShareholdingProvider:
    """Fetches quarterly shareholding & promoter pledge data with NSE -> BSE -> yfinance fallback."""

    def __init__(self, cache_client: Optional[CacheClient] = None):
        self.cache_client = cache_client

    def get_shareholding_pattern(
        self, asset_dict: Dict[str, Any]
    ) -> ShareholdingPatternResponse:
        ticker = str(asset_dict.get("ticker_symbol") or "").strip().upper()
        currency = str(asset_dict.get("currency") or "INR").strip().upper()
        exchange = str(asset_dict.get("exchange") or "").strip().upper()
        isin = str(asset_dict.get("isin") or "").strip().upper()

        cache_key = f"shareholding:{ticker}:{currency}:{exchange}"
        if self.cache_client:
            try:
                cached = self.cache_client.get(cache_key)
                if isinstance(cached, (str, bytes)):
                    cached = json.loads(cached)
                if isinstance(cached, dict):
                    return ShareholdingPatternResponse(**cached)
            except Exception as exc:
                logger.debug("Shareholding cache read failed for %s: %s", ticker, exc)

        result: Optional[ShareholdingPatternResponse] = None

        if currency == "INR":
            nse_symbol = ticker.replace(".NS", "").replace(".BO", "")
            if nse_symbol and not nse_symbol.isdigit():
                result = self._fetch_from_nse(nse_symbol)
            if result is None:
                result = self._fetch_from_bse(ticker=nse_symbol, isin=isin)

        if result is None:
            yf_ticker = ticker
            if currency == "INR" and "." not in yf_ticker and not yf_ticker.isdigit():
                yf_ticker = f"{yf_ticker}.NS"
            result = self._fetch_from_yfinance(yf_ticker, display_symbol=ticker)

        if result is None:
            result = ShareholdingPatternResponse(
                source="UNAVAILABLE",
                symbol=ticker,
                pledge_status="N/A",
            )

        if self.cache_client and result.source != "UNAVAILABLE":
            try:
                self.cache_client.set(
                    cache_key, json.dumps(result.model_dump()), expire=CACHE_TTL_SECONDS
                )
            except Exception as exc:
                logger.debug("Shareholding cache write failed for %s: %s", ticker, exc)

        return result

    def _fetch_from_nse(
        self, symbol: str, timeout: float = 10.0
    ) -> Optional[ShareholdingPatternResponse]:
        try:
            with httpx.Client(
                headers=NSE_HEADERS, timeout=timeout, follow_redirects=True
            ) as client:
                client.get(NSE_HOME_URL)
                shp_resp = client.get(
                    NSE_SHP_URL, params={"index": "equities", "symbol": symbol}
                )
                if shp_resp.status_code != 200:
                    return None
                shp_data = shp_resp.json()
                if not isinstance(shp_data, list) or not shp_data:
                    return None

                quarters: List[ShareholdingQuarter] = []
                for row in shp_data[:6]:
                    if not isinstance(row, dict):
                        continue
                    period = str(row.get("date") or row.get("ndate") or "").strip()
                    prom = _to_float(row.get("pr_and_prgrp"))
                    pub = _to_float(row.get("public_val")) or _to_float(
                        row.get("publicVal")
                    )
                    if not period or (prom is None and pub is None):
                        continue
                    fii_pct: Optional[float] = None
                    dii_pct: Optional[float] = None
                    xbrl_url = str(row.get("xbrl") or "").strip()
                    if xbrl_url:
                        xbrl_parsed = self._fetch_nse_xbrl_split(client, xbrl_url)
                        if xbrl_parsed:
                            fii_pct = xbrl_parsed.get("fii_pct")
                            dii_pct = xbrl_parsed.get("dii_pct")
                            if xbrl_parsed.get("public_pct") is not None:
                                pub = xbrl_parsed["public_pct"]
                    quarters.append(
                        ShareholdingQuarter(
                            period=period,
                            promoter_pct=round(prom, 2) if prom is not None else None,
                            public_pct=round(pub, 2) if pub is not None else None,
                            fii_pct=fii_pct,
                            dii_pct=dii_pct,
                        )
                    )

                if not quarters:
                    return None

                pledged_pct: Optional[float] = None
                pledge_resp = client.get(
                    NSE_PLEDGE_URL, params={"index": "equities", "symbol": symbol}
                )
                if pledge_resp.status_code == 200:
                    p_json = pledge_resp.json()
                    p_rows = (
                        p_json.get("data", [])
                        if isinstance(p_json, dict)
                        else (p_json if isinstance(p_json, list) else [])
                    )
                    if p_rows and isinstance(p_rows[0], dict):
                        first = p_rows[0]
                        pledged_pct = (
                            _to_float(first.get("perOfSharesEncumbered"))
                            or _to_float(first.get("percPromoterShares"))
                            or _to_float(first.get("pledgePercentage"))
                        )
                        if pledged_pct is not None:
                            pledged_pct = round(pledged_pct, 2)
                            quarters[0].pledged_pct = pledged_pct
                    elif isinstance(p_json, dict) and "data" in p_json and not p_rows:
                        # NSE returns {"data": []} when zero promoter pledges exist
                        pledged_pct = 0.0
                        quarters[0].pledged_pct = 0.0

                latest = quarters[0]
                return ShareholdingPatternResponse(
                    source="NSE",
                    symbol=symbol,
                    latest_period=latest.period,
                    promoter_pct=latest.promoter_pct,
                    public_pct=latest.public_pct,
                    fii_pct=latest.fii_pct,
                    dii_pct=latest.dii_pct,
                    pledged_pct=pledged_pct,
                    pledge_status=_compute_pledge_status(pledged_pct),
                    quarters=quarters,
                )
        except Exception as exc:
            logger.debug("NSE shareholding lookup failed for %s: %s", symbol, exc)
            return None

    def _fetch_nse_xbrl_split(
        self, client: httpx.Client, xbrl_url: str
    ) -> Optional[Dict[str, float]]:
        """Parse FII, DII, and Non-Institutional Public % from an NSE XBRL filing."""
        try:
            resp = client.get(xbrl_url, timeout=8.0)
            if resp.status_code != 200 or not resp.text:
                return None
            root = ET.fromstring(resp.text)
            ctx_map = {
                "InstitutionsForeign_ContextI": "fii_pct",
                "InstitutionsDomestic_ContextI": "dii_pct",
                "NonInstitutions_ContextI": "public_pct",
            }
            out: Dict[str, float] = {}
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                if tag != "ShareholdingAsAPercentageOfTotalNumberOfShares":
                    continue
                ctx = elem.attrib.get("contextRef", "")
                field = ctx_map.get(ctx)
                if field and elem.text:
                    val = _to_float(elem.text)
                    if val is not None:
                        out[field] = round(val * 100.0 if val <= 1.0 else val, 2)
            return out or None
        except Exception as exc:
            logger.debug("Failed to parse NSE XBRL %s: %s", xbrl_url, exc)
            return None

    def get_insider_trades(
        self, asset_dict: Dict[str, Any], lookback_days: int = 365
    ) -> InsiderTradingSummary:
        """Fetch recent SEBI PIT insider trades on-demand from NSE within lookback_days."""
        ticker = str(asset_dict.get("ticker_symbol") or "").strip().upper()
        currency = str(asset_dict.get("currency") or "INR").strip().upper()
        nse_symbol = ticker.replace(".NS", "").replace(".BO", "")
        if currency != "INR" or not nse_symbol or nse_symbol.isdigit():
            return InsiderTradingSummary(source="UNAVAILABLE", lookback_days=lookback_days)

        cache_key = f"insider_trades:{nse_symbol}:{lookback_days}"
        if self.cache_client:
            try:
                cached = self.cache_client.get(cache_key)
                if isinstance(cached, (str, bytes)):
                    cached = json.loads(cached)
                if isinstance(cached, dict):
                    return InsiderTradingSummary(**cached)
            except Exception as exc:
                logger.debug("Insider cache read failed for %s: %s", nse_symbol, exc)

        summary = self._fetch_nse_pit(nse_symbol, lookback_days=lookback_days)
        if summary is None:
            summary = InsiderTradingSummary(source="UNAVAILABLE", lookback_days=lookback_days)
        elif self.cache_client:
            try:
                self.cache_client.set(
                    cache_key, json.dumps(summary.model_dump()), expire=CACHE_TTL_SECONDS
                )
            except Exception as exc:
                logger.debug("Insider cache write failed for %s: %s", nse_symbol, exc)
        return summary

    @staticmethod
    def _parse_pit_date(raw_date: Any) -> Optional[date]:
        s = str(raw_date or "").strip()
        if not s or s == "-":
            return None
        s_head = s.split()[0]
        for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(s_head, fmt).date()
            except ValueError:
                continue
        return None

    def _summarize_pit_rows(
        self, rows: List[Dict[str, Any]], lookback_days: int = 365
    ) -> InsiderTradingSummary:
        cutoff = date.today() - timedelta(days=lookback_days)
        buy_count = 0
        sell_count = 0
        net_val = 0.0
        recent: List[InsiderTradeItem] = []

        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_dt = row.get("acqtoDt") or row.get("intimDt") or row.get("date")
            parsed_dt = self._parse_pit_date(raw_dt)
            if parsed_dt is not None and parsed_dt < cutoff:
                continue
            tx_type = str(row.get("tdpTransactionType") or "").strip()
            tx_norm = tx_type.lower()
            val = _to_float(row.get("secVal")) or 0.0
            shares = _to_float(row.get("secAcq"))
            if "buy" in tx_norm:
                buy_count += 1
                net_val += val
            elif "sell" in tx_norm:
                sell_count += 1
                net_val -= val
            if len(recent) < 8:
                recent.append(
                    InsiderTradeItem(
                        date=str(raw_dt or "").strip(),
                        person=str(row.get("acqName") or "").strip(),
                        category=str(row.get("personCategory") or "Other").strip(),
                        transaction_type=tx_type or "Other",
                        shares=shares,
                        value=val if val > 0 else None,
                        mode=str(row.get("acqMode") or "").strip() or None,
                    )
                )

        sentiment = "NEUTRAL"
        if net_val > 0 and buy_count > 0:
            sentiment = "NET_BUYING"
        elif net_val < 0 and sell_count > 0:
            sentiment = "NET_SELLING"

        return InsiderTradingSummary(
            source="NSE",
            lookback_days=lookback_days,
            net_sentiment=sentiment,
            buy_count=buy_count,
            sell_count=sell_count,
            net_value=round(net_val, 2),
            recent_trades=recent,
        )

    def _fetch_nse_pit(
        self, symbol: str, lookback_days: int = 365, timeout: float = 10.0
    ) -> Optional[InsiderTradingSummary]:
        try:
            to_dt = date.today()
            from_dt = to_dt - timedelta(days=lookback_days)
            with httpx.Client(
                headers=NSE_HEADERS, timeout=timeout, follow_redirects=True
            ) as client:
                client.get(NSE_HOME_URL)
                resp = client.get(
                    NSE_PIT_URL,
                    params={
                        "index": "equities",
                        "symbol": symbol,
                        "from_date": from_dt.strftime("%d-%m-%Y"),
                        "to_date": to_dt.strftime("%d-%m-%Y"),
                    },
                )
                if resp.status_code != 200:
                    return None
                payload = resp.json()
                rows = payload.get("data", []) if isinstance(payload, dict) else []
                return self._summarize_pit_rows(rows, lookback_days=lookback_days)
        except Exception as exc:
            logger.debug("NSE PIT lookup failed for %s: %s", symbol, exc)
            return None

    def _resolve_bse_scrip_code(
        self, client: httpx.Client, ticker: str, isin: str
    ) -> Optional[str]:
        if ticker.isdigit():
            return ticker
        query = isin or ticker
        if not query:
            return None
        try:
            resp = client.get(
                BSE_SUGGEST_URL,
                params={"flag": "scrip", "ddlVal": "All", "txtVal": query},
            )
            if resp.status_code != 200:
                return None
            # BSE Suggest often returns HTML/text containing 6-digit scrip code
            match = re.search(r"\b(\d{6})\b", resp.text)
            return match.group(1) if match else None
        except Exception:
            return None

    def _fetch_from_bse(
        self, ticker: str, isin: str, timeout: float = 10.0
    ) -> Optional[ShareholdingPatternResponse]:
        try:
            with httpx.Client(
                headers=BSE_HEADERS, timeout=timeout, follow_redirects=True
            ) as client:
                scrip_code = self._resolve_bse_scrip_code(client, ticker, isin)
                if not scrip_code:
                    return None

                shp_resp = client.get(BSE_SHP_URL, params={"scripcode": scrip_code})
                if shp_resp.status_code != 200:
                    return None
                data = shp_resp.json()
                rows = data.get("Table", []) if isinstance(data, dict) else (
                    data if isinstance(data, list) else []
                )
                if not rows:
                    return None

                quarters: List[ShareholdingQuarter] = []
                for row in rows[:6]:
                    if not isinstance(row, dict):
                        continue
                    period = str(
                        row.get("Quarter") or row.get("Qtr") or row.get("Date") or ""
                    ).strip()
                    prom = (
                        _to_float(row.get("Promoter"))
                        or _to_float(row.get("PromoterPer"))
                    )
                    pub = (
                        _to_float(row.get("Public"))
                        or _to_float(row.get("PublicPer"))
                    )
                    fii = _to_float(row.get("FII")) or _to_float(row.get("FPI"))
                    dii = _to_float(row.get("DII"))
                    if not period or (prom is None and pub is None):
                        continue
                    quarters.append(
                        ShareholdingQuarter(
                            period=period,
                            promoter_pct=round(prom, 2) if prom is not None else None,
                            public_pct=round(pub, 2) if pub is not None else None,
                            fii_pct=round(fii, 2) if fii is not None else None,
                            dii_pct=round(dii, 2) if dii is not None else None,
                        )
                    )

                if not quarters:
                    return None

                pledged_pct: Optional[float] = None
                pledge_resp = client.get(
                    BSE_PLEDGE_URL, params={"scripcode": scrip_code}
                )
                if pledge_resp.status_code == 200:
                    p_json = pledge_resp.json()
                    p_rows = p_json.get("Table", []) if isinstance(p_json, dict) else (
                        p_json if isinstance(p_json, list) else []
                    )
                    if p_rows and isinstance(p_rows[0], dict):
                        pledged_pct = (
                            _to_float(p_rows[0].get("PledgePer"))
                            or _to_float(p_rows[0].get("EncumberedPer"))
                        )
                        if pledged_pct is not None:
                            pledged_pct = round(pledged_pct, 2)
                            quarters[0].pledged_pct = pledged_pct

                latest = quarters[0]
                return ShareholdingPatternResponse(
                    source="BSE",
                    symbol=ticker or scrip_code,
                    latest_period=latest.period,
                    promoter_pct=latest.promoter_pct,
                    public_pct=latest.public_pct,
                    fii_pct=latest.fii_pct,
                    dii_pct=latest.dii_pct,
                    pledged_pct=pledged_pct,
                    pledge_status=_compute_pledge_status(pledged_pct),
                    quarters=quarters,
                )
        except Exception as exc:
            logger.debug("BSE shareholding lookup failed for %s: %s", ticker, exc)
            return None

    def _fetch_from_yfinance(
        self, yf_ticker: str, display_symbol: str
    ) -> Optional[ShareholdingPatternResponse]:
        if not yf_ticker:
            return None
        try:
            t = yf.Ticker(yf_ticker)
            mh = t.major_holders
            if mh is None or getattr(mh, "empty", True):
                return None

            insiders_pct: Optional[float] = None
            inst_pct: Optional[float] = None

            # Newer yfinance returns a DataFrame with 'Value' column and keys like 'insidersPercentHeld'
            if "Value" in getattr(mh, "columns", []):
                if "insidersPercentHeld" in mh.index:
                    v = _to_float(mh.loc["insidersPercentHeld", "Value"])
                    if v is not None:
                        insiders_pct = round(v * 100.0 if v <= 1.0 else v, 2)
                if "institutionsPercentHeld" in mh.index:
                    v = _to_float(mh.loc["institutionsPercentHeld", "Value"])
                    if v is not None:
                        inst_pct = round(v * 100.0 if v <= 1.0 else v, 2)
            else:
                for _, row in mh.iterrows():
                    label = str(row.iloc[-1]).lower() if len(row) >= 2 else ""
                    val = _to_float(row.iloc[0])
                    if val is None:
                        continue
                    if "insider" in label:
                        insiders_pct = round(val * 100.0 if val <= 1.0 else val, 2)
                    elif "institution" in label and "float" not in label:
                        inst_pct = round(val * 100.0 if val <= 1.0 else val, 2)

            if insiders_pct is None and inst_pct is None:
                return None

            pub_pct: Optional[float] = None
            if insiders_pct is not None and inst_pct is not None:
                pub_pct = round(max(0.0, 100.0 - insiders_pct - inst_pct), 2)

            return ShareholdingPatternResponse(
                source="YFINANCE",
                symbol=display_symbol or yf_ticker,
                latest_period="Latest",
                promoter_pct=insiders_pct,
                fii_pct=inst_pct,
                public_pct=pub_pct,
                pledged_pct=None,
                pledge_status="N/A",
                quarters=[
                    ShareholdingQuarter(
                        period="Latest",
                        promoter_pct=insiders_pct,
                        fii_pct=inst_pct,
                        public_pct=pub_pct,
                    )
                ],
            )
        except Exception as exc:
            logger.debug("yfinance shareholding lookup failed for %s: %s", yf_ticker, exc)
            return None
