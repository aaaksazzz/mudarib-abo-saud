import unittest

from app.research import _asset_story, _bias_from_breadth, _timeframe_bias


class MarketStudyTests(unittest.TestCase):
    def test_futures_style_breadth_marks_bearish_market(self):
        self.assertEqual(_bias_from_breadth(42.2, 57.8, 100), "SELL")

    def test_simple_majority_decides_even_when_margin_is_small(self):
        self.assertEqual(_bias_from_breadth(48.0, 52.0, 100), "SELL")
        self.assertEqual(_bias_from_breadth(52.0, 48.0, 100), "BUY")

    def test_exact_tie_uses_average_return(self):
        self.assertEqual(_bias_from_breadth(50.0, 50.0, 100, -0.2), "SELL")
        self.assertEqual(_bias_from_breadth(50.0, 50.0, 100, 0.2), "BUY")

    def test_short_bounce_does_not_override_higher_timeframe_downtrend(self):
        reports = [
            {"timeframe": "1h", "direction": "BUY"},
            {"timeframe": "4h", "direction": "SELL"},
            {"timeframe": "1d", "direction": "SELL"},
        ]
        story = _asset_story("BTCUSDT", reports)
        self.assertEqual(story["state"], "BOUNCE_IN_DOWNTREND")

    def test_timeframe_consensus_requires_majority(self):
        self.assertEqual(_timeframe_bias(3, 7, 10), "SELL")
        self.assertEqual(_timeframe_bias(5, 5, 10), "TIE")
        self.assertEqual(_timeframe_bias(2, 1, 3), "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
