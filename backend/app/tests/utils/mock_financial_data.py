from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional


class MockYFinanceProvider:
    """Mock yfinance provider for testing."""

    def get_enrichment_data(self, ticker_symbol: str, exchange: str = None):
        """Returns mock enrichment data."""
        return {
            "sector": "Technology",
            "industry": "Software",
            "country": "India",
            "market_cap": 100000000000,  # 100B (1000 Cr) - fits in BigInteger
        }

    def get_enrichment_data_batch(self, assets: List[Dict[str, Any]]):
        """Returns mock enrichment data for multiple assets."""
        return {
            a["ticker_symbol"]: self.get_enrichment_data(a["ticker_symbol"])
            for a in assets
        }


class MockAmfiProvider:
    """Mock AMFI provider for testing."""

    def get_all_nav_data(self):
        """Returns mock NAV data with category info."""
        return {
            "100033": {
                "nav": "58.98",
                "mf_category": "Equity Scheme",
                "mf_sub_category": "Large Cap Fund",
            },
            "120503": {
                "nav": "654.32",
                "mf_category": "Debt Scheme",
                "mf_sub_category": "Corporate Bond Fund",
            },
        }


class MockFinancialDataService:
    """
    A mock financial data service that returns predictable data for testing.
    """

    def __init__(self):
        self.yfinance_provider = MockYFinanceProvider()
        self.amfi_provider = MockAmfiProvider()

    MOCK_PRICES = {
        "AAPL": {
            "current_price": Decimal("175.00"),
            "previous_close": Decimal("170.00"),
        },
        "GOOGL": {
            "current_price": Decimal("150.00"),
            "previous_close": Decimal("148.00"),
        },
        "MSFT": {
            "current_price": Decimal("300.00"),
            "previous_close": Decimal("295.00"),
        },
        "RELIANCE": {
            "current_price": Decimal("2550.00"),
            "previous_close": Decimal("2540.00"),
        },
        "TCS": {
            "current_price": Decimal("3500.00"),
            "previous_close": Decimal("3490.00"),
        },
        "UPDATE": {
            "current_price": Decimal("110.00"),
            "previous_close": Decimal("105.00"),
        },
        "DELETE": {
            "current_price": Decimal("50.00"),
            "previous_close": Decimal("51.00"),
        },
        "CALC1": {
            "current_price": Decimal("110.0"),
            "previous_close": Decimal("109.0"),
        },
        "XIRRTEST": {
            "current_price": Decimal("130.0"),
            "previous_close": Decimal("129.0"),
        },
        "ASSET1": {
            "current_price": Decimal("100.00"),
            "previous_close": Decimal("99.00"),
        },
        "ASSET2": {
            "current_price": Decimal("200.00"),
            "previous_close": Decimal("198.00"),
        },
        "TXN1": {
            "current_price": Decimal("100.00"),
            "previous_close": Decimal("99.00"),
        },
        "TXN2": {
            "current_price": Decimal("200.00"),
            "previous_close": Decimal("198.00"),
        },
    }

    MOCK_MF_SEARCH_RESULTS = [
        {
            "ticker_symbol": "100033",
            "name": "Axis Bluechip Fund - Direct Plan - Growth",
            "asset_type": "Mutual Fund",
        },
        {
            "ticker_symbol": "120503",
            "name": "HDFC Index Fund - S&P BSE Sensex Plan - Direct Plan",
            "asset_type": "Mutual Fund",
        },
    ]

    MOCK_MF_PRICES = {
        "100033": {
            "current_price": Decimal("58.98"),
            "previous_close": Decimal("58.00"),
        },
        "120503": {
            "current_price": Decimal("654.32"),
            "previous_close": Decimal("650.00"),
        },
    }

    def get_current_prices(
        self, assets: List[Dict[str, Any]], broker_provider: Optional[Any] = None
    ) -> Dict[str, Dict[str, Decimal]]:
        results = {}
        for asset in assets:
            ticker = asset["ticker_symbol"]
            if ticker in self.MOCK_PRICES:
                results[ticker] = self.MOCK_PRICES[ticker]
            elif ticker in self.MOCK_MF_PRICES:
                results[ticker] = self.MOCK_MF_PRICES[ticker]
        return results

    def get_price_from_yfinance(self, ticker_symbol: str) -> Decimal | None:
        """
        Mock implementation for fetching a single price from yfinance.
        This is used as a fallback for bond pricing.
        """
        if ticker_symbol in self.MOCK_PRICES:
            return self.MOCK_PRICES[ticker_symbol]["current_price"]
        return None

    def get_historical_prices(
        self, assets: List[Dict[str, Any]], start_date: date, end_date: date
    ) -> Dict[str, Dict[date, Decimal]]:
        # This can be expanded if tests need more complex historical data
        return {}

    def get_asset_details(
        self, ticker_symbol: str, asset_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        # Make the mock more robust. First, check if the ticker is a known
        # mutual fund. This avoids relying on the asset_type being passed
        # correctly through all layers.
        for fund in self.MOCK_MF_SEARCH_RESULTS:
            if fund["ticker_symbol"] == ticker_symbol:
                # Return a structure consistent with what the real service would provide
                return {
                    "name": fund["name"],
                    "asset_type": "Mutual Fund",
                    "exchange": "AMFI",
                    "currency": "INR",
                    "isin": f"INF{ticker_symbol}DUMMY",  # Mock ISIN
                }

        # If it's not a mutual fund, check if it's a known stock.
        # Use consistent names matching what search_stocks returns
        mock_stocks = {
            "AAPL": {"name": "Apple Inc.", "exchange": "NASDAQ", "currency": "USD"},
            "GOOGL": {"name": "Alphabet Inc.", "exchange": "NASDAQ", "currency": "USD"},
            "MSFT": {
                "name": "Microsoft Corporation",
                "exchange": "NASDAQ",
                "currency": "USD",
            },
            "RELIANCE": {
                "name": "Reliance Industries Ltd.",
                "exchange": "NSE",
                "currency": "INR",
            },
            "TCS": {
                "name": "Tata Consultancy Services",
                "exchange": "NSE",
                "currency": "INR",
            },
            "NTPC": {"name": "NTPC Ltd", "exchange": "NSE", "currency": "INR"},
            "SCI": {
                "name": "Shipping Corporation of India",
                "exchange": "NSE",
                "currency": "INR",
            },
        }

        if ticker_symbol in mock_stocks:
            stock = mock_stocks[ticker_symbol]
            return {
                "name": stock["name"],
                "asset_type": "Stock",
                "exchange": stock["exchange"],
                "currency": stock["currency"],
            }
        elif ticker_symbol in self.MOCK_PRICES:
            # Fallback for other tickers in MOCK_PRICES
            return {
                "name": f"{ticker_symbol} Inc.",
                "asset_type": "Stock",
                "exchange": "NASDAQ",
                "currency": "USD",
            }
        return None

    def search_mutual_funds(self, query: str) -> List[Dict[str, Any]]:
        query = query.lower()
        return [
            fund
            for fund in self.MOCK_MF_SEARCH_RESULTS
            if query in fund["name"].lower()
        ]

    def get_exchange_rate(
        self, from_currency: str, to_currency: str, date_obj: date
    ) -> Optional[Decimal]:
        if from_currency == "USD" and to_currency == "INR":
            return Decimal("83.50")
        return None

    def get_enrichment_data_batch(self, assets: List[Dict[str, Any]]):
        """Returns mock enrichment data for multiple assets."""
        return self.yfinance_provider.get_enrichment_data_batch(assets)

    def search_stocks(self, query: str) -> List[Dict[str, Any]]:
        """
        Mock search for stocks. Returns mock stock data that matches the query.
        Used by the /search-stocks/ endpoint in E2E tests.
        """
        query_upper = query.upper()
        results = []

        # Mock stock data for common tickers
        mock_stocks = {
            "AAPL": {"name": "Apple Inc.", "exchange": "NASDAQ", "currency": "USD"},
            "GOOGL": {"name": "Alphabet Inc.", "exchange": "NASDAQ", "currency": "USD"},
            "MSFT": {
                "name": "Microsoft Corporation",
                "exchange": "NASDAQ",
                "currency": "USD",
            },
            "RELIANCE": {
                "name": "Reliance Industries Ltd.",
                "exchange": "NSE",
                "currency": "INR",
            },
            "TCS": {
                "name": "Tata Consultancy Services",
                "exchange": "NSE",
                "currency": "INR",
            },
            "NTPC": {"name": "NTPC Ltd", "exchange": "NSE", "currency": "INR"},
            "SCI": {
                "name": "Shipping Corporation of India",
                "exchange": "NSE",
                "currency": "INR",
            },
        }

        for ticker, data in mock_stocks.items():
            if query_upper in ticker or query_upper in data["name"].upper():
                results.append(
                    {
                        "ticker_symbol": ticker,
                        "name": data["name"],
                        "asset_type": "STOCK",
                        "exchange": data["exchange"],
                        "currency": data["currency"],
                    }
                )

        return results

    def get_historical_ohlcv(
        self,
        asset: Dict[str, Any],
        start_date: date,
        end_date: date,
        range_key: str = "1Y",
    ) -> List[Dict[str, Any]]:
        """Return deterministic mock OHLCV history for tests."""
        ticker = asset.get("ticker_symbol", "")
        price = float(self.MOCK_PRICES.get(ticker, {}).get("current_price", Decimal("100.0")))
        return [
            {
                "date": start_date.isoformat(),
                "open": price * 0.95,
                "high": price * 0.98,
                "low": price * 0.94,
                "close": price * 0.96,
                "volume": 100000,
            },
            {
                "date": end_date.isoformat(),
                "open": price * 0.99,
                "high": price * 1.01,
                "low": price * 0.98,
                "close": price,
                "volume": 120000,
            },
        ]

    def get_asset_fundamentals(
        self, asset: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Return mock fundamentals for tests."""
        asset_type = str(asset.get("asset_type") or "").upper()
        if asset_type in ("MUTUAL FUND", "MUTUAL_FUND"):
            return {"fund_house": "Mock AMC", "scheme_category": "Large Cap Fund"}
        if asset_type not in ("STOCK", "ETF"):
            return None
        return {
            "pe_ratio": 22.5,
            "forward_pe": 19.8,
            "price_to_book": 3.2,
            "week_52_high": 200.0,
            "week_52_low": 120.0,
            "market_cap": 100000000000,
            "volume": 120000,
            "avg_volume": 110000,
            "description": "Mock company overview for testing.",
        }

    def get_financial_statements(
        self, asset: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Return mock financial statements for tests."""
        if str(asset.get("asset_type") or "").upper() not in ("STOCK", "ETF"):
            return None
        return {
            "source": "yfinance",
            "unit": "RAW",
            "currency": asset.get("currency", "INR"),
            "annual_pnl": [
                {
                    "period_end": "2026-03-31",
                    "label": "2026-03",
                    "metrics": {"revenue": 1000.0, "net_profit": 150.0},
                }
            ],
            "quarterly_pnl": [],
            "annual_balance_sheet": [],
            "annual_cash_flow": [],
        }

    def get_corporate_events(self, asset: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Return empty corporate events by default in tests."""
        return []

    def get_delivery_data(
        self, asset: Dict[str, Any], trading_days: int = 10
    ) -> List[Dict[str, Any]]:
        """Return empty delivery data by default in tests."""
        return []

    def get_shareholding_pattern(self, asset: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Return mock shareholding pattern for tests."""
        return {
            "source": "NSE",
            "symbol": str(asset.get("ticker_symbol") or ""),
            "latest_period": "Sep 2026",
            "promoter_pct": 52.5,
            "public_pct": 47.5,
            "pledged_pct": 0.0,
            "pledge_status": "SAFE",
            "quarters": [
                {
                    "period": "Sep 2026",
                    "promoter_pct": 52.5,
                    "public_pct": 47.5,
                    "pledged_pct": 0.0,
                }
            ],
        }

    def get_insider_trades(self, asset: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Return empty insider trades by default in tests."""
        return {
            "source": "NSE",
            "net_sentiment": "NEUTRAL",
            "buy_count": 0,
            "sell_count": 0,
            "net_value": 0.0,
            "recent_trades": [],
        }
