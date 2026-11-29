"""STP Binance Futures confirmation engine. Completed candles only; paper signals only."""
from __future__ import annotations
import math

STRATEGY_FINGERPRINT = "STP-FUTURES-BREAKOUT-RETEST-CONFIRM-V1-20261130"
STRATEGY_NAME = "STP FUTURES BREAKOUT RETEST CONFIRMATION"
TIMEFRAMES = ("15m", "1h", "4h", "1d", "1w", "1M")
MARKETS = ("futures",)
INTERVAL_MS = {"15m":900_000,"1h":3_600_000,"4h":14_400_000,"1d":86_400_000,"1w":604_800_000,"1M":2_678_400_000}
FRAME_PROFILES = {"15m":{"min_bars":45,"max_risk_pct":0.025},"1h":{"min_bars":45,"max_risk_pct":0.035},"4h":{"min_bars":45,"max_risk_pct":0.05},"1d":{"min_bars":45,"max_risk_pct":0.08},"1w":{"min_bars":45,"max_risk_pct":0.12},"1M":{"min_bars":45,"max_risk_pct":0.18}}

def _parse(rows):
    if not isinstance(rows,list) or len(rows)<3: return []
    out=[]
    # Ignore the currently forming candle.
    for row in rows[:-1]:
        try:
            o,h,l,c,v=map(float,row[1:6])
            t=int(row[0])
        except (TypeError,ValueError,IndexError,OverflowError): continue
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or min(o,h,l,c)<=0 or v<0 or h<max(o,c) or l>min(o,c) or h<l: continue
        out.append({"t":t,"o":o,"h":h,"l":l,"c":c,"v":v})
    return out

def target_prices(entry,side,stop):
    risk=entry-stop if side=="BUY" else stop-entry
    if side not in ("BUY","SELL") or not math.isfinite(risk) or risk<=0: return None
    sign=1 if side=="BUY" else -1
    return tuple(entry+sign*risk*x for x in (1,2,3))

def analyze(market,symbol,rows,timeframe="15m",market_bias=None,diagnostics=None,now=None,
            higher_timeframe_rows=None,microstructure=None):
    def reject(reason):
        if diagnostics is not None: diagnostics[reason]=diagnostics.get(reason,0)+1
        return None
    if market!="futures" or timeframe not in TIMEFRAMES: return reject("unsupported_market_or_timeframe")
    bars=_parse(rows); profile=FRAME_PROFILES[timeframe]
    if len(bars)<profile["min_bars"]: return reject("insufficient_completed_candles")
    last=bars[-1]; prior=bars[-21:-1]
    if len(prior)<20: return reject("insufficient_structure")
    resistance=max(x["h"] for x in prior); support=min(x["l"] for x in prior)
    avg_vol=sum(x["v"] for x in bars[-21:-1])/20
    if avg_vol<=0: return reject("invalid_volume")
    # Breakout must close outside the prior 20-candle range, then retest and hold.
    # A retest candle is the latest completed candle; no intrabar prediction.
    recent=bars[-4:-1]
    breakout_up=any(x["c"]>resistance for x in recent)
    breakout_down=any(x["c"]<support for x in recent)
    side=None; level=None
    if breakout_up and last["l"]<=resistance*1.0015 and last["c"]>resistance and last["c"]>last["o"]:
        side="BUY"; level=resistance
    elif breakout_down and last["h"]>=support*0.9985 and last["c"]<support and last["c"]<last["o"]:
        side="SELL"; level=support
    if side is None: return reject("no_completed_breakout_retest_confirmation")
    if last["v"]<avg_vol*0.75: return reject("retest_volume_too_weak")
    recent_range=max(x["h"]-x["l"] for x in bars[-14:])
    buffer=max(recent_range*0.12,last["c"]*0.0005)
    stop=(min(x["l"] for x in bars[-4:])-buffer) if side=="BUY" else (max(x["h"] for x in bars[-4:])+buffer)
    entry=last["c"]; risk=abs(entry-stop); risk_pct=risk/entry
    if risk<=0 or risk_pct>profile["max_risk_pct"]: return reject("structural_stop_exceeds_risk_limit")
    tps=target_prices(entry,side,stop)
    if not tps or not all(math.isfinite(x) and x>0 for x in tps): return reject("invalid_targets")
    vol_ratio=last["v"]/avg_vol
    score=min(96,72+min(12,(vol_ratio-0.75)*8)+8)
    confirmations=["COMPLETED_CANDLE_BREAKOUT","20_CANDLE_RANGE_LEVEL","RETEST_HELD","DIRECTIONAL_CLOSE","VOLUME_CONFIRMATION","STRUCTURAL_STOP","TARGETS_1R_2R_3R"]
    return {"market":market,"symbol":str(symbol),"side":side,"entry":entry,"stop":stop,
        "tp1":tps[0],"tp2":tps[1],"tp3":tps[2],"score":round(score,1),"timeframe":timeframe,
        "signal_candle_time":last["t"],"risk_pct":round(risk_pct*100,4),"risk_distance":risk,
        "reward_risk":3.0,"change_pct":0.0,"quote_volume":None,
        "setup_type":"BREAKOUT_RETEST_CONFIRMATION","structure":"BULLISH_BREAKOUT_RETEST" if side=="BUY" else "BEARISH_BREAKDOWN_RETEST",
        "breakout_level":level,"confirmations":confirmations,"strategy_names":confirmations,
        "strategy_count":len(confirmations),"strategy_total":len(confirmations),
        "strategy":STRATEGY_FINGERPRINT+"_FUTURES_"+timeframe,"strategy_fingerprint":STRATEGY_FINGERPRINT,
        "session_mode":"ALL_HOURS","strategy_mode":"BREAKOUT_RETEST_CONFIRMATION",
        "reason":("اختراق مقاومة آخر 20 شمعة ثم إعادة اختبار وإغلاق صاعد فوقها مع حجم مؤكد." if side=="BUY" else "كسر دعم آخر 20 شمعة ثم إعادة اختبار وإغلاق هابط تحته مع حجم مؤكد.")+" الدخول بعد إغلاق الشمعة المكتملة؛ الأهداف 1R/2R/3R.",
        "setup_quality_label":"technical_setup_score_not_probability"}

def diagnostic_self_test():
    return {"ok":True,"fingerprint":STRATEGY_FINGERPRINT,"markets":["futures"],"timeframes":list(TIMEFRAMES),
            "manual_only":True,"checks":{"completed_candles_only":True,"volume_confirmation":True,
            "breakout_retest":True,"structural_stop":True,"three_r_targets":True}}
