import unittest
from app.signals import analyze, _rsi

class SignalAnalysisTests(unittest.TestCase):
    def candles(self,direction="up",count=120):
        rows=[]
        for i in range(count):
            close=100+i*0.7 if direction=="up" else 200-i*0.7
            rows.append({"time":i*3600,"open":close-0.2 if direction=="up" else close+0.2,"high":close+1.0,"low":close-1.0,"close":close,"volume":1000+i})
        return rows
    def test_insufficient_history_is_rejected(self):
        self.assertEqual(analyze(self.candles(count=30))["status"],"insufficient_data")
    def test_flat_market_rsi_is_neutral(self):
        self.assertEqual(_rsi([100.0]*30),50.0)
    def test_non_finite_prices_are_rejected(self):
        c=self.candles(); c[-1]["close"]=float("nan")
        self.assertEqual(analyze(c)["status"],"invalid_data")
    def test_invalid_ohlc_relationship_is_rejected(self):
        c=self.candles(); c[-1]["high"]=c[-1]["close"]-1
        self.assertEqual(analyze(c)["status"],"invalid_data")
    def test_uptrend_produces_buy_with_buy_risk_levels(self):
        r=analyze(self.candles("up")); self.assertEqual(r["status"],"candidate")
        self.assertEqual(r["direction"],"BUY"); self.assertFalse(r["diagnostics"]["inverse_strategy"])
        self.assertEqual(len(r["targets"]),3); self.assertLess(r["stop"],r["entry"])
        self.assertTrue(r["targets"][0]<r["targets"][1]<r["targets"][2])
    def test_downtrend_produces_sell_with_sell_risk_levels(self):
        r=analyze(self.candles("down")); self.assertEqual(r["status"],"candidate")
        self.assertEqual(r["direction"],"SELL"); self.assertFalse(r["diagnostics"]["inverse_strategy"])
        self.assertEqual(len(r["targets"]),3); self.assertGreater(r["stop"],r["entry"])
        self.assertTrue(r["targets"][0]>r["targets"][1]>r["targets"][2])

if __name__=="__main__": unittest.main()
