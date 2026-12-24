"""Offline tests: yfinance symbol variants must never fall back to a bare (US) ticker
for India/Europe, otherwise e.g. INFY on BSE returns the NYSE ADR in USD."""
import unittest
from unittest import mock

import pandas as pd

from jyapystock import yfinance_support as yfs


class TestSymbolVariants(unittest.TestCase):
    def test_india_nse(self):
        self.assertEqual(yfs.get_symbol_variants("INFY", "india", "nse"), ["INFY.NS"])

    def test_india_bse(self):
        self.assertEqual(yfs.get_symbol_variants("INFY", "india", "bse"), ["INFY.BO"])

    def test_india_no_exchange(self):
        self.assertEqual(yfs.get_symbol_variants("INFY", "india"), ["INFY.NS", "INFY.BO"])

    def test_india_already_suffixed_or_index_unchanged(self):
        self.assertEqual(yfs.get_symbol_variants("INFY.NS", "india", "nse"), ["INFY.NS"])
        self.assertEqual(yfs.get_symbol_variants("^NSEI", "india"), ["^NSEI"])

    def test_europe_never_bare(self):
        self.assertEqual(yfs.get_symbol_variants("SAP", "europe", "xetr"), ["SAP.DE"])
        self.assertNotIn("SAP", yfs.get_symbol_variants("SAP", "europe"))

    def test_usa_unchanged(self):
        self.assertEqual(yfs.get_symbol_variants("AAPL", "usa"), ["AAPL"])
        self.assertEqual(yfs.get_symbol_variants("BRK.B", "usa"), ["BRK-B", "BRK.B"])


class TestNoUsFallback(unittest.TestCase):
    def test_bse_missing_does_not_query_bare_symbol(self):
        queried = []

        def fake_ticker(sym):
            queried.append(sym)
            t = mock.Mock()
            t.history.return_value = pd.DataFrame() if sym.endswith(".BO") else pd.DataFrame(
                {"Open": [1], "High": [1], "Low": [1], "Close": [12.85], "Volume": [1]},
                index=pd.DatetimeIndex(["2026-12-02"], name="Date"),
            )
            return t

        with mock.patch.object(yfs.yf, "Ticker", side_effect=fake_ticker):
            self.assertIsNone(yfs.get_yfinance_historical_prices("INFY", "2026-12-01", "2026-12-03", "india", "bse"))
            self.assertIsNone(yfs.get_yfinance_live_price("INFY", "india", "bse"))
        self.assertEqual(set(queried), {"INFY.BO"})


if __name__ == "__main__":
    unittest.main()
