"""Provider for fetching data from Yahoo Finance."""

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

import pandas as pd
import yfinance as yf
from pydantic import ValidationError

from app.cache.base import CacheClient

from .base import FinancialDataProvider

CACHE_TTL_CURRENT_PRICE = 900  # 15 minutes
CACHE_TTL_HISTORICAL_PRICE = 86400  # 24 hours

logger = logging.getLogger(__name__)


class YFinanceProvider(FinancialDataProvider):
    def __init__(self, cache_client: Optional[CacheClient]):
        self.cache_client = cache_client

    def _get_yfinance_ticker(self, ticker_symbol: str, exchange: Optional[str]) -> str:
        """Constructs the correct ticker for yfinance."""
        # Don't add suffix if already present
        upper_ticker = ticker_symbol.upper()
        if upper_ticker.endswith(".NS") or upper_ticker.endswith(".BO"):
            return ticker_symbol

        if str(exchange).upper() in ("NSE", "NSI"):
            return f"{ticker_symbol}.NS"
        if exchange == "BSE":
            return f"{ticker_symbol}.BO"
        return ticker_symbol

    def get_current_prices(
        self, assets: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Decimal]]:
        logger.debug(
            f"get_current_prices: {len(assets)} assets - "
            f"{[(a.get('ticker_symbol'), a.get('exchange')) for a in assets]}"
        )
        prices_data: Dict[str, Dict[str, Decimal]] = {}
        tickers_to_fetch: List[Dict[str, Any]] = []

        if self.cache_client:
            for asset in assets:
                original_ticker = asset["ticker_symbol"]
                ticker = self._get_yfinance_ticker(
                    original_ticker, asset.get("exchange")
                )
                logger.debug(
                    f"Ticker transform: {original_ticker} "
                    f"(exchange={asset.get('exchange')}) -> {ticker}"
                )
                cache_key = f"price_details:{ticker}"  # Use the yfinance-specific ticker for cache key
                not_found_cache_key = f"asset_details_not_found:{ticker.upper()}"

                cached_data = self.cache_client.get_json(cache_key)
                if cached_data:
                    logger.debug(f"Cache HIT for {ticker}. Data: {cached_data}")
                    prices_data[original_ticker] = {
                        "current_price": Decimal(cached_data["current_price"]),
                        "previous_close": Decimal(cached_data["previous_close"]),
                    }
                    continue

                if self.cache_client.get_json(not_found_cache_key):
                    # Re-implement negative caching, but only to prevent spamming the
                    # API during a short user session. If an asset was not found, we
                    # try again after 15 minutes, not block it for 24 hours.
                    logger.debug(
                        f"Negative cache HIT for {ticker}. Skipping network fetch for"
                        " now."
                    )
                    # Do not add to tickers_to_fetch, but don't add to
                    # prices_data yet either.
                    pass
                else:
                    tickers_to_fetch.append(asset)
                    logger.debug(f"Cache MISS for {ticker}. Will fetch from network.")

        else:
            tickers_to_fetch = assets

        if not tickers_to_fetch:
            return prices_data

        yfinance_tickers_str = " ".join(
            [
                self._get_yfinance_ticker(a["ticker_symbol"], a["exchange"])
                for a in tickers_to_fetch
            ]
        )
        logger.debug(f"yfinance batch request: '{yfinance_tickers_str}'")

        try:
            if self.cache_client:
                try:
                    from app.services.rate_limiter import ProviderRateLimiter

                    ProviderRateLimiter(self.cache_client).check_and_increment(
                        "yfinance"
                    )
                except Exception as rle:
                    logger.debug(f"yfinance rate limit tracking note: {rle}")
            yf_data = yf.Tickers(yfinance_tickers_str)
            logger.debug(f"yfinance response tickers: {list(yf_data.tickers.keys())}")
            for ticker_obj in yf_data.tickers.values():
                hist = ticker_obj.history(period="2d", auto_adjust=True)
                yf_symbol = ticker_obj.ticker
                original_ticker = yf_symbol.split(".")[0]
                logger.debug(
                    f"Processing ticker: request={yf_symbol}, "
                    f"mapped_to={original_ticker}, has_data={not hist.empty}"
                )

                if not hist.empty and len(hist) >= 2:
                    current_price = Decimal(str(hist["Close"].iloc[-1]))
                    logger.debug(f"Price fetched: {original_ticker}={current_price}")
                    previous_close = Decimal(str(hist["Close"].iloc[-2]))
                    prices_data[original_ticker] = {
                        "current_price": current_price,
                        "previous_close": previous_close,
                    }
                elif not hist.empty and len(hist) == 1:
                    current_price = Decimal(str(hist["Close"].iloc[-1]))
                    logger.debug(
                        f"yfinance API SUCCESS for {yf_symbol} (1 day data). Price: "
                        f"{current_price}"
                    )
                    prices_data[original_ticker] = {
                        "current_price": current_price,
                        "previous_close": current_price,
                    }
                else:
                    logger.warning(
                        f"yfinance API returned empty history for {yf_symbol}"
                    )
        except (Exception, ValidationError) as e:
            logger.error(f"WARNING: Error fetching batch data from yfinance: {e}")

        if self.cache_client:
            fetched_tickers = set(prices_data.keys())
            for asset_to_check in tickers_to_fetch:
                original_ticker = asset_to_check["ticker_symbol"]
                if original_ticker not in fetched_tickers:
                    yf_ticker_for_cache = self._get_yfinance_ticker(
                        original_ticker, asset_to_check.get("exchange")
                    )
                    not_found_cache_key = (
                        f"asset_details_not_found:{yf_ticker_for_cache.upper()}"
                    )
                    logger.debug(f"Setting 'not_found' cache for {yf_ticker_for_cache}")
                    self.cache_client.set_json(
                        not_found_cache_key,
                        {"not_found": True},
                        expire=CACHE_TTL_CURRENT_PRICE,  # Use a short TTL (15 mins)
                    )
            for ticker, data in prices_data.items():
                if any(t["ticker_symbol"] == ticker for t in tickers_to_fetch):
                    serializable_data = {
                        "current_price": str(data["current_price"]),
                        "previous_close": str(data["previous_close"]),
                    }
                    yf_ticker_for_cache = self._get_yfinance_ticker(
                        ticker,
                        any(
                            t["exchange"]
                            for t in tickers_to_fetch
                            if t["ticker_symbol"] == ticker
                        ),
                    )
                    self.cache_client.set_json(
                        f"price_details:{yf_ticker_for_cache}",
                        serializable_data,
                        expire=CACHE_TTL_CURRENT_PRICE,
                    )

        logger.debug(f"YFinanceProvider: returning prices for: {prices_data.keys()}")
        return prices_data

    def get_enrichment_data(
        self, ticker_symbol: str, exchange: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Fetches sector, industry, country, marketCap, P/E, P/B for a single ticker.
        Called on-demand when an asset's sector is NULL.
        Returns dict with keys: sector, industry, country, market_cap,
                                trailing_pe, price_to_book, investment_style
        """
        yf_ticker = self._get_yfinance_ticker(ticker_symbol, exchange)
        cache_key = f"enrichment:{yf_ticker}"
        failed_cache_key = f"enrichment_failed:{yf_ticker}"

        # Check cache first
        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached:
                logger.debug(f"Enrichment cache HIT for {yf_ticker}")
                return cached
            if self.cache_client.get_json(failed_cache_key):
                logger.debug(
                    f"Enrichment failure cache HIT for {yf_ticker}. "
                    "Skipping network fetch."
                )
                return None

        try:
            ticker_obj = yf.Ticker(yf_ticker)
            info = ticker_obj.info
            if info:
                trailing_pe = info.get("trailingPE")
                price_to_book = info.get("priceToBook")

                # Classify investment style based on P/E and P/B
                investment_style = self._classify_investment_style(
                    trailing_pe, price_to_book
                )

                enrichment_data = {
                    "sector": info.get("sector"),
                    "industry": info.get("industry"),
                    "country": info.get("country"),
                    "market_cap": info.get("marketCap"),
                    "trailing_pe": trailing_pe,
                    "price_to_book": price_to_book,
                    "investment_style": investment_style,
                }
                # Cache for 24 hours
                if self.cache_client:
                    self.cache_client.set_json(
                        cache_key, enrichment_data, expire=CACHE_TTL_HISTORICAL_PRICE
                    )
                logger.debug(
                    f"Enrichment fetched for {ticker_symbol}: "
                    f"sector={info.get('sector')}, style={investment_style}"
                )
                return enrichment_data
        except Exception as e:
            err_msg = str(e).lower()
            logger.warning(f"Error fetching enrichment for {ticker_symbol}: {e}")
            if self.cache_client:
                # Negative cache for 15 mins to avoid spamming rate-limited endpoints
                self.cache_client.set_json(
                    failed_cache_key,
                    {"failed": True},
                    expire=CACHE_TTL_CURRENT_PRICE,
                )
            if "too many requests" in err_msg or "429" in err_msg:
                raise RuntimeError(f"YFinance Rate Limited: {e}") from e

        return None

    def _classify_investment_style(
        self, trailing_pe: Optional[float], price_to_book: Optional[float]
    ) -> str:
        """
        Classifies investment style based on P/E and P/B ratios.

        Classification thresholds (based on typical market benchmarks):
        - Value: P/E < 15 AND P/B < 1.5
        - Growth: P/E > 25 OR P/B > 3.0
        - Blend: Everything else (moderate ratios)

        Returns: 'Value', 'Growth', or 'Blend'
        """
        if trailing_pe is None and price_to_book is None:
            return "Unknown"

        # Use available metrics
        pe = trailing_pe if trailing_pe and trailing_pe > 0 else None
        pb = price_to_book if price_to_book and price_to_book > 0 else None

        # Value criteria: Low P/E AND Low P/B
        is_value_pe = pe is not None and pe < 15
        is_value_pb = pb is not None and pb < 1.5

        # Growth criteria: High P/E OR High P/B
        is_growth_pe = pe is not None and pe > 25
        is_growth_pb = pb is not None and pb > 3.0

        # Classification logic
        if is_value_pe and is_value_pb:
            return "Value"
        elif is_growth_pe or is_growth_pb:
            return "Growth"
        elif pe is not None or pb is not None:
            return "Blend"
        else:
            return "Unknown"

    def get_historical_prices(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        historical_data: Dict[str, Dict[date, Decimal]] = defaultdict(dict)
        assets_to_fetch = []
        if self.cache_client:
            for asset in assets:
                not_found_cache_key = (
                    f"asset_details_not_found:{asset['ticker_symbol'].upper()}"
                )
                if not self.cache_client.get_json(not_found_cache_key):
                    assets_to_fetch.append(asset)
        else:
            assets_to_fetch = assets

        yfinance_tickers_map = {
            self._get_yfinance_ticker(a["ticker_symbol"], a["exchange"]): a[
                "ticker_symbol"
            ]
            for a in assets_to_fetch
        }
        if not yfinance_tickers_map:
            return historical_data

        yfinance_tickers_str = " ".join(sorted(yfinance_tickers_map.keys()))
        cache_key = f"history:{yfinance_tickers_str}:{start_date.isoformat()}:{end_date.isoformat()}"

        if self.cache_client:
            cached_data = self.cache_client.get_json(cache_key)
            if cached_data:
                for ticker, date_prices in cached_data.items():
                    for date_str, price_str in date_prices.items():
                        historical_data[ticker][
                            datetime.fromisoformat(date_str).date()
                        ] = Decimal(price_str)
                return historical_data

        try:
            yf_data = yf.download(
                yfinance_tickers_str,
                start=start_date,
                end=end_date + timedelta(days=1),  # end date is exclusive
                progress=False,
            )
            if not yf_data.empty:
                close_prices = yf_data.get("Close")
                if close_prices is not None:
                    # yf.download with a single ticker returns a Series for 'Close'.
                    # With multiple tickers, it returns a DataFrame.
                    if isinstance(close_prices, pd.Series):
                        original_ticker = list(yfinance_tickers_map.values())[0]
                        for a_date, price in close_prices.dropna().items():
                            try:
                                historical_data[original_ticker][a_date.date()] = (
                                    Decimal(str(price))
                                )
                            except Exception:
                                logger.error(
                                    "Failed to convert price for %s on %s. "
                                    "Price: '%s', Type: %s",
                                    original_ticker,
                                    a_date.date(),
                                    price,
                                    type(price),
                                )
                    # Handle DataFrame for multiple tickers
                    else:
                        for yf_ticker, original_ticker in yfinance_tickers_map.items():
                            if yf_ticker in close_prices:
                                for a_date, price in (
                                    close_prices[yf_ticker].dropna().items()
                                ):
                                    try:
                                        historical_data[original_ticker][
                                            a_date.date()
                                        ] = Decimal(str(price))
                                    except Exception:
                                        logger.error(
                                            "Failed to convert price for %s on %s. "
                                            "Price: '%s', Type: %s",
                                            original_ticker,
                                            a_date.date(),
                                            price,
                                            type(price),
                                        )

        except (Exception, ValidationError) as e:
            print(f"WARNING: Error fetching historical data from yfinance: {e}")
            return {}

        if self.cache_client:
            fetched_tickers = set(historical_data.keys())
            for asset in assets_to_fetch:
                if asset["ticker_symbol"] not in fetched_tickers:
                    cache_key = (
                        f"asset_details_not_found:{asset['ticker_symbol'].upper()}"
                    )
                    self.cache_client.set_json(
                        cache_key,
                        {"not_found": True},
                        expire=CACHE_TTL_HISTORICAL_PRICE,
                    )
            serializable_data = {
                t: {dt.isoformat(): str(price) for dt, price in dp.items()}
                for t, dp in historical_data.items()
            }
            self.cache_client.set_json(
                cache_key, serializable_data, expire=CACHE_TTL_HISTORICAL_PRICE
            )

        return historical_data

    def get_index_history(
        self, ticker_symbol: str, start_date: date, end_date: date
    ) -> Dict[str, float]:
        """
        Fetches historical closing prices for an index (e.g., ^NSEI, ^BSESN).
        Returns a dict of {date_str: close_price}.
        """
        yf_ticker = ticker_symbol  # Index tickers are already in yfinance format
        cache_key = (
            f"index_history:{yf_ticker}:{start_date.isoformat()}:{end_date.isoformat()}"
        )

        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached:
                logger.debug(f"Index history cache HIT for {yf_ticker}")
                return cached

        try:
            logger.info(
                f"Fetching index history for {yf_ticker} "
                f"from {start_date} to {end_date}"
            )
            ticker_obj = yf.Ticker(yf_ticker)
            # Fetch data with slight buffer
            hist = ticker_obj.history(
                start=start_date, end=end_date + timedelta(days=1)
            )

            if hist.empty:
                logger.warning(f"No history found for index {yf_ticker}")
                return {}

            # Convert to dict {YYYY-MM-DD: price}
            history_dict = {}
            for index, row in hist.iterrows():
                date_str = index.date().isoformat()
                history_dict[date_str] = float(row["Close"])

            if self.cache_client:
                # Cache for 24 hours
                self.cache_client.set_json(
                    cache_key, history_dict, expire=CACHE_TTL_HISTORICAL_PRICE
                )

            return history_dict

        except Exception as e:
            logger.error(f"Error fetching index history for {yf_ticker}: {e}")
            return {}

    def get_asset_details(self, ticker_symbol: str) -> Optional[Dict[str, Any]]:
        if self.cache_client:
            cache_key = f"asset_details_not_found:{ticker_symbol.upper()}"
            if self.cache_client.get_json(cache_key):
                return None

        logger.debug(f"get_asset_details: Looking up {ticker_symbol}")
        ticker_obj = None
        if ticker_symbol.upper().endswith((".NS", ".BO")):
            variants = [ticker_symbol]
        else:
            variants = [
                f"{ticker_symbol}.NS",
                f"{ticker_symbol}.BO",
                ticker_symbol,
            ]
        for yf_ticker_str in variants:
            try:
                logger.debug(f"Trying ticker variant: {yf_ticker_str}")
                temp_ticker = yf.Ticker(yf_ticker_str)
                if not temp_ticker.history(period="1d").empty:
                    logger.debug(f"Found data with variant: {yf_ticker_str}")
                    ticker_obj = temp_ticker
                    break
            except Exception as e:
                logger.debug(f"Ticker variant {yf_ticker_str} failed: {e}")
                continue

        if ticker_obj:
            try:
                info = ticker_obj.info
                if info and info.get("shortName"):
                    asset_type_map = {
                        "EQUITY": "Stock",
                        "MUTUALFUND": "Mutual Fund",
                        "ETF": "ETF",
                        "CRYPTOCURRENCY": "Crypto",
                    }
                    result = {
                        "name": info.get("shortName") or info.get("longName"),
                        "asset_type": asset_type_map.get(
                            info.get("quoteType"), "Stock"
                        ),
                        "exchange": info.get("exchange"),
                        "currency": info.get("currency", "INR"),
                    }
                    logger.debug(f"Asset details for {ticker_symbol}: {result}")
                    return result
            except (IndexError, KeyError):
                pass

        if self.cache_client:
            cache_key = f"asset_details_not_found:{ticker_symbol.upper()}"
            self.cache_client.set_json(
                cache_key, {"not_found": True}, expire=CACHE_TTL_HISTORICAL_PRICE
            )
        return None

    def get_price(self, ticker_symbol: str) -> Optional[Decimal]:
        ticker_obj = None
        for yf_ticker_str in [
            f"{ticker_symbol}.NS",
            f"{ticker_symbol}.BO",
            ticker_symbol,
        ]:
            try:
                temp_ticker = yf.Ticker(yf_ticker_str)
                if not temp_ticker.history(period="1d").empty:
                    ticker_obj = temp_ticker
                    break
            except (ValueError, Exception) as e:
                # yfinance raises ValueError for invalid ISIN-formatted symbols
                # (e.g., bond ISINs like "IN0020210129" that start with country codes)
                logger.debug(f"yfinance rejected ticker {yf_ticker_str}: {e}")
                continue
        if ticker_obj:
            hist = ticker_obj.history(period="2d")
            if not hist.empty:
                return Decimal(str(hist["Close"].iloc[-1]))
        return None

    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        Search Yahoo Finance for matching tickers by name, ticker, or ISIN.
        Returns a list of matching assets with their details.
        """
        try:
            # yfinance provides a Search class for querying Yahoo Finance
            search_obj = yf.Search(query)
            quotes = getattr(search_obj, "quotes", [])

            results = []
            for quote in quotes[:10]:  # Limit to top 10 results
                # Map Yahoo's quoteType to our asset types
                quote_type = quote.get("quoteType", "").upper()
                asset_type = "STOCK"  # Default
                if quote_type == "ETF":
                    asset_type = "ETF"
                elif quote_type == "MUTUALFUND":
                    asset_type = "Mutual Fund"
                elif quote_type in ("EQUITY", "STOCK"):
                    asset_type = "STOCK"

                results.append(
                    {
                        "ticker_symbol": quote.get("symbol"),
                        "name": quote.get("shortname") or quote.get("longname"),
                        "exchange": quote.get("exchange"),
                        "asset_type": asset_type,
                        "currency": quote.get("currency"),
                    }
                )

            logger.debug(
                f"Yahoo search for '{query}': "
                f"{[(r['ticker_symbol'], r['name']) for r in results]}"
            )
            return results
        except Exception as e:
            logger.warning(f"Yahoo search failed for '{query}': {e}")
            return []

    def get_exchange_rate(
        self, from_currency: str, to_currency: str, date_obj: date
    ) -> Optional[Decimal]:
        """
        Fetches the exchange rate for a given date. If the rate for the exact
        date is not available (e.g., holiday/weekend), it finds the most
        recent previous day's rate within a 7-day window.
        """
        # 1. Input validation: Prevent invalid dates from reaching yfinance
        if date_obj.year < 1900:
            logger.error(
                "Received invalid year in date for FX rate lookup: %s", date_obj
            )
            return None

        ticker = f"{from_currency}{to_currency}=X"
        # Fetch a 7-day window to robustly handle weekends and holidays.
        # yfinance `end` is exclusive, so we add one day.
        start_date = date_obj - timedelta(days=7)
        end_date = date_obj + timedelta(days=1)

        result = self.get_historical_prices(
            [{"ticker_symbol": ticker, "exchange": None}],  # type: ignore
            start_date,
            end_date,
        )
        if result and ticker in result and result[ticker]:
            # Find the most recent available date up to and including the
            # requested date
            available_dates = sorted(
                [d for d in result[ticker].keys() if d <= date_obj], reverse=True
            )
            if available_dates:
                latest_available_date = available_dates[0]
                logger.info(
                    "Using FX rate from %s for requested date %s",
                    latest_available_date,
                    date_obj,
                )
                return result[ticker][latest_available_date]
        return None

    def get_enrichment_data_batch(
        self, assets: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Fetches enrichment data for multiple tickers.
        Uses cache to avoid redundant network calls. Aborts batch early if rate limited.
        """
        results = {}
        for asset in assets:
            ticker = asset.get("ticker_symbol")
            if not ticker:
                continue

            try:
                enrichment = self.get_enrichment_data(ticker, asset.get("exchange"))
                if enrichment:
                    results[ticker] = enrichment
            except Exception as e:
                err_msg = str(e).lower()
                is_rate_limit = (
                    "rate limit" in err_msg
                    or "429" in err_msg
                    or "too many requests" in err_msg
                )
                if is_rate_limit:
                    logger.warning(
                        f"Aborting batch enrichment early due to Yahoo rate limit: {e}"
                    )
                    break

        return results

    @staticmethod
    def _safe_float(val: Any) -> Optional[float]:
        """Convert numeric value to finite float or None."""
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        try:
            f_val = float(val)
            return None if pd.isna(f_val) else f_val
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_int(val: Any) -> Optional[int]:
        """Convert numeric value to int or None."""
        f_val = YFinanceProvider._safe_float(val)
        return int(f_val) if f_val is not None else None

    def get_historical_ohlcv(
        self,
        ticker_symbol: str,
        exchange: Optional[str],
        start_date: date,
        end_date: date,
    ) -> List[Dict[str, Any]]:
        """Fetch daily OHLCV bars for a single ticker from Yahoo Finance."""
        yf_ticker = self._get_yfinance_ticker(ticker_symbol, exchange)
        cache_key = f"ohlcv:yf:{yf_ticker}:{start_date.isoformat()}:{end_date.isoformat()}"
        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached is not None:
                return cached

        try:
            df = yf.Ticker(yf_ticker).history(
                start=start_date,
                end=end_date + timedelta(days=1),
                auto_adjust=True,
            )
            if df is None or df.empty:
                return []

            points: List[Dict[str, Any]] = []
            for idx, row in df.iterrows():
                close_val = self._safe_float(row.get("Close"))
                if close_val is None:
                    continue
                dt_str = (
                    idx.date().isoformat()
                    if hasattr(idx, "date")
                    else str(idx)[:10]
                )
                points.append(
                    {
                        "date": dt_str,
                        "open": self._safe_float(row.get("Open")),
                        "high": self._safe_float(row.get("High")),
                        "low": self._safe_float(row.get("Low")),
                        "close": close_val,
                        "volume": self._safe_int(row.get("Volume")),
                    }
                )
            points.sort(key=lambda p: p["date"])
            if self.cache_client and points:
                self.cache_client.set_json(
                    cache_key, points, expire=CACHE_TTL_HISTORICAL_PRICE
                )
            return points
        except Exception as e:
            logger.warning(f"Error fetching OHLCV from yfinance for {yf_ticker}: {e}")
            return []

    def get_asset_fundamentals(
        self, ticker_symbol: str, exchange: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Fetch key valuation metrics, 52W range, and company profile."""
        yf_ticker = self._get_yfinance_ticker(ticker_symbol, exchange)
        cache_key = f"asset_fundamentals:{yf_ticker}"
        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached is not None:
                return cached

        try:
            info = yf.Ticker(yf_ticker).info or {}
            if not info:
                return None

            result = {
                "pe_ratio": self._safe_float(info.get("trailingPE")),
                "forward_pe": self._safe_float(info.get("forwardPE")),
                "price_to_book": self._safe_float(info.get("priceToBook")),
                "book_value": self._safe_float(info.get("bookValue")),
                "enterprise_value": self._safe_float(info.get("enterpriseValue")),
                "ev_to_ebitda": self._safe_float(info.get("enterpriseToEbitda")),
                "dividend_yield": self._safe_float(info.get("dividendYield")),
                "week_52_high": self._safe_float(info.get("fiftyTwoWeekHigh")),
                "week_52_low": self._safe_float(info.get("fiftyTwoWeekLow")),
                "beta": self._safe_float(info.get("beta")),
                "roe": self._safe_float(info.get("returnOnEquity")),
                "debt_to_equity": self._safe_float(info.get("debtToEquity")),
                "free_cash_flow": self._safe_float(info.get("freeCashflow")),
                "shares_outstanding": self._safe_float(info.get("sharesOutstanding")),
                "total_debt": self._safe_float(info.get("totalDebt")),
                "total_cash": self._safe_float(info.get("totalCash")),
                "ebitda": self._safe_float(info.get("ebitda")),
                "market_cap": self._safe_int(info.get("marketCap")),
                "volume": self._safe_int(info.get("volume")),
                "avg_volume": self._safe_int(info.get("averageVolume")),
                "description": info.get("longBusinessSummary"),
                "website": info.get("website"),
                "analyst_target_mean": self._safe_float(info.get("targetMeanPrice")),
                "analyst_target_high": self._safe_float(info.get("targetHighPrice")),
                "analyst_target_low": self._safe_float(info.get("targetLowPrice")),
            }
            if self.cache_client:
                self.cache_client.set_json(cache_key, result, expire=21600)
            return result
        except Exception as e:
            logger.warning(f"Error fetching fundamentals for {yf_ticker}: {e}")
            return None

    def get_corporate_events(
        self, ticker_symbol: str, exchange: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch historical dividends and splits from Yahoo Finance."""
        yf_ticker = self._get_yfinance_ticker(ticker_symbol, exchange)
        cache_key = f"asset_corp_events:{yf_ticker}"
        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached is not None:
                return cached

        events: List[Dict[str, Any]] = []
        cutoff = date.today() - timedelta(days=365 * 5)
        try:
            ticker_obj = yf.Ticker(yf_ticker)
            for series, ev_type in (
                (getattr(ticker_obj, "dividends", None), "DIVIDEND"),
                (getattr(ticker_obj, "splits", None), "SPLIT"),
            ):
                if series is None or series.empty:
                    continue
                for idx, val in series.items():
                    dt = idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10])
                    f_val = self._safe_float(val)
                    if dt >= cutoff and f_val is not None and f_val > 0:
                        events.append(
                            {
                                "date": dt.isoformat(),
                                "event_type": ev_type,
                                "value": round(f_val, 4),
                            }
                        )
            events.sort(key=lambda e: e["date"], reverse=True)
            if self.cache_client:
                self.cache_client.set_json(cache_key, events, expire=86400)
        except Exception as e:
            logger.warning(f"Error fetching corporate events for {yf_ticker}: {e}")
        return events

    def _extract_statement_periods(
        self, df: Any, field_map: Dict[str, tuple[str, ...]]
    ) -> List[Dict[str, Any]]:
        """Normalize a yfinance DataFrame into canonical FinancialStatementPeriod dicts."""
        if df is None or df.empty:
            return []
        periods: List[Dict[str, Any]] = []
        for col in df.columns:
            dt_str = col.date().isoformat() if hasattr(col, "date") else str(col)[:10]
            metrics: Dict[str, Optional[float]] = {}
            for canon_key, candidates in field_map.items():
                val = None
                for cand in candidates:
                    if cand in df.index:
                        val = self._safe_float(df.loc[cand, col])
                        if val is not None:
                            break
                metrics[canon_key] = val
            if any(v is not None for v in metrics.values()):
                periods.append(
                    {"period_end": dt_str, "label": dt_str[:7], "metrics": metrics}
                )
        periods.sort(key=lambda p: p["period_end"])
        return periods

    def get_financial_statements(
        self, ticker_symbol: str, exchange: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Fetch canonical Annual & Quarterly P&L, Balance Sheet, and Cash Flow."""
        yf_ticker = self._get_yfinance_ticker(ticker_symbol, exchange)
        cache_key = f"asset_financials:v4:{yf_ticker}"
        if self.cache_client:
            cached = self.cache_client.get_json(cache_key)
            if cached is not None:
                return cached

        pnl_map = {
            "revenue": ("Total Revenue", "Operating Revenue"),
            "gross_profit": ("Gross Profit",),
            "expenses": ("Total Expenses", "Operating Expense"),
            "operating_profit": ("Operating Income", "EBIT"),
            "ebitda": ("Normalized EBITDA", "EBITDA"),
            "depreciation": ("Reconciled Depreciation", "Depreciation"),
            "interest": ("Interest Expense", "Interest Expense Non Operating"),
            "pbt": ("Pretax Income",),
            "tax_amount": ("Tax Provision",),
            "minority_interest": ("Minority Interests",),
            "net_profit": ("Net Income", "Net Income Common Stockholders"),
            "eps": ("Diluted EPS", "Basic EPS"),
        }
        bs_map = {
            "equity": ("Stockholders Equity", "Common Stock Equity"),
            "total_debt": ("Total Debt", "Long Term Debt"),
            "net_debt": ("Net Debt",),
            "current_liabilities": ("Current Liabilities",),
            "total_assets": ("Total Assets",),
            "fixed_assets": ("Net PPE",),
            "current_assets": ("Current Assets",),
            "inventory": ("Inventory",),
            "receivables": ("Accounts Receivable",),
            "cash_and_equivalents": (
                "Cash And Cash Equivalents",
                "Cash Cash Equivalents And Short Term Investments",
            ),
        }
        cf_map = {
            "operating_cash_flow": ("Operating Cash Flow",),
            "investing_cash_flow": ("Investing Cash Flow",),
            "financing_cash_flow": ("Financing Cash Flow",),
            "capex": ("Capital Expenditure", "Capital Expenditure Reported"),
            "free_cash_flow": ("Free Cash Flow",),
            "dividends_paid": ("Cash Dividends Paid",),
        }

        try:
            t = yf.Ticker(yf_ticker)
            info = t.info or {}
            trading_currency = info.get("currency") or (
                "INR" if yf_ticker.endswith((".NS", ".BO")) else "USD"
            )
            fin_currency = info.get("financialCurrency") or trading_currency
            fx_mult = 1.0
            if fin_currency != trading_currency:
                fx_ticker = f"{fin_currency}{trading_currency}=X"
                fx_price = self.get_price(fx_ticker)
                if fx_price and float(fx_price) > 0:
                    fx_mult = float(fx_price)
            currency = trading_currency if fx_mult != 1.0 else fin_currency
            bs_df = t.balance_sheet
            annual_pnl = self._extract_statement_periods(t.income_stmt, pnl_map)
            quarterly_pnl = self._extract_statement_periods(
                t.quarterly_income_stmt, pnl_map
            )
            # Fallback EPS = net_profit / shares_outstanding when Yahoo omits EPS rows
            fallback_shares = self._safe_float(info.get("sharesOutstanding"))
            shares_by_year: Dict[str, float] = {}
            if bs_df is not None and not bs_df.empty and "Ordinary Shares Number" in bs_df.index:
                for col in bs_df.columns:
                    dt_str = col.date().isoformat() if hasattr(col, "date") else str(col)[:10]
                    sh = self._safe_float(bs_df.loc["Ordinary Shares Number", col])
                    if sh and sh > 0:
                        shares_by_year[dt_str[:4]] = sh
            for p in annual_pnl:
                if p["metrics"].get("eps") is None and p["metrics"].get("net_profit") is not None:
                    sh = shares_by_year.get(p["period_end"][:4]) or fallback_shares
                    if sh and sh > 0:
                        p["metrics"]["eps"] = round(p["metrics"]["net_profit"] / sh, 2)

            ttm_df = getattr(t, "ttm_income_stmt", None)
            ttm_periods = self._extract_statement_periods(ttm_df, pnl_map)
            if ttm_periods:
                ttm_p = ttm_periods[-1]
                ttm_p["period_end"] = "TTM"
                ttm_p["label"] = "TTM"
                if (
                    ttm_p["metrics"].get("eps") is None
                    and ttm_p["metrics"].get("net_profit") is not None
                    and fallback_shares
                    and fallback_shares > 0
                ):
                    ttm_p["metrics"]["eps"] = round(
                        ttm_p["metrics"]["net_profit"] / fallback_shares, 2
                    )
                annual_pnl.append(ttm_p)

            annual_bs = self._extract_statement_periods(bs_df, bs_map)
            annual_cf = self._extract_statement_periods(t.cashflow, cf_map)

            if fx_mult != 1.0:
                for period_list in (annual_pnl, quarterly_pnl, annual_bs, annual_cf):
                    for p in period_list:
                        for k, v in list(p["metrics"].items()):
                            if v is not None:
                                p["metrics"][k] = round(float(v) * fx_mult, 2)

            result = {
                "source": "yfinance",
                "unit": "RAW",
                "currency": currency,
                "annual_pnl": annual_pnl,
                "quarterly_pnl": quarterly_pnl,
                "annual_balance_sheet": annual_bs,
                "annual_cash_flow": annual_cf,
            }
            if self.cache_client:
                self.cache_client.set_json(cache_key, result, expire=86400)
            return result
        except Exception as e:
            logger.warning(f"Error fetching financial statements for {yf_ticker}: {e}")
            return None
