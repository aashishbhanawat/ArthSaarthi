"""Provider for fetching data from AMFI (Association of Mutual Funds in India)."""

import asyncio
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

import httpx

from app.cache.base import CacheClient
from app.cache.factory import get_cache_client

from .base import FinancialDataProvider

CACHE_TTL_AMFI_DATA = 86400  # 24 hours
CACHE_TTL_HISTORICAL_PRICE = 86400  # 24 hours

logger = logging.getLogger(__name__)


class AmfiIndiaProvider(FinancialDataProvider):
    """
    Provider for fetching and parsing Indian Mutual Fund NAV data from AMFI.
    """

    AMFI_URL = "https://www.amfiindia.com/spages/NAVAll.txt"

    def __init__(self, cache_client: Optional[CacheClient]):
        self.cache_client = cache_client
        self._nav_data_cache: Dict[str, Dict[str, Any]] = {}
        self._isin_map: Dict[str, str] = {}

    def _parse_category_header(self, line: str) -> tuple[str | None, str | None]:
        """
        Parses category headers from NAVALL.txt.
        Example: "Open Ended Schemes(Equity Scheme - Large Cap Fund)"
        Returns: ("Equity Scheme", "Large Cap Fund")
        """
        import re

        # Match pattern: "Open Ended Schemes(Category - Sub Category)"
        # or "Close Ended Schemes(Category - Sub Category)"
        match = re.match(r"(?:Open|Close) Ended Schemes\s*\(([^)]+)\)", line.strip())
        if match:
            inner = match.group(1).strip()
            if " - " in inner:
                parts = inner.split(" - ", 1)
                return parts[0].strip(), parts[1].strip()
            return inner, None
        return None, None

    def _fetch_and_parse_amfi_data(self) -> Dict[str, Dict[str, Any]]:
        """
        Fetches the raw NAV data from AMFI and parses it into a structured dict
        keyed by scheme code. Also extracts MF category from header lines.
        """
        data: Dict[str, Dict[str, Any]] = {}
        current_category: str | None = None
        current_sub_category: str | None = None

        try:
            if self.cache_client:
                try:
                    from app.services.rate_limiter import ProviderRateLimiter

                    ProviderRateLimiter(self.cache_client).check_and_increment("amfi")
                except Exception as rle:
                    logger.debug(f"AMFI rate limit tracking note: {rle}")
            with httpx.Client(follow_redirects=True) as client:
                response = client.get(self.AMFI_URL, timeout=15.0)
                response.raise_for_status()

            content = response.text
            lines = content.strip().split("\n")

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # Check if this is a category header line
                cat, sub_cat = self._parse_category_header(line)
                if cat:
                    current_category = cat
                    current_sub_category = sub_cat
                    continue

                # Parse data rows (scheme code;ISIN;ISIN2;name[;plan;option];NAV;date)
                if ";" in line:
                    parts = [p.strip() for p in line.rstrip(";").split(";")]
                    if len(parts) >= 5 and parts[0].isdigit():
                        try:
                            scheme_code = parts[0]
                            if len(parts) >= 6:
                                scheme_name = " - ".join(p for p in parts[3:-2] if p)
                                raw_nav = parts[-2]
                                raw_date = parts[-1]
                            else:
                                scheme_name = parts[3]
                                raw_nav = parts[4]
                                raw_date = ""
                            nav_value = (
                                str(Decimal(raw_nav))
                                if raw_nav and raw_nav not in ("N.A.", "NA", "N/A", "-")
                                else "0.0"
                            )
                            data[scheme_code] = {
                                "scheme_code": scheme_code,
                                "isin": parts[1] if parts[1] not in ("N.A.", "-", "") else None,
                                "isin2": (
                                    parts[2]
                                    if len(parts) > 2 and parts[2] not in ("N.A.", "-", "")
                                    else None
                                ),
                                "scheme_name": scheme_name,
                                "nav": nav_value,
                                "date": (
                                    datetime.strptime(raw_date, "%d-%b-%Y")
                                    .date()
                                    .isoformat()
                                    if raw_date and raw_date not in ("N.A.", "NA", "N/A", "-")
                                    else None
                                ),
                                "mf_category": current_category,
                                "mf_sub_category": current_sub_category,
                            }
                        except (ValueError, IndexError, InvalidOperation):
                            continue
        except (httpx.RequestError, httpx.HTTPStatusError) as e:
            print(f"ERROR: Could not fetch AMFI data: {e}")

        return data

    def get_all_nav_data(self) -> Dict[str, Dict[str, Any]]:
        """Retrieves all NAV data, using an in-memory and external cache."""
        if self._nav_data_cache:
            return self._nav_data_cache

        if not self.cache_client:
            self._nav_data_cache = self._fetch_and_parse_amfi_data()
            return self._nav_data_cache

        cache_key = "amfi_nav_data"
        cached_data = self.cache_client.get_json(cache_key)
        if cached_data:
            self._nav_data_cache = cached_data
            return self._nav_data_cache

        fresh_data = self._fetch_and_parse_amfi_data()
        if fresh_data:
            self.cache_client.set_json(
                cache_key, fresh_data, expire=CACHE_TTL_AMFI_DATA
            )
            self._nav_data_cache = fresh_data
        return self._nav_data_cache

    def _get_isin_map(self) -> Dict[str, str]:
        """Builds a mapping from ISIN/ISIN2 to scheme code."""
        if self._isin_map:
            return self._isin_map

        all_data = self.get_all_nav_data()
        for scheme_code, details in all_data.items():
            if details.get("isin"):
                self._isin_map[details["isin"]] = scheme_code
            if details.get("isin2"):
                self._isin_map[details["isin2"]] = scheme_code
        return self._isin_map

    def get_asset_details(self, ticker_symbol: str) -> Optional[Dict[str, Any]]:
        """Gets the details for a given MF scheme code."""
        all_data = self.get_all_nav_data()
        fund_data = all_data.get(ticker_symbol)
        if not fund_data:
            return None

        return {
            "name": fund_data.get("scheme_name"),
            "asset_type": "Mutual Fund",
            "exchange": "AMFI",
            "currency": "INR",
            "isin": fund_data.get("isin"),
        }

    def get_scheme_by_isin(self, isin_code: str) -> Optional[Dict[str, Any]]:
        """Finds a fund's details by looking up its ISIN or ISIN2."""
        isin_map = self._get_isin_map()
        scheme_code = isin_map.get(isin_code)
        if not scheme_code:
            return None

        all_data = self.get_all_nav_data()
        details = all_data.get(scheme_code)
        if not details:
            return None

        return {
            "ticker_symbol": scheme_code,
            "name": details.get("scheme_name"),
            "asset_type": "Mutual Fund",
            "exchange": "AMFI",
            "currency": "INR",
            "isin": details.get("isin"),
        }

    def search(self, query: str) -> List[Dict[str, Any]]:
        """Searches for funds by name (order-independent tokens) or scheme code."""
        import re

        q_lower = query.strip().lower()
        tokens = [t for t in re.split(r"[^a-z0-9]+", q_lower) if t]
        all_data = self.get_all_nav_data()

        results = []
        for scheme_code, details in all_data.items():
            name_lower = details["scheme_name"].lower()
            if q_lower in scheme_code or q_lower in name_lower:
                results.append(
                    {
                        "ticker_symbol": scheme_code,
                        "name": details["scheme_name"],
                        "asset_type": "Mutual Fund",
                    }
                )
            elif tokens and all(t in name_lower for t in tokens):
                results.append(
                    {
                        "ticker_symbol": scheme_code,
                        "name": details["scheme_name"],
                        "asset_type": "Mutual Fund",
                    }
                )
        return results[:50]  # Limit results

    async def _fetch_single_asset_history(
        self,
        client: httpx.AsyncClient,
        scheme_code: str,
        start_date: date,
        end_date: date,
        historical_data: Dict[str, Dict[date, Decimal]],
    ) -> None:
        """Helper to fetch history for a single asset asynchronously."""
        try:
            response = await client.get(
                f"https://api.mfapi.in/mf/{scheme_code}", timeout=10.0
            )
            response.raise_for_status()
            mf_data = response.json()

            if mf_data.get("status", "").lower() == "fail":
                return

            full_history: Dict[str, str] = {}
            for nav_point in mf_data.get("data", []):
                try:
                    nav_date = datetime.strptime(nav_point["date"], "%d-%m-%Y").date()
                    nav_val = Decimal(nav_point["nav"])
                    full_history[nav_date.isoformat()] = str(nav_val)
                    if start_date <= nav_date <= end_date:
                        historical_data[scheme_code][nav_date] = nav_val
                except (ValueError, KeyError, InvalidOperation):
                    continue

            if full_history and self.cache_client:
                self.cache_client.set_json(
                    f"mf_history:scheme:{scheme_code}",
                    full_history,
                    expire=CACHE_TTL_HISTORICAL_PRICE,
                )
        except (httpx.RequestError, httpx.HTTPStatusError, KeyError, ValueError):
            return

    async def _fetch_historical_prices_async(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        """Asynchronously fetches historical NAV for a list of assets."""
        historical_data: Dict[str, Dict[date, Decimal]] = defaultdict(dict)

        async with httpx.AsyncClient() as client:
            tasks = []
            for asset in assets:
                scheme_code = asset["ticker_symbol"]
                tasks.append(
                    self._fetch_single_asset_history(
                        client, scheme_code, start_date, end_date, historical_data
                    )
                )
            await asyncio.gather(*tasks)

        return historical_data

    def _fetch_single_scheme_sync(
        self, scheme_code: str
    ) -> Dict[str, str]:
        """Synchronously fetch full NAV history for a single scheme."""
        scheme_history: Dict[str, str] = {}
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(f"https://api.mfapi.in/mf/{scheme_code}")
                response.raise_for_status()
                mf_data = response.json()
            if mf_data.get("status", "").lower() == "fail":
                return scheme_history
            for nav_point in mf_data.get("data", []):
                try:
                    nav_date = datetime.strptime(
                        nav_point["date"], "%d-%m-%Y"
                    ).date()
                    scheme_history[nav_date.isoformat()] = str(
                        Decimal(nav_point["nav"])
                    )
                except (ValueError, KeyError, InvalidOperation):
                    continue
        except (httpx.RequestError, httpx.HTTPStatusError, KeyError, ValueError):
            pass
        return scheme_history

    def _fetch_historical_prices_sync(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        """Concurrently fetch historical NAV for schemes using a thread pool."""
        historical_data: Dict[str, Dict[date, Decimal]] = defaultdict(dict)
        codes = list(dict.fromkeys(a["ticker_symbol"] for a in assets))
        if not codes:
            return historical_data

        with ThreadPoolExecutor(max_workers=min(8, len(codes))) as pool:
            results = pool.map(self._fetch_single_scheme_sync, codes)
            for scheme_code, scheme_history in zip(codes, results):
                if scheme_history and self.cache_client:
                    self.cache_client.set_json(
                        f"mf_history:scheme:{scheme_code}",
                        scheme_history,
                        expire=CACHE_TTL_HISTORICAL_PRICE,
                    )
                for dt_str, price_str in scheme_history.items():
                    nav_date = date.fromisoformat(dt_str)
                    if start_date <= nav_date <= end_date:
                        historical_data[scheme_code][nav_date] = Decimal(price_str)
        return historical_data

    def get_historical_prices(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        """Fetches historical NAV for a list of mutual fund assets from mfapi.in."""
        historical_data: Dict[str, Dict[date, Decimal]] = defaultdict(dict)
        uncached_assets: List[Dict[str, Any]] = []

        # 1. Check per-scheme cache first so range switches (7d/30d/1y/all)
        # reuse the same cached NAV history without re-fetching mfapi.in.
        if self.cache_client:
            for asset in assets:
                scheme_code = asset["ticker_symbol"]
                cached_scheme = self.cache_client.get_json(
                    f"mf_history:scheme:{scheme_code}"
                )
                if cached_scheme:
                    for dt_str, price_str in cached_scheme.items():
                        nav_date = date.fromisoformat(dt_str)
                        if start_date <= nav_date <= end_date:
                            historical_data[scheme_code][nav_date] = Decimal(price_str)
                else:
                    uncached_assets.append(asset)
        else:
            uncached_assets = assets

        if not uncached_assets:
            return historical_data

        try:
            # Check if an event loop is already running
            asyncio.get_running_loop()
            # If so, fallback to concurrent thread-pool execution
            fetched = self._fetch_historical_prices_sync(
                uncached_assets, start_date, end_date
            )
        except RuntimeError:
            # No event loop is running, so we can safely use asyncio.run
            fetched = asyncio.run(
                self._fetch_historical_prices_async(
                    uncached_assets, start_date, end_date
                )
            )

        for scheme_code, dp in fetched.items():
            historical_data[scheme_code].update(dp)

        return historical_data

    def get_current_prices(
        self, assets: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Decimal]]:
        """Gets current prices for mutual funds from the main AMFI data dump."""
        prices: Dict[str, Dict[str, Decimal]] = {}
        all_data = self.get_all_nav_data()
        for asset in assets:
            ticker = asset["ticker_symbol"]
            fund_data = all_data.get(ticker)
            if fund_data and fund_data.get("nav"):
                nav = Decimal(str(fund_data["nav"]))
                prices[ticker] = {"current_price": nav, "previous_close": nav}
        return prices


amfi_provider = AmfiIndiaProvider(cache_client=get_cache_client())
