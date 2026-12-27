import unittest
from datetime import datetime, timedelta, timezone

from app.scanner import _closed_candles, _higher_timeframe, _scan_data_status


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

    def test_technical_rejections_are_not_reported_as_data_errors(self):
        self.assertEqual(_scan_data_status([], {}, "available"), "scanned_no_candidates")

    def test_provider_or_analysis_errors_are_reported_as_partial(self):
        self.assertEqual(_scan_data_status([], {"TimeoutError": 2}, "available"), "partial")
        self.assertEqual(_scan_data_status([], {}, "partial"), "partial")

    def test_valid_signals_are_available_even_with_some_failed_symbols(self):
        self.assertEqual(_scan_data_status([{"symbol": "BTCUSDT"}], {"TimeoutError": 1}, "partial"), "available")

    def test_monthly_interval_has_no_higher_interval(self):
        self.assertIsNone(_higher_timeframe("1M"))

    def test_timeframe_hierarchy(self):
        self.assertEqual(_higher_timeframe("15m"), "4h")
        self.assertEqual(_higher_timeframe("4h"), "1d")
        self.assertEqual(_higher_timeframe("1w"), "1M")


if __name__ == "__main__":
    unittest.main()
