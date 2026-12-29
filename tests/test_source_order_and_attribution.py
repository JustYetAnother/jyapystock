"""Offline tests: results carry the winning source; source order is respected."""
import unittest
from unittest import mock

from jyapystock import stock_price_provider as spp
from jyapystock.stock_price_provider import StockPriceProvider, AUTO_ORDER

LIVE = {"timestamp": "t", "price": 1.0, "change_percent": 0.0}
HIST = [{"date": "2026-12-02", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10}]


def patch_all(**returns):
    """Patch every provider function; unspecified ones return None. Returns (patches, mocks)."""
    names = {
        "yfinance": ("get_yfinance_live_price", "get_yfinance_historical_prices"),
        "nse": ("get_nse_live_price", "get_nse_historical_prices"),
        "bse": ("get_bse_live_price", "get_bse_historical_prices"),
        "nasdaq": ("get_nasdaq_live_price", "get_nasdaq_historical_prices"),
        "alphavantage": ("get_alpha_vantage_live_price", "get_alpha_vantage_historical_price"),
        "nyse": ("get_nyse_live_price", "get_nyse_historical_prices"),
    }
    calls, patches = [], []
    for src, (live_fn, hist_fn) in names.items():
        live_ret, hist_ret = returns.get(src, (None, None))

        def mk(ret, tag):
            def f(*a, **k):
                calls.append(tag)
                return ret
            return f
        patches.append(mock.patch.object(spp, live_fn, side_effect=mk(live_ret, src)))
        patches.append(mock.patch.object(spp, hist_fn, side_effect=mk(hist_ret, src)))
    return patches, calls


class _Base(unittest.TestCase):
    def run_with(self, returns, fn):
        patches, calls = patch_all(**returns)
        for p in patches:
            p.start()
        self.addCleanup(mock.patch.stopall)
        return fn(), calls


class TestSourceAttribution(_Base):
    def test_live_includes_winning_source_and_does_not_mutate(self):
        res, _ = self.run_with({"nse": (LIVE, None)},
                               lambda: StockPriceProvider("India", source="nse").get_live_price("X"))
        self.assertEqual(res["source"], "nse")
        self.assertNotIn("source", LIVE)

    def test_auto_reports_concrete_source_not_auto(self):
        res, _ = self.run_with({"bse": (LIVE, HIST)}, lambda: StockPriceProvider("India").get_live_price("X"))
        self.assertEqual(res["source"], "bse")

    def test_historical_records_carry_source(self):
        res, _ = self.run_with({"yfinance": (None, HIST)},
                               lambda: StockPriceProvider("India", source="yfinance").get_historical_price("X", "2026-12-01", "2026-12-03"))
        self.assertEqual([r["source"] for r in res], ["yfinance"])
        self.assertNotIn("source", HIST[0])

    def test_none_when_nothing_answers(self):
        res, _ = self.run_with({}, lambda: StockPriceProvider("India").get_live_price("X"))
        self.assertIsNone(res)


class TestSourceOrder(_Base):
    def test_list_order_is_respected(self):
        res, calls = self.run_with({"nse": (LIVE, None), "yfinance": (LIVE, None)},
                                   lambda: StockPriceProvider("India", source=["nse", "yfinance"]).get_live_price("X"))
        self.assertEqual(res["source"], "nse")
        self.assertEqual(calls, ["nse"])

    def test_fallback_follows_list_order(self):
        res, calls = self.run_with({"yfinance": (LIVE, None)},
                                   lambda: StockPriceProvider("India", source=["nse", "yfinance"]).get_live_price("X"))
        self.assertEqual(res["source"], "yfinance")
        self.assertEqual(calls, ["nse", "yfinance"])

    def test_auto_expands_in_place_without_duplicates(self):
        p = StockPriceProvider("India", source=["nse", "auto"])
        self.assertEqual(p._ordered_sources(), ["nse", "yfinance", "bse", "nasdaq", "alphavantage", "nyse"])

    def test_default_auto_order(self):
        self.assertEqual(StockPriceProvider("India")._ordered_sources(), AUTO_ORDER)

    def test_auto_preferred_source_called_once(self):
        _, calls = self.run_with({}, lambda: StockPriceProvider("India", source=["nse", "auto"]).get_live_price("X"))
        self.assertEqual(calls.count("nse"), 1)

    def test_inapplicable_source_is_skipped(self):
        # nasdaq doesn't serve India, so it must never be called there
        _, calls = self.run_with({}, lambda: StockPriceProvider("India", source=["nasdaq", "nse"]).get_live_price("X"))
        self.assertEqual(calls, ["nse"])


if __name__ == "__main__":
    unittest.main()
