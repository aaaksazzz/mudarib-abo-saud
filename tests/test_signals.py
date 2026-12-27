import unittest

from app.signals import analyze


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

    def test_bullish_trend_returns_complete_levels(self):
        result = analyze(self.candles("up"))
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["direction"], "BUY")
        self.assertEqual(len(result["targets"]), 3)
        self.assertLess(result["stop"], result["entry"])
        self.assertTrue(result["targets"][0] < result["targets"][1] < result["targets"][2])

    def test_bearish_trend_returns_complete_levels(self):
        result = analyze(self.candles("down"))
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["direction"], "SELL")
        self.assertEqual(len(result["targets"]), 3)
        self.assertGreater(result["stop"], result["entry"])
        self.assertTrue(result["targets"][0] > result["targets"][1] > result["targets"][2])


if __name__ == "__main__":
    unittest.main()
