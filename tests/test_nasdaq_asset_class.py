"""Offline tests for NASDAQ asset-class (stocks/etf) ordering and caching."""
import unittest
from unittest import mock

from jyapystock import nasdaq_support as ns


def _resp(payload, status=200):
    r = mock.Mock()
    r.status_code = status
    r.json.return_value = payload
    return r


HIST_OK = {"data": {"tradesTable": {"rows": [
    {"date": "12/02/2026", "close": "$10.00", "open": "$9.00", "high": "$11.00", "low": "$8.00", "volume": "1,000"}]}}}
HIST_EMPTY = {"data": {"tradesTable": {"rows": []}}}
LIVE_OK = {"data": {"primaryData": {"lastSalePrice": "$10.50", "change": "0.5", "lastTradeTimestamp": "t"}}}


def _classes(call_args_list):
    return [c.args[0].split("assetclass=")[1].split("&")[0] for c in call_args_list]


class TestAssetClassOrder(unittest.TestCase):
    def setUp(self):
        ns._asset_class_cache.clear()

    def test_default_order_stocks_then_etf(self):
        self.assertEqual(ns._asset_class_order("SPY"), ["stocks", "etf"])

    def test_explicit_class_tried_alone(self):
        self.assertEqual(ns._asset_class_order("SPY", "etf"), ["etf"])

    def test_invalid_class_rejected(self):
        with self.assertRaises(ValueError):
            ns._asset_class_order("SPY", "bond")

    def test_cached_class_goes_first(self):
        ns._remember_asset_class("spy", "etf")
        self.assertEqual(ns._asset_class_order("SPY"), ["etf", "stocks"])


class TestHistorical(unittest.TestCase):
    def setUp(self):
        ns._asset_class_cache.clear()

    def test_etf_found_on_second_try_then_cached(self):
        with mock.patch.object(ns.requests, "get", side_effect=[_resp(HIST_EMPTY), _resp(HIST_OK)]) as g:
            self.assertEqual(len(ns.get_nasdaq_historical_prices("SPY", "2026-12-01", "2026-12-03", "usa")), 1)
            self.assertEqual(_classes(g.call_args_list), ["stocks", "etf"])
        with mock.patch.object(ns.requests, "get", return_value=_resp(HIST_OK)) as g:
            ns.get_nasdaq_historical_prices("SPY", "2026-12-01", "2026-12-03", "usa")
            self.assertEqual(_classes(g.call_args_list), ["etf"])  # no wasted "stocks" call

    def test_explicit_hint_makes_single_call(self):
        with mock.patch.object(ns.requests, "get", return_value=_resp(HIST_OK)) as g:
            ns.get_nasdaq_historical_prices("SPY", "2026-12-01", "2026-12-03", "usa", asset_class="etf")
            self.assertEqual(_classes(g.call_args_list), ["etf"])

    def test_explicit_hint_does_not_fall_back(self):
        with mock.patch.object(ns.requests, "get", return_value=_resp(HIST_EMPTY)) as g:
            self.assertIsNone(ns.get_nasdaq_historical_prices("SPY", "2026-12-01", "2026-12-03", "usa", asset_class="stocks"))
            self.assertEqual(len(g.call_args_list), 1)


class TestLive(unittest.TestCase):
    def setUp(self):
        ns._asset_class_cache.clear()

    def test_live_uses_and_updates_cache(self):
        ns._remember_asset_class("SPY", "etf")
        with mock.patch.object(ns.requests, "get", return_value=_resp(LIVE_OK)) as g:
            self.assertEqual(ns.get_nasdaq_live_price("SPY", "usa")["price"], 10.5)
            self.assertEqual(_classes(g.call_args_list), ["etf"])

    def test_live_explicit_hint(self):
        with mock.patch.object(ns.requests, "get", return_value=_resp(LIVE_OK)) as g:
            ns.get_nasdaq_live_price("CSCO", "usa", asset_class="stocks")
            self.assertEqual(_classes(g.call_args_list), ["stocks"])
            self.assertEqual(ns._asset_class_cache["CSCO"], "stocks")


if __name__ == "__main__":
    unittest.main()
