import math
import unittest
import as_ai_analyst_strategy as strategy


class ASAIAnalystStrategyTests(unittest.TestCase):
    def _rising_market(self):
        closes = [100 + i * 0.08 + 1.2 * math.sin(i * 0.45) for i in range(100)]
        ema20 = strategy._ema(closes[:-1], 20)[-1]
        rows = []
        for i, close in enumerate(closes):
            op = close - 0.35
            high = close + 0.45
            low = close - 0.55
            volume = 100
            if i == 98:
                low = ema20 + 0.08
                volume = 160
            rows.append([i * 900000, op, high, low, close, volume])
        return rows

    def test_last_forming_candle_is_excluded(self):
        rows = [[i, 100, 101, 99, 100, 10] for i in range(70)]
        self.assertEqual(len(strategy._bars(rows)), 69)

    def test_targets_are_one_two_three_r_for_both_sides(self):
        self.assertEqual(strategy.target_prices(100, "BUY", 98), (102, 104, 106))
        self.assertEqual(strategy.target_prices(100, "SELL", 102), (98, 96, 94))
        self.assertIsNone(strategy.target_prices(100, "BUY", 101))

    def test_all_markets_and_timeframes_supported(self):
        self.assertEqual(len(strategy.MARKETS), 7)
        self.assertEqual(strategy.TIMEFRAMES, ("15m", "1h", "4h", "1d", "1w", "1M"))
        self.assertEqual(set(strategy.FRAME_PROFILES), set(strategy.TIMEFRAMES))

    def test_trend_pullback_can_publish_confirmed_buy(self):
        result = strategy.analyze("futures", "BTCUSDT", self._rising_market(), "15m", market_bias="BUY")
        self.assertIsNotNone(result)
        self.assertEqual(result["side"], "BUY")
        self.assertGreaterEqual(result["score"], 72)
        self.assertLess(result["stop"], result["entry"])
        self.assertLess(result["entry"], result["tp1"])
        self.assertLess(result["tp1"], result["tp2"])
        self.assertLess(result["tp2"], result["tp3"])
        self.assertEqual(result["reward_risk"], 3.0)
        self.assertEqual(result["strategy_fingerprint"], strategy.STRATEGY_FINGERPRINT)
        self.assertIn(result["signal_strength"], ("BUY", "STRONG_BUY"))
        self.assertIn(result["signal_label"], ("شراء", "شراء قوي"))

    def test_market_bias_is_a_hard_direction_gate(self):
        rising = self._rising_market()
        self.assertIsNone(strategy.analyze("futures", "BTCUSDT", rising, "15m", market_bias="SELL"))
        self.assertIsNone(strategy.analyze("futures", "BTCUSDT", rising, "15m", market_bias="NEUTRAL"))
        allowed = strategy.analyze("futures", "BTCUSDT", rising, "15m", market_bias="BUY")
        self.assertIsNotNone(allowed)
        self.assertEqual(allowed["side"], "BUY")

    def test_bearish_market_bias_allows_only_sell_setup(self):
        closes = [150 - i * 0.08 + 1.2 * math.sin(i * 0.45) for i in range(100)]
        ema20 = strategy._ema(closes[:-1], 20)[-1]
        rows = []
        for i, close in enumerate(closes):
            op, high, low, volume = close + 0.35, close + 0.45, close - 0.55, 100
            if i == 98:
                high, volume = ema20 - 0.03, 160
            rows.append([i * 900000, op, high, low, close, volume])
        allowed = strategy.analyze("futures", "ETHUSDT", rows, "15m", market_bias="SELL")
        self.assertIsNotNone(allowed)
        self.assertEqual(allowed["side"], "SELL")
        self.assertIsNone(strategy.analyze("futures", "ETHUSDT", rows, "15m", market_bias="BUY"))

    def test_spot_never_publishes_sell(self):
        rows = [[i * 900000, 100-i*.05, 101-i*.05, 99-i*.05, 100-i*.05, 100] for i in range(100)]
        result = strategy.analyze("spot", "BTCUSDT", rows, "15m")
        self.assertIsNone(result)

    def test_downtrend_can_publish_confirmed_sell_on_short_capable_market(self):
        closes = [150 - i * 0.08 + 1.2 * math.sin(i * 0.45) for i in range(100)]
        ema20 = strategy._ema(closes[:-1], 20)[-1]
        rows = []
        for i, close in enumerate(closes):
            op, high, low, volume = close + 0.35, close + 0.45, close - 0.55, 100
            if i == 98:
                high = ema20 - 0.03
                volume = 160
            rows.append([i * 900000, op, high, low, close, volume])
        result = strategy.analyze("futures", "ETHUSDT", rows, "15m", market_bias="SELL")
        self.assertIsNotNone(result)
        self.assertEqual(result["side"], "SELL")
        self.assertEqual(result["signal_label"], "بيع قوي")
        self.assertGreater(result["stop"], result["entry"])
        self.assertGreater(result["entry"], result["tp1"])
        self.assertEqual(result["strategy_mode"], "DIRECTIONAL_TREND_PULLBACK_BREAKOUT")

    def test_spot_remains_buy_only(self):
        rows = [[i * 900000, 150-i*.08, 151-i*.08, 149-i*.08, 150-i*.08, 100] for i in range(100)]
        self.assertIsNone(strategy.analyze("spot", "ETHUSDT", rows, "15m"))

    def test_alpha_remains_buy_only(self):
        rows = [[i * 900000, 150-i*.08, 151-i*.08, 149-i*.08, 150-i*.08, 100] for i in range(100)]
        self.assertIsNone(strategy.analyze("alpha", "ALPHAUSDT", rows, "15m"))

    def test_15m_entry_must_match_completed_4h_trend(self):
        rising_15m = self._rising_market()
        falling_4h = [[i * 14400000, 150-i*.08, 151-i*.08, 149-i*.08, 150-i*.08, 100] for i in range(100)]
        result = strategy.analyze("futures", "BTCUSDT", rising_15m, "15m", higher_timeframe_rows=falling_4h)
        self.assertIsNone(result)

    def test_insufficient_or_sideways_data_is_rejected(self):
        short = [[i * 900000, 100, 101, 99, 100, 10] for i in range(40)]
        self.assertIsNone(strategy.analyze("futures", "BTCUSDT", short, "15m"))
        flat = [[i * 900000, 100, 100.2, 99.8, 100, 10] for i in range(100)]
        self.assertIsNone(strategy.analyze("futures", "BTCUSDT", flat, "15m"))

    def test_engine_self_test(self):
        result = strategy.diagnostic_self_test()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["strategy_mode"], "DIRECTIONAL_TREND_PULLBACK_BREAKOUT")

    def test_strategy_lab_has_multi_million_search_space_and_bounded_sample(self):
        import strategy_lab
        self.assertGreater(strategy_lab.CANDIDATE_SPACE, 1_000_000)
        first = strategy_lab.generate_candidates("BTCUSDT", "15m", 32)
        second = strategy_lab.generate_candidates("BTCUSDT", "15m", 32)
        self.assertEqual(first, second)
        self.assertLessEqual(len(first), 32)
        self.assertTrue(all(item["fast"] < item["slow"] for item in first))

    def test_strategy_lab_rejects_neutral_market(self):
        import strategy_lab
        rows = [[i * 900000, 100, 101, 99, 100, 100] for i in range(150)]
        self.assertIsNone(strategy_lab.analyze("futures", "BTCUSDT", rows, "15m", "NEUTRAL"))


if __name__ == "__main__":
    unittest.main()
