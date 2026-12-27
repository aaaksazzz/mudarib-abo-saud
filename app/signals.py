from statistics import mean, pstdev
import math


def _ema(values, period):
    alpha = 2 / (period + 1)
    out = [values[0]]
    for value in values[1:]:
        out.append(value * alpha + out[-1] * (1 - alpha))
    return out


def _rsi(closes, period=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    avg_gain = mean(gains[-period:])
    avg_loss = mean(losses[-period:])
    if avg_gain == 0 and avg_loss == 0:
        return 50.0
    if avg_loss == 0:
        return 100.0
    if avg_gain == 0:
        return 0.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def _atr_series(highs, lows, closes):
    trs = []
    for i in range(1, len(closes)):
        trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i-1]),
                       abs(lows[i] - closes[i-1])))
    out = []
    for i in range(len(trs)):
        window = trs[max(0, i-13):i+1]
        out.append(mean(window))
    return out


def _adx(highs, lows, closes, period=14):
    tr, plus_dm, minus_dm = [], [], []
    for i in range(1, len(closes)):
        up = highs[i] - highs[i-1]
        down = lows[i-1] - lows[i]
        plus_dm.append(up if up > down and up > 0 else 0)
        minus_dm.append(down if down > up and down > 0 else 0)
        tr.append(max(highs[i]-lows[i], abs(highs[i]-closes[i-1]),
                      abs(lows[i]-closes[i-1])))
    if len(tr) < period * 2:
        return 0.0, 0.0, 0.0
    dx_values = []
    for i in range(period-1, len(tr)):
        atr = mean(tr[i-period+1:i+1])
        if atr <= 0:
            continue
        pdi = 100 * mean(plus_dm[i-period+1:i+1]) / atr
        mdi = 100 * mean(minus_dm[i-period+1:i+1]) / atr
        denom = pdi + mdi
        dx_values.append((100 * abs(pdi-mdi) / denom) if denom else 0)
    denominator = mean(tr[-period:])
    if denominator <= 0:
        return 0.0, 0.0, 0.0
    return (mean(dx_values[-period:]) if dx_values else 0,
            (100 * mean(plus_dm[-period:]) / denominator),
            (100 * mean(minus_dm[-period:]) / denominator))


def _supertrend(highs, lows, closes, atr_values, multiplier=3):
    """Standard final-band Supertrend direction using completed candles."""
    if len(atr_values) < 2:
        return None
    upper, lower = [], []
    for i, atr in enumerate(atr_values):
        mid = (highs[i + 1] + lows[i + 1]) / 2
        basic_upper = mid + multiplier * atr
        basic_lower = mid - multiplier * atr
        if i == 0:
            upper.append(basic_upper)
            lower.append(basic_lower)
            continue
        previous_close = closes[i]
        upper.append(basic_upper if basic_upper < upper[-1] or previous_close > upper[-1] else upper[-1])
        lower.append(basic_lower if basic_lower > lower[-1] or previous_close < lower[-1] else lower[-1])
    trend = "BUY" if closes[1] > upper[0] else "SELL"
    for i in range(1, len(upper)):
        close = closes[i + 1]
        if trend == "SELL" and close > upper[i]:
            trend = "BUY"
        elif trend == "BUY" and close < lower[i]:
            trend = "SELL"
    return trend


