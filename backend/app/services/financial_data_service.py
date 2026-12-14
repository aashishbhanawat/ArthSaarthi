import logging
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.cache.base import CacheClient
from app.core.config import settings

from .providers.amfi_provider import AmfiIndiaProvider  # type: ignore
from .providers.nse_bhavcopy_provider import NseBhavcopyProvider
from .providers.shareholding_provider import ShareholdingProvider
from .providers.upstox_provider import UpstoxProvider
from .providers.yfinance_provider import YFinanceProvider  # type: ignore

CACHE_TTL_CURRENT_PRICE = 900  # 15 minutes
CACHE_TTL_HISTORICAL_PRICE = 86400  # 24 hours

logger = logging.getLogger(__name__)


class FinancialDataService:
    def __init__(self, cache_client: Optional[CacheClient]):
        self.upstox_provider = UpstoxProvider(cache_client)
        self.yfinance_provider = YFinanceProvider(cache_client)
        self.amfi_provider = AmfiIndiaProvider(cache_client)
        self.nse_provider = NseBhavcopyProvider(cache_client)
        self.shareholding_provider = ShareholdingProvider(cache_client)

    def get_current_prices(
        self,
        assets: List[Dict[str, Any]],
        broker_provider: Optional[Any] = None,
    ) -> Dict[str, Dict[str, Decimal]]:
        """
        Fetches current prices by delegating to the best provider for each asset type.
        The order of priority:
        - Stocks: User Broker Provider (e.g. ICICI Breeze) -> Upstox -> yfinance -> NSE
        - Mutual Funds: AMFI -> NSE
        - Bonds: NSE
        """
        logger.debug(f"get_current_prices called for assets: {assets}")
        prices_data: Dict[str, Dict[str, Decimal]] = {}

        # 1. Separate assets by type for different providers
        mf_assets = [
            a
            for a in assets
            if str(a.get("asset_type")).upper().replace("_", " ") == "MUTUAL FUND"
        ]
        stock_assets = [
            a for a in assets if str(a.get("asset_type")).upper() in ("STOCK", "ETF")
        ]
        bond_assets = [a for a in assets if str(a.get("asset_type")).upper() == "BOND"]
        other_assets = [
            a
            for a in assets
            if a not in mf_assets and a not in stock_assets and a not in bond_assets
        ]

        # --- Processing by Priority ---

        # 2. Mutual Funds: AMFI is the primary source.
        if mf_assets:
            logger.debug(f"Processing {len(mf_assets)} MF assets with AMFI provider.")
            prices_data.update(self.amfi_provider.get_current_prices(mf_assets))
            logger.debug(f"Prices after AMFI: {prices_data.keys()}")

        # 3. Stocks: Broker provider (if active) -> Upstox -> yfinance
        if stock_assets:
            unresolved_stocks = list(stock_assets)
            if broker_provider:
                logger.debug(
                    f"Processing {len(unresolved_stocks)} stock assets with active Broker provider."
                )
                try:
                    broker_prices = broker_provider.get_current_prices(
                        unresolved_stocks
                    )
                    prices_data.update(broker_prices)
                    unresolved_stocks = [
                        a
                        for a in unresolved_stocks
                        if a.get("ticker_symbol") not in prices_data
                    ]
                except Exception as e:
                    logger.warning(f"Error fetching prices from Broker provider: {e}")

            if unresolved_stocks:
                logger.debug(
                    f"Processing {len(unresolved_stocks)} stock assets with Upstox provider."
                )
                upstox_prices = self.upstox_provider.get_current_prices(
                    unresolved_stocks
                )
                prices_data.update(upstox_prices)
                logger.debug(f"Prices after Upstox: {upstox_prices.keys()}")

            # Fallback to yfinance for any stock assets not resolved
            missing_stocks = [
                a
                for a in stock_assets
                if a.get("ticker_symbol") not in prices_data
                and a.get("ticker_symbol", "").replace(".NS", "") not in prices_data
            ]
            if missing_stocks:
                logger.debug(
                    f"Processing {len(missing_stocks)} missing stock assets "
                    "with yfinance provider."
                )
                prices_data.update(
                    self.yfinance_provider.get_current_prices(missing_stocks)
                )

        # 4. Bonds: NSE is the primary source.
        if bond_assets:
            logger.debug(
                f"Processing {len(bond_assets)} bond assets with NSE provider."
            )
            prices_data.update(self.nse_provider.get_current_prices(bond_assets))
            logger.debug(f"Prices after NSE (for bonds): {prices_data.keys()}")

        # 5. NSE Fallback: For any stocks or MFs not found by primary providers
        found_tickers_cleaned = {t.replace(".NS", "") for t in prices_data.keys()}

        nse_fallback_candidates = stock_assets + mf_assets
        nse_fallback_needed = [
            a
            for a in nse_fallback_candidates
            if a.get("ticker_symbol") not in found_tickers_cleaned
        ]
        if nse_fallback_needed:
            logger.debug(
                f"Found {len(nse_fallback_needed)} assets needing NSE fallback."
            )
            prices_data.update(
                self.nse_provider.get_current_prices(nse_fallback_needed)
            )
            logger.debug(f"Prices after NSE fallback: {prices_data.keys()}")

        # 6. Final yfinance Fallback: For any remaining international or other assets.
        if other_assets:
            logger.debug(f"Processing {len(other_assets)} other assets with yfinance.")
            prices_data.update(self.yfinance_provider.get_current_prices(other_assets))

        logger.debug(f"Final prices returned: {prices_data}")
        return prices_data

    def get_historical_prices(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        mf_assets = [
            a
            for a in assets
            if str(a.get("asset_type")).upper().replace("_", " ") == "MUTUAL FUND"
        ]
        other_assets = [
            a
            for a in assets
            if str(a.get("asset_type")).upper().replace("_", " ") != "MUTUAL FUND"
        ]

        historical_data: Dict[str, Dict[date, Decimal]] = {}

        if other_assets:
            # 1. Try Upstox provider first
            upstox_history = self.upstox_provider.get_historical_prices(
                other_assets, start_date, end_date
            )
            historical_data.update(upstox_history)

            # 2. Fall back to yfinance for assets not returned by Upstox
            missing_assets = [
                a for a in other_assets if a.get("ticker_symbol") not in historical_data
            ]
            if missing_assets:
                historical_data.update(
                    self.yfinance_provider.get_historical_prices(
                        missing_assets, start_date, end_date
                    )
                )

        if mf_assets:
            historical_data.update(
                self.amfi_provider.get_historical_prices(
                    mf_assets, start_date, end_date
                )
            )

        return historical_data

    def get_asset_details(
        self, ticker_symbol: str, asset_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Fetches details for a single asset.
        If asset_type is 'Mutual Fund', it will only check AMFI.
        Otherwise, it will check yfinance.

        Supports ISIN: prefix for ticker_symbol to lookup by ISIN.
        """
        # Handle ISIN: prefix
        if ticker_symbol.upper().startswith("ISIN:"):
            isin_code = ticker_symbol.split(":", 1)[1]
            # 1. Try AMFI first for Mutual Funds
            mf_details = self.amfi_provider.get_scheme_by_isin(isin_code)
            if mf_details:
                return mf_details
            if asset_type in ("Mutual Fund", "MUTUAL_FUND") or isin_code.upper().startswith("INF"):
                return None
            # 2. Try yfinance search for other assets (equities/ETFs)
            search_results = self.yfinance_provider.search(isin_code)
            if search_results:
                # Use the first match from yfinance
                return self.yfinance_provider.get_asset_details(
                    search_results[0]["ticker_symbol"]
                )
            return None

        if asset_type == "Mutual Fund" or asset_type == "MUTUAL_FUND":
            return self.amfi_provider.get_asset_details(ticker_symbol)

        # Default to yfinance for other types or if type is unknown
        return self.yfinance_provider.get_asset_details(ticker_symbol)

    def search_mutual_funds(self, query: str) -> List[Dict[str, Any]]:
        """Proxy to AMFI provider search."""
        return self.amfi_provider.search(query)

    def search_stocks(self, query: str) -> List[Dict[str, Any]]:
        """Search Yahoo Finance for stocks by name, ticker, or ISIN."""
        return self.yfinance_provider.search(query)

    def get_price_from_yfinance(self, ticker_symbol: str) -> Optional[Decimal]:
        """Proxy to YFinance provider to get a single price."""
        return self.yfinance_provider.get_price(ticker_symbol)

    def get_exchange_rate(
        self, from_currency: str, to_currency: str, date_obj: date
    ) -> Optional[Decimal]:
        """
        Fetches the exchange rate between two currencies for a specific date.
        Delegates to yfinance provider.
        """
        return self.yfinance_provider.get_exchange_rate(
            from_currency, to_currency, date_obj
        )

    def get_enrichment_data_batch(
        self, assets: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Fetches enrichment data for a list of assets in batch.
        Currently delegates to yfinance provider.
        """
        return self.yfinance_provider.get_enrichment_data_batch(assets)

    @staticmethod
    def _is_market_equity(asset_type: str) -> bool:
        return asset_type.upper().replace("_", " ") in ("STOCK", "ETF")

    @staticmethod
    def _is_mutual_fund(asset_type: str) -> bool:
        return asset_type.upper().replace("_", " ") == "MUTUAL FUND"

    def get_historical_ohlcv(
        self,
        asset: Dict[str, Any],
        start_date: date,
        end_date: date,
        range_key: str = "1Y",
    ) -> List[Dict[str, Any]]:
        """Fetch OHLCV history with Upstox->yfinance fallback and AMFI routing."""
        asset_type = str(asset.get("asset_type") or "")
        ticker = str(asset.get("ticker_symbol") or "")
        exchange = asset.get("exchange")
        currency = str(asset.get("currency") or "INR").upper()

        if self._is_mutual_fund(asset_type):
            hist_map = self.amfi_provider.get_historical_prices(
                [asset], start_date, end_date
            )
            nav_series = hist_map.get(ticker, {})
            return [
                {"date": dt.isoformat(), "close": float(price)}
                for dt, price in sorted(nav_series.items())
            ]

        if not self._is_market_equity(asset_type):
            return []

        # Use yfinance directly for foreign stocks or multi-year ranges (3Y/5Y/ALL)
        use_upstox = currency == "INR" and range_key not in ("3Y", "5Y", "ALL")
        if use_upstox:
            points = self.upstox_provider.get_historical_ohlcv(
                ticker, asset.get("isin"), start_date, end_date
            )
            if points:
                return points

        return self.yfinance_provider.get_historical_ohlcv(
            ticker, exchange, start_date, end_date
        )

    def get_asset_fundamentals(
        self, asset: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Fetch fundamentals for equities/ETFs or scheme metadata for Mutual Funds."""
        asset_type = str(asset.get("asset_type") or "")
        ticker = str(asset.get("ticker_symbol") or "")

        if self._is_mutual_fund(asset_type):
            all_nav = self.amfi_provider.get_all_nav_data() or {}
            scheme = all_nav.get(ticker) or {}
            if not scheme:
                return None
            return {
                "fund_house": scheme.get("amc") or scheme.get("fund_house"),
                "scheme_category": scheme.get("mf_sub_category")
                or scheme.get("mf_category"),
            }

        if self._is_market_equity(asset_type):
            return self.yfinance_provider.get_asset_fundamentals(
                ticker, asset.get("exchange")
            )

        return None

    def get_financial_statements(
        self, asset: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Fetch Annual & Quarterly financial statements for equities."""
        asset_type = str(asset.get("asset_type") or "")
        if not self._is_market_equity(asset_type):
            return None
        return self.yfinance_provider.get_financial_statements(
            str(asset.get("ticker_symbol") or ""), asset.get("exchange")
        )

    def get_corporate_events(self, asset: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Fetch dividend & split history for equities/ETFs."""
        asset_type = str(asset.get("asset_type") or "")
        if not self._is_market_equity(asset_type):
            return []
        return self.yfinance_provider.get_corporate_events(
            str(asset.get("ticker_symbol") or ""), asset.get("exchange")
        )

    def get_delivery_data(
        self, asset: Dict[str, Any], trading_days: int = 10
    ) -> List[Dict[str, Any]]:
        """Fetch NSE delivery qty & % for Indian equities."""
        asset_type = str(asset.get("asset_type") or "")
        currency = str(asset.get("currency") or "INR").upper()
        if not self._is_market_equity(asset_type) or currency != "INR":
            return []
        return self.nse_provider.get_delivery_data(
            str(asset.get("ticker_symbol") or ""), trading_days=trading_days
        )

    def get_shareholding_pattern(self, asset: Dict[str, Any]) -> Optional[Any]:
        """Fetch shareholding pattern & promoter pledge (NSE -> BSE -> yfinance)."""
        asset_type = str(asset.get("asset_type") or "")
        if not self._is_market_equity(asset_type):
            return None
        return self.shareholding_provider.get_shareholding_pattern(asset)

    def get_insider_trades(self, asset: Dict[str, Any]) -> Optional[Any]:
        """Fetch recent SEBI PIT insider trades on-demand from NSE."""
        asset_type = str(asset.get("asset_type") or "")
        if not self._is_market_equity(asset_type):
            return None
        return self.shareholding_provider.get_insider_trades(asset)


def get_financial_data_service() -> FinancialDataService:
    from app.cache.factory import get_cache_client

    if settings.ENVIRONMENT == "test":
        from app.tests.utils.mock_financial_data import MockFinancialDataService

        return MockFinancialDataService()
    return FinancialDataService(cache_client=get_cache_client())


# Create a singleton instance to be used throughout the application
financial_data_service = get_financial_data_service()
