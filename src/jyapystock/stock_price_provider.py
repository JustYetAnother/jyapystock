"""
jyapystock: Stock price library supporting live and historical prices for Indian and American stocks.
Sources: yfinance (default), Alpha Vantage (optional)
"""

from datetime import datetime
from typing import Optional, Union, List
import os
from jyapystock.alpha_vantage_support import get_alpha_vantage_live_price, get_alpha_vantage_historical_price
from jyapystock.yfinance_support import get_yfinance_live_price, get_yfinance_historical_prices, get_yfinance_stock_info
from jyapystock.nasdaq_support import get_nasdaq_live_price, get_nasdaq_historical_prices
from jyapystock.nse_support import get_nse_live_price, get_nse_historical_prices
from jyapystock.bse_support import get_bse_live_price, get_bse_historical_prices
from jyapystock.nyse_support import get_nyse_live_price, get_nyse_historical_prices

# Order used when source is None or contains "auto".
AUTO_ORDER = ["yfinance", "nse", "bse", "nasdaq", "alphavantage", "nyse"]


class StockPriceProvider:
    def __init__(self, country: str, source: Optional[Union[str, List[str]]] = None, alpha_vantage_api_key: Optional[str] = None, exchange: Optional[str] = None):
        """Create a provider.

        If `source` is None or 'auto', the provider tries the sources in AUTO_ORDER
        (yfinance, nse, bse, nasdaq, alphavantage, nyse), skipping those that don't apply to the
        country/exchange. Otherwise specify `source` as a string (e.g., 'yfinance') or a list in
        preferred order (e.g., ['nse', 'yfinance']). 'auto' inside a list expands in place to the
        remaining default sources, e.g. ['nse', 'auto'] tries NSE first, then the other defaults.
        """
        self.country = country.lower()
        self.check_country_validity()
        if source:
            if isinstance(source, str):
                self.source = [source.lower()]
            else:
                self.source = [s.lower() for s in source]
        else:
            self.source = ["auto"]
        self.check_source_validity()
        self.alpha_vantage_api_key = alpha_vantage_api_key
        self.exchange = exchange
        if self.exchange:
            self.exchange = self.exchange.lower()
        
        self.exchange_per_country = {
            "usa": ["nyse", "nasdaq"],
            "india": ["nse", "bse"],
            "europe": ["xetr", "xpar", "xams", "xbru", "xlis"]
        }
        self.check_exchange_validity()

        self.exchange_per_source = {
            "yfinance":["nse", "bse", "nasdaq", "nyse", "xetr", "xpar", "xams", "xbru", "xlis"],
            "alphavantage":["nasdaq", "nyse"],
            "nasdaq":["nasdaq"],
            "nyse": ["nyse"],
            "nse":["nse"],
            "bse":["bse"]
        }
        self.country_per_source = {
            "yfinance":["india", "usa", "europe"],
            "alphavantage":["usa"],
            "nasdaq":["usa"],
            "nyse": ["usa"],
            "nse":["india"],
            "bse":["india"]
        }

    def check_source_validity(self):
        """Check if the provided source is valid."""
        valid_sources = ["yfinance", "alphavantage", "nasdaq", "nse", "bse", "nyse", "auto"]
        for s in self.source:
            if s not in valid_sources:
                raise ValueError(f"Unknown source: {s}. Valid options are: {valid_sources}")

    def check_country_validity(self):
        """Check if the provided country is valid."""
        valid_countries = ["india", "usa", "europe"]
        if self.country not in valid_countries:
            raise ValueError(f"Unknown country: {self.country}. Valid options are: {valid_countries}")
    
    def check_exchange_validity(self):
        """Check if the provided exchange is valid."""
        
        if self.exchange and self.exchange not in self.exchange_per_country[self.country]:
            raise ValueError(f"Unknown exchange: {self.exchange}. Valid options are: {self.exchange_per_country[self.country]}")
    
    def is_valid_source(self, src):
        if not self.country in self.country_per_source[src]:
            return False
        if not self.exchange:
            return True
        return self.exchange in self.exchange_per_source[src]
        
    def _ordered_sources(self) -> List[str]:
        """Concrete sources to try, in order.

        ``"auto"`` expands in place to AUTO_ORDER, skipping sources already listed, so
        ``["nse", "auto"]`` tries NSE first and then the remaining default sources.
        """
        ordered: List[str] = []
        for s in self.source:
            for name in (AUTO_ORDER if s == "auto" else [s]):
                if name not in ordered:
                    ordered.append(name)
        return ordered

    def _av_key(self) -> Optional[str]:
        return self.alpha_vantage_api_key or os.environ.get("ALPHAVANTAGE_API_KEY")

    def _live_from(self, src: str, symbol: str, asset_class: Optional[str]) -> Optional[dict]:
        if not self.is_valid_source(src):
            return None
        if src == "yfinance":
            return get_yfinance_live_price(symbol, self.country, self.exchange)
        if src == "nse":
            return get_nse_live_price(symbol)
        if src == "bse":
            return get_bse_live_price(symbol)
        if src == "nasdaq":
            return get_nasdaq_live_price(symbol, self.country, asset_class)
        if src == "alphavantage":
            key = self._av_key()
            return get_alpha_vantage_live_price(symbol, key) if key else None
        if src == "nyse":
            return get_nyse_live_price(symbol)
        return None

    def _historical_from(self, src: str, symbol: str, start, end, asset_class: Optional[str]) -> Optional[list]:
        # yfinance and Alpha Vantage are not gated by is_valid_source for historical data
        if src == "yfinance":
            return get_yfinance_historical_prices(symbol, start, end, self.country, self.exchange)
        if src == "alphavantage":
            key = self._av_key()
            return get_alpha_vantage_historical_price(symbol, start, end, key) if key else None
        if not self.is_valid_source(src):
            return None
        if src == "nse":
            return get_nse_historical_prices(symbol, start, end)
        if src == "bse":
            return get_bse_historical_prices(symbol, start, end)
        if src == "nasdaq":
            return get_nasdaq_historical_prices(symbol, start, end, self.country, asset_class)
        if src == "nyse":
            return get_nyse_historical_prices(symbol, start, end, self.country)
        return None

    def get_live_price(self, symbol: str, asset_class: Optional[str] = None) -> Optional[dict]:
        """
        Get the live price for the given symbol.
        :param symbol: Symbol to fetch the live price for
        :type symbol: str
        :param asset_class: Optional "stocks" or "etf" hint (ETNs use "etf"), used only by the NASDAQ source;
                            when None both are tried (last successful class first)
        :type asset_class: str | None
        :return: Returns a dict with 'timestamp', 'price', 'change_percent' (% change from previous day close)
                 and 'source' (the source that supplied the data, e.g. 'nse'), or None if not available.
        :rtype: dict | None
        """
        for src in self._ordered_sources():
            val = self._live_from(src, symbol, asset_class)
            if val is not None:
                return {**val, "source": src}
        # No sources returned a price
        return None

    def get_historical_price(self, symbol: str, start: Union[str, datetime], end: Union[str, datetime],
                             asset_class: Optional[str] = None) -> Optional[list]:
        """
        Get historical prices for the given symbol.
        :return: A list of records with 'date', 'open', 'high', 'low', 'close', 'volume' and 'source'
                 (the source that supplied the data, e.g. 'yfinance'), or None if not available.
        :rtype: list | None
        """
        for src in self._ordered_sources():
            val = self._historical_from(src, symbol, start, end, asset_class)
            if val is not None:
                return [{**rec, "source": src} for rec in val]
        return None

    def get_stock_info(self, symbol: str) -> Optional[dict]:
        for src in self._ordered_sources():
            if src == "yfinance":
                val = get_yfinance_stock_info(symbol, self.country, self.exchange)
                if val is not None:
                    return {**val, "source": src}
        return None

# Example usage:
# provider = StockPriceProvider("USA")
# price = provider.get_live_price("AAPL")
# hist = provider.get_historical_price("AAPL", "2023-01-01", "2023-01-31")
# provider_in = StockPriceProvider("India")
# price_in = provider_in.get_live_price("RELIANCE.NS")
