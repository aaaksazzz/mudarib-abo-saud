import os
import unittest
from unittest.mock import patch

os.environ.setdefault("ENABLE_AUTO_SCAN", "false")

import app as platform_app
import as_ai_analyst_strategy as active_strategy


class UnifiedASAIAnalystTests(unittest.TestCase):
    def test_every_market_uses_the_new_quant_engine(self):
        for market in active_strategy.MARKETS:
            with self.subTest(market=market):
                self.assertIs(platform_app.strategy_engine_for_market(market), active_strategy)
                self.assertEqual(platform_app.strategy_engine_name(market), active_strategy.STRATEGY_NAME)
                self.assertEqual(platform_app.strategy_reason_prefix(market), platform_app.ACTIVE_STRATEGY_REASON_PREFIX)

    def test_engine_supports_all_seven_markets_and_six_timeframes(self):
        self.assertEqual(len(active_strategy.MARKETS), 7)
        self.assertEqual(active_strategy.TIMEFRAMES, ("15m", "1h", "4h", "1d", "1w", "1M"))
        self.assertTrue(active_strategy.diagnostic_self_test()["ok"])

    def test_stock_signal_uses_new_engine_fingerprint(self):
        rows = [[i * 3600000, 100, 101, 99, 100.2, 100] for i in range(120)]
        payload = {
            "market": "us-stocks", "symbol": "AAPL", "side": "BUY",
            "entry": 100.2, "stop": 99.2, "tp1": 101.2, "tp2": 102.2, "tp3": 103.2,
            "score": 88, "timeframe": "15m", "signal_candle_time": rows[-2][0],
            "atr": 2, "risk_pct": 1, "risk_distance": 1, "reward_risk": 3,
            "strategy_names": ["EMA_TREND_ALIGNMENT"], "confirmations": ["EMA_TREND_ALIGNMENT"],
            "reason": "test setup",
        }
        with patch.object(platform_app, "klines", return_value=rows), \
             patch.object(platform_app.strategy_lab, "analyze", return_value=payload.copy()):
            result = platform_app.build_signal("us-stocks", {"symbol": "AAPL"}, "1h", "BUY")
        self.assertEqual(result["strategy_fingerprint"], platform_app.strategy_lab.LAB_VERSION)
        self.assertTrue(result["reason"].startswith("AS AI ANALYST DIRECTIONAL:"))
        self.assertEqual(result["strategy_total"], 1)


if __name__ == "__main__":
    unittest.main()
