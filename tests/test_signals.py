import unittest

from app.signals import analyze, _rsi


class SignalAnalysisTests(unittest.TestCase):
    def candles(self, direction="up", count=120):
        rows = []
        for i in range(count):
            close = 100 + i * 0.7 if direction == "up" else 200 - i * 0.7
            rows.append({
                "time": i * 3600,
                "open": close - 0.2 if direction == "up" else close + 0.2,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": 1000 + i,
            })
        return rows

    def test_insufficient_history_is_rejected(self):
        result = analyze(self.candles(count=30))
        self.assertEqual(result["status"], "insufficient_data")

    def test_flat_market_rsi_is_neutral(self):
        self.assertEqual(_rsi([100.0] * 30), 50.0)

    def test_non_finite_prices_are_rejected(self):
        candles = self.candles()
        candles[-1]["close"] = float("nan")
        self.assertEqual(analyze(candles)["status"], "invalid_data")

    def test_invalid_ohlc_relationship_is_rejected(self):
        candles = self.candles()
        candles[-1]["high"] = candles[-1]["close"] - 1
        self.assertEqual(analyze(candles)["status"], "invalid_data")

    def test_bullish_market_keeps_buy_direction_and_buy_levels(self):
        result = analyze(self.candles("up"))
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["diagnostics"]["original_direction"], "BUY")
        self.assertEqual(result["direction"], "BUY")
        self.assertEqual(result["diagnostics"]["strategy_mode"], "NORMAL")
        self.assertEqual(len(result["targets"]), 3)
        self.assertGreater(result["stop"], result["entry"])
        self.assertTrue(result["targets"][0] > result["targets"][1] > result["targets"][2])

    def test_bearish_market_keeps_sell_direction_and_sell_levels(self):
        result = analyze(self.candles("down"))
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["diagnostics"]["original_direction"], "SELL")
        self.assertEqual(result["direction"], "SELL")
        self.assertEqual(result["diagnostics"]["strategy_mode"], "NORMAL")
        self.assertEqual(len(result["targets"]), 3)
        self.assertLess(result["stop"], result["entry"])
        self.assertTrue(result["targets"][0] < result["targets"][1] < result["targets"][2])


if __name__ == "__main__":
    unittest.main()
