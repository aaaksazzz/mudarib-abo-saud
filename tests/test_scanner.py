import unittest
from datetime import datetime,timedelta,timezone
from app.scanner import _closed_candles,_higher_timeframe,market_bias,_filter_signals_by_bias
from app.universe import eligible_market_rows

class ScannerUtilityTests(unittest.TestCase):
    def candle(self,stamp):
        return {"time":int(stamp.timestamp()),"open":100,"high":101,"low":99,"close":100,"volume":10}
    def test_open_hourly_candle_is_removed(self):
        now=datetime.now(timezone.utc); rows=[self.candle(now-timedelta(hours=3)),self.candle(now-timedelta(minutes=20))]
        self.assertEqual(len(_closed_candles(rows,"1h")),1)
    def test_closed_hourly_candle_is_kept(self):
        now=datetime.now(timezone.utc); rows=[self.candle(now-timedelta(hours=4)),self.candle(now-timedelta(hours=2))]
        self.assertEqual(len(_closed_candles(rows,"1h")),2)
    def test_liquid_universe_is_shared_and_market_specific(self):
        rows=[{"symbol":"BTCUSDT","quote_volume":2000000,"change_pct":1},{"symbol":"USDCUSDT","quote_volume":9000000,"change_pct":1},{"symbol":"LOWUSDT","quote_volume":500000,"change_pct":1},{"symbol":"ETHBTC","quote_volume":9000000,"change_pct":1}]
        self.assertEqual([x["symbol"] for x in eligible_market_rows("crypto_futures",rows)],["BTCUSDT"])
        eq=[{"symbol":"AAPL","quote_volume":2000000},{"symbol":"SMALL","quote_volume":999999}]
        self.assertEqual([x["symbol"] for x in eligible_market_rows("us_stocks",eq)],["AAPL"])
    def test_market_bias_requires_decisive_breadth(self):
        self.assertEqual(market_bias([{"change_pct":1}]*9+[{"change_pct":-1}]),"BUY")
        self.assertEqual(market_bias([{"change_pct":-1}]*9+[{"change_pct":1}]),"SELL")
        self.assertEqual(market_bias([{"change_pct":1}]*5+[{"change_pct":-1}]*5),"NEUTRAL")
        self.assertEqual(market_bias([{"change_pct":None}]),"UNAVAILABLE")
    def test_decisive_bias_filters_but_neutral_does_not_block_candidates(self):
        signals=[{"result":{"direction":"BUY"}},{"result":{"direction":"SELL"}}]
        self.assertEqual(_filter_signals_by_bias(signals,"BUY"),[signals[0]])
        self.assertEqual(_filter_signals_by_bias(signals,"SELL"),[signals[1]])
        self.assertEqual(_filter_signals_by_bias(signals,"NEUTRAL"),signals)
        self.assertEqual(_filter_signals_by_bias(signals,"UNAVAILABLE"),signals)
    def test_monthly_interval_has_no_higher_interval(self):
        self.assertIsNone(_higher_timeframe("1M"))
    def test_timeframe_hierarchy(self):
        self.assertEqual(_higher_timeframe("15m"),"4h")
        self.assertEqual(_higher_timeframe("4h"),"1d")
        self.assertEqual(_higher_timeframe("1w"),"1M")

if __name__=="__main__": unittest.main()
