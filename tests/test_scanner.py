import unittest
from datetime import datetime, timedelta, timezone

from app.scanner import _closed_candles, _higher_timeframe, market_bias, _filter_signals_by_bias
from app.universe import eligible_market_rows


class ScannerUtilityTests(unittest.TestCase):
    def candle(self, stamp):
        return {"time": int(stamp.timestamp()), "open": 100, "high": 101,
                "low": 99, "close": 100, "volume": 10}

    def test_open_hourly_candle_is_removed(self):
        now = datetime.now(timezone.utc)
        candles = [self.candle(now - timedelta(hours=3)),
                   self.candle(now - timedelta(minutes=20))]
        result = _closed_candles(candles, "1h")
        self.assertEqual(len(result), 1)

    def test_closed_hourly_candle_is_kept(self):
        now = datetime.now(timezone.utc)
        candles = [self.candle(now - timedelta(hours=4)),
                   self.candle(now - timedelta(hours=2))]
        result = _closed_candles(candles, "1h")
        self.assertEqual(len(result), 2)

    def test_liquid_universe_is_shared_and_market_specific(self):
        rows = [
            {"symbol": "BTCUSDT", "quote_volume": 2_000_000, "change_pct": 1},
            {"symbol": "USDCUSDT", "quote_volume": 9_000_000, "change_pct": 1},
            {"symbol": "LOWUSDT", "quote_volume": 500_000, "change_pct": 1},
            {"symbol": "ETHBTC", "quote_volume": 9_000_000, "change_pct": 1},
        ]
        self.assertEqual([x["symbol"] for x in eligible_market_rows("crypto_futures", rows)], ["BTCUSDT"])
        equity = [{"symbol": "AAPL", "quote_volume": 2_000_000}, {"symbol": "SMALL", "quote_volume": 999_999}]
        self.assertEqual([x["symbol"] for x in eligible_market_rows("us_stocks", equity)], ["AAPL"])
        self.assertEqual([x["symbol"] for x in eligible_market_rows("saudi", equity)], ["AAPL"])

    def test_market_bias_follows_majority_without_fixed_margin(self):
        self.assertEqual(market_bias([{"change_pct": 1}] * 9 + [{"change_pct": -1}]), "BUY")
        self.assertEqual(market_bias([{"change_pct": -1}] * 9 + [{"change_pct": 1}]), "SELL")
        self.assertEqual(market_bias([{"change_pct": 1}] * 6 + [{"change_pct": -1}] * 4), "BUY")
        self.assertEqual(market_bias([{"change_pct": 1}] * 5 + [{"change_pct": -1}] * 5), "TIE")
        self.assertEqual(market_bias([{"change_pct": None}]), "UNAVAILABLE")
        self.assertEqual(market_bias([{"change_pct": 1}] * 4), "UNAVAILABLE")

    def test_signal_filter_never_allows_countertrend_or_neutral_trades(self):
        signals = [{"result": {"direction": "BUY"}}, {"result": {"direction": "SELL"}}]
        self.assertEqual(_filter_signals_by_bias(signals, "BUY"), [signals[0]])
        self.assertEqual(_filter_signals_by_bias(signals, "SELL"), [signals[1]])
        self.assertEqual(_filter_signals_by_bias(signals, "NEUTRAL"), [])
        self.assertEqual(_filter_signals_by_bias(signals, "UNAVAILABLE"), [])

    def test_normal_strategy_never_reverses_market_bias(self):
        # Natural-direction filter: a bearish market only permits SELL candidates.
        signals = [{"result": {"direction": "BUY"}}, {"result": {"direction": "SELL"}}]
        self.assertEqual([x["result"]["direction"] for x in _filter_signals_by_bias(signals, "SELL")], ["SELL"])
        self.assertEqual([x["result"]["direction"] for x in _filter_signals_by_bias(signals, "BUY")], ["BUY"])

    def test_monthly_interval_has_no_higher_interval(self):
        self.assertIsNone(_higher_timeframe("1M"))

    def test_timeframe_hierarchy(self):
        self.assertEqual(_higher_timeframe("15m"), "4h")
        self.assertEqual(_higher_timeframe("4h"), "1d")
        self.assertEqual(_higher_timeframe("1w"), "1M")


if __name__ == "__main__":
    unittest.main()