def analyze(candles):
    """Multi-method technical confirmation for independent market scanning."""
    if len(candles) < 60:
        return {"status":"insufficient_data","reason":"نحتاج 60 شمعة مكتملة على الأقل"}
    opens = [float(x["open"]) for x in candles]
    closes = [float(x["close"]) for x in candles]
    highs = [float(x["high"]) for x in candles]
    lows = [float(x["low"]) for x in candles]
    volumes = [float(x.get("volume", 0) or 0) for x in candles]
    if any(not math.isfinite(v) for values in (opens, closes, highs, lows, volumes) for v in values):
        return {"status":"invalid_data","reason":"بيانات الأسعار أو الأحجام غير صالحة"}
    if (any(price <= 0 for values in (opens, closes, highs, lows) for price in values)
            or any(volume < 0 for volume in volumes)
            or any(h < max(o, c, l) or l > min(o, c, h) for o, h, l, c in zip(opens, highs, lows, closes))):
        return {"status":"invalid_data","reason":"ترتيب أسعار الشموع أو الأحجام غير صالح"}
    e20, e50 = _ema(closes, 20), _ema(closes, 50)
    macd_line = [a-b for a,b in zip(_ema(closes,12), _ema(closes,26))]
    macd_signal = _ema(macd_line,9)
    macd_hist = macd_line[-1] - macd_signal[-1]
    rsi = _rsi(closes)
    atr_values = _atr_series(highs,lows,closes)
    atr = atr_values[-1] if atr_values else 0
    adx, plus_di, minus_di = _adx(highs,lows,closes)
    last = closes[-1]
    recent_high, recent_low = max(highs[-20:-1]), min(lows[-20:-1])
    middle = mean(closes[-20:])
    deviation = pstdev(closes[-20:])
    upper_band, lower_band = middle + 2*deviation, middle - 2*deviation
    supertrend = _supertrend(highs,lows,closes,atr_values)
    volume_avg = mean(volumes[-20:]) if volumes else 0
    volume_confirmed = bool(volume_avg and volumes[-1] >= volume_avg)
    bullish_votes = [
        last > e20[-1] > e50[-1],
        macd_hist > 0,
        rsi >= 52,
        supertrend == "BUY",
        plus_di > minus_di and adx >= 18,
    ]
    bearish_votes = [
        last < e20[-1] < e50[-1],
        macd_hist < 0,
        rsi <= 48,
        supertrend == "SELL",
        minus_di > plus_di and adx >= 18,
    ]
    bull_score, bear_score = sum(bullish_votes), sum(bearish_votes)
    raw_direction = "BUY" if bull_score >= 3 and bull_score > bear_score else "SELL" if bear_score >= 3 and bear_score > bull_score else "NEUTRAL"
    # Inverse strategy: reverse only confirmed directional candidates.
    # NEUTRAL remains NEUTRAL; risk levels are calculated for the reversed side.
    direction = {"BUY": "SELL", "SELL": "BUY"}.get(raw_direction, "NEUTRAL")
    methods = ["EMA20/EMA50","RSI14","MACD12/26/9","ATR14","ADX14","Supertrend(3,14)","INVERSE_DIRECTION",
               "Bollinger20","Swing support/resistance","Fibonacci swing range","Volume confirmation"]
    swing_range = recent_high - recent_low
    fibonacci = {str(level):round(recent_high-swing_range*level,8) for level in (0.236,0.382,0.5,0.618,0.786)}
    # Approximate volume profile: close-price bin with the greatest traded volume.
    bins = {}
    for candle in candles[-100:]:
        price = round(float(candle["close"]), 4)
        bins[price] = bins.get(price, 0) + float(candle.get("volume", 0) or 0)
    volume_poc = max(bins, key=bins.get) if bins and max(bins.values()) > 0 else None
    diagnostics = {"rsi14":round(rsi,2),"macd_histogram":round(macd_hist,8),
        "adx14":round(adx,2),"plus_di":round(plus_di,2),"minus_di":round(minus_di,2),
        "supertrend":supertrend,"bollinger_upper":round(upper_band,8),
        "bollinger_lower":round(lower_band,8),"swing_high":round(recent_high,8),
        "swing_low":round(recent_low,8),"fibonacci_retracements":fibonacci,
        "volume_profile_poc":volume_poc,"volume_confirmed":volume_confirmed,
        "bullish_votes":bull_score,"bearish_votes":bear_score,
        "original_direction":raw_direction,"inverse_strategy":True}
    if direction == "NEUTRAL" or atr <= 0:
        return {"status":"no_signal","direction":direction,"reason":"تأكيد المؤشرات الفنية غير كافٍ أو الاتجاه متعارض",
                "method":", ".join(methods),"diagnostics":diagnostics}
    entry = last
    stop = min(recent_low, entry-1.5*atr) if direction=="BUY" else max(recent_high, entry+1.5*atr)
    risk = abs(entry-stop)
    if risk <= 0:
        return {"status":"no_signal","reason":"مخاطرة غير صالحة","method":", ".join(methods),"diagnostics":diagnostics}
    sign = 1 if direction=="BUY" else -1
    return {"status":"candidate","direction":direction,"entry":round(entry,8),"stop":round(stop,8),
        "targets":[round(entry+sign*risk*x,8) for x in (1.5,2.5,3.5)],
        "risk_reward":3.5,"method":", ".join(methods),
        "confidence":round(max(bull_score,bear_score)/5*100,1),
        "reason":f"الاستراتيجية العكسية: الإشارة الأصلية {raw_direction} انعكست إلى {direction} بعد تأكيد ثلاثة مؤشرات أو أكثر؛ مستويات بحثية لا تضمن تحقق الأهداف",
        "diagnostics":diagnostics}
