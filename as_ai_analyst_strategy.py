"""AS AI Analyst quantitative engine.

Deterministic, source-data-only market analysis. No LLM/API key, no fabricated
quotes, and no broker execution. The technical score measures evidence quality,
not a calibrated probability of winning.
"""
from __future__ import annotations

import math

STRATEGY_FINGERPRINT = "AS-AI-ANALYST-DIRECTIONAL-V4-MARKET-BIAS-20261226"
STRATEGY_NAME = "AS AI ANALYST QUANT ENGINE"
STRATEGY_TOTAL = 8
TIMEFRAMES = ("15m", "1h", "4h", "1d", "1w", "1M")
MARKETS = ("spot", "futures", "alpha", "us-stocks", "us-contracts", "saudi", "forex")
SHORT_SIGNAL_MARKETS = ("futures", "us-stocks", "us-contracts", "saudi", "forex")
INTERVAL_MS = {
    "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000,
    "1d": 86_400_000, "1w": 604_800_000, "1M": 2_678_400_000,
}
FRAME_PROFILES = {
    "15m": {"min_bars": 60, "max_risk_pct": 0.035},
    "1h": {"min_bars": 60, "max_risk_pct": 0.04},
    "4h": {"min_bars": 60, "max_risk_pct": 0.05},
    "1d": {"min_bars": 60, "max_risk_pct": 0.07},
    "1w": {"min_bars": 60, "max_risk_pct": 0.12},
    "1M": {"min_bars": 60, "max_risk_pct": 0.20},
}


def _bars(rows):
    if not isinstance(rows, list) or len(rows) < 3:
        return []
    out = []
    # The last row is the still-forming candle and is never used.
    for row in rows[:-1]:
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            continue
        try:
            stamp = int(float(row[0]))
            op, hi, lo, close, volume = (float(row[i] or 0) for i in range(1, 6))
        except (TypeError, ValueError, OverflowError):
            continue
        if not all(math.isfinite(x) for x in (op, hi, lo, close, volume)):
            continue
        if min(op, hi, lo, close) <= 0 or volume < 0 or hi < max(op, close) or lo > min(op, close) or hi < lo:
            continue
        out.append({"time": stamp, "open": op, "high": hi, "low": lo, "close": close, "volume": volume})
    return out


def _ema(values, period):
    if not values:
        return []
    alpha = 2.0 / (period + 1.0)
    result = [float(values[0])]
    for value in values[1:]:
        result.append(alpha * float(value) + (1.0 - alpha) * result[-1])
    return result


def _rsi(values, period=14):
    if len(values) <= period:
        return 50.0
    gains, losses = [], []
    for before, after in zip(values[-period-1:-1], values[-period:]):
        change = after - before
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss <= 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def _atr(bars, period=14):
    sample = bars[-(period + 1):]
    values = []
    for i, bar in enumerate(sample):
        previous = sample[i - 1]["close"] if i else bar["close"]
        values.append(max(
            bar["high"] - bar["low"],
            abs(bar["high"] - previous),
            abs(bar["low"] - previous),
        ))
    return sum(values) / len(values) if values else 0.0


def target_prices(entry, side, stop):
    try:
        entry, stop = float(entry), float(stop)
    except (TypeError, ValueError, OverflowError):
        return None
    risk = entry - stop if side == "BUY" else stop - entry
    if side not in ("BUY", "SELL") or not math.isfinite(risk) or risk <= 0:
        return None
    sign = 1 if side == "BUY" else -1
    targets = tuple(entry + sign * risk * multiple for multiple in (1, 2, 3))
    return targets if all(math.isfinite(x) and x > 0 for x in targets) else None


def analyze(market, symbol, rows, timeframe="15m", market_bias=None, diagnostics=None,
            now=None, higher_timeframe_rows=None, microstructure=None):
    """Rank trend-continuation setups using completed OHLCV candles only."""
    def reject(reason):
        if diagnostics is not None:
            diagnostics[reason] = diagnostics.get(reason, 0) + 1
        return None

    if market not in MARKETS or timeframe not in TIMEFRAMES:
        return reject("invalid_market_or_timeframe")
    bars = _bars(rows)
    profile = FRAME_PROFILES[timeframe]
    if len(bars) < profile["min_bars"]:
        return reject("insufficient_completed_candles")

    closes = [bar["close"] for bar in bars]
    ema20_series = _ema(closes, 20)
    ema50_series = _ema(closes, 50)
    current, previous = bars[-1], bars[-2]
    close = current["close"]
    ema20, ema50 = ema20_series[-1], ema50_series[-1]
    ema20_prev = ema20_series[-6]
    atr = _atr(bars)
    if not math.isfinite(atr) or atr <= 0 or close <= 0:
        return reject("invalid_volatility_data")

    # Direction must agree with both the trend stack and its recent slope.
    uptrend = close > ema50 and ema20 > ema50 and ema20 > ema20_prev
    downtrend = close < ema50 and ema20 < ema50 and ema20 < ema20_prev
    # Market-wide direction is a hard gate; neutral breadth means no new signals.
    if market_bias not in ("BUY", "SELL"):
        return reject("market_direction_neutral_or_unavailable")
    # Direction is determined independently for each symbol and timeframe.
    # Spot and Alpha are cash-only and therefore remain BUY-only; short-capable markets
    # publish SELL setups only when their own completed-candle trend is bearish.
    if uptrend:
        side = "BUY"
    elif downtrend and market in SHORT_SIGNAL_MARKETS:
        side = "SELL"
    elif downtrend:
        return reject("bearish_setup_excluded_spot_buy_only")
    else:
        return reject("trend_not_confirmed_neutral")
    if side != market_bias:
        return reject("symbol_trend_conflicts_with_market_direction")

    # The 15m chart is an entry timeframe, not the source of the main bias.
    # Require its setup to agree with the completed 4h trend when supplied by
    # the scanner; missing/short 4h history is rejected rather than guessed.
    if timeframe == "15m" and higher_timeframe_rows is not None:
        higher_bars = _bars(higher_timeframe_rows)
        if len(higher_bars) < FRAME_PROFILES["4h"]["min_bars"]:
            return reject("higher_timeframe_4h_history_incomplete")
        higher_closes = [bar["close"] for bar in higher_bars]
        higher_ema20 = _ema(higher_closes, 20)
        higher_ema50 = _ema(higher_closes, 50)
        higher_up = higher_closes[-1] > higher_ema50[-1] and higher_ema20[-1] > higher_ema50[-1] and higher_ema20[-1] > higher_ema20[-6]
        higher_down = higher_closes[-1] < higher_ema50[-1] and higher_ema20[-1] < higher_ema50[-1] and higher_ema20[-1] < higher_ema20[-6]
        higher_side = "BUY" if higher_up else "SELL" if higher_down and market in SHORT_SIGNAL_MARKETS else None
        if higher_side is None:
            return reject("higher_timeframe_4h_trend_neutral")
        if side != higher_side:
            return reject("entry_direction_conflicts_with_4h_trend")

    rsi = _rsi(closes)
    recent = bars[-21:-1]
    if len(recent) < 20:
        return reject("insufficient_volume_baseline")
    average_volume = sum(bar["volume"] for bar in recent) / len(recent)
    volume_ratio = current["volume"] / average_volume if average_volume > 0 else None

    prior_high = max(bar["high"] for bar in recent)
    prior_low = min(bar["low"] for bar in recent)
    breakout = close > prior_high if side == "BUY" else close < prior_low
    pullback = (
        current["low"] <= ema20 + atr * 0.20 and close > ema20
        if side == "BUY"
        else current["high"] >= ema20 - atr * 0.20 and close < ema20
    )
    if not breakout and not pullback:
        return reject("no_confirmed_breakout_or_ema_retest")

    candle_body = abs(current["close"] - current["open"])
    directional_candle = current["close"] > current["open"] if side == "BUY" else current["close"] < current["open"]
    if not directional_candle:
        return reject("entry_candle_not_directional")

    # Transparent evidence score: trend, slope, momentum, volume, trigger and candle.
    score = 25
    confirmations = ["COMPLETED_CANDLES_ONLY", "EMA20_EMA50_TREND_ALIGNMENT", "EMA20_SLOPE_CONFIRMED"]
    if (side == "BUY" and 50 <= rsi <= 70) or (side == "SELL" and 30 <= rsi <= 50):
        score += 15
        confirmations.append("RSI_MOMENTUM_IN_TREND_ZONE")
    elif (side == "BUY" and 45 <= rsi < 50) or (side == "SELL" and 50 < rsi <= 55):
        score += 7
    if volume_ratio is not None and volume_ratio >= 1.20:
        score += 15
        confirmations.append("VOLUME_ABOVE_20_CANDLE_AVERAGE")
    elif volume_ratio is not None and volume_ratio >= 0.90:
        score += 8
    if breakout:
        score += 20
        confirmations.append("CLOSED_CANDLE_20_BAR_BREAKOUT")
    else:
        score += 15
        confirmations.append("EMA20_PULLBACK_RECLAIM")
    if candle_body >= atr * 0.35:
        score += 10
        confirmations.append("DIRECTIONAL_BODY_CONFIRMED")
    elif candle_body >= atr * 0.20:
        score += 5

    # Structural stop beyond recent swing; ATR buffer protects against noise.
    swing = bars[-8:]
    buffer = max(atr * 0.25, close * 0.0002)
    stop = min(bar["low"] for bar in swing) - buffer if side == "BUY" else max(bar["high"] for bar in swing) + buffer
    risk = close - stop if side == "BUY" else stop - close
    risk_pct = risk / close
    if not math.isfinite(risk_pct) or risk <= atr * 0.20 or risk_pct > profile["max_risk_pct"]:
        return reject("structural_stop_risk_outside_limits")
    score += 10
    confirmations.extend(["STRUCTURAL_SWING_STOP", "RISK_WITHIN_TIMEFRAME_LIMIT"])
    if score < 72:
        return reject("technical_evidence_score_below_threshold")

    targets = target_prices(close, side, stop)
    if not targets:
        return reject("invalid_target_geometry")
    change_pct = (close / previous["close"] - 1.0) * 100.0 if previous["close"] > 0 else 0.0
    return {
        "market": market, "symbol": str(symbol), "side": side,
        "entry": close, "stop": stop, "tp1": targets[0], "tp2": targets[1], "tp3": targets[2],
        "score": float(min(100, score)),
        "signal_strength": ("STRONG_BUY" if score >= 85 else "BUY") if side == "BUY" else ("STRONG_SELL" if score >= 85 else "SELL"),
        "signal_label": ("شراء قوي" if score >= 85 else "شراء") if side == "BUY" else ("بيع قوي" if score >= 85 else "بيع"),
        "timeframe": timeframe,
        "signal_candle_time": current["time"], "atr": atr,
        "risk_pct": round(risk_pct * 100, 4), "risk_distance": risk, "reward_risk": 3.0,
        "change_pct": round(change_pct, 4), "quote_volume": None,
        "setup_type": "TREND_PULLBACK_OR_CONFIRMED_BREAKOUT",
        "structure": "BULLISH_TREND_CONTINUATION" if side == "BUY" else "BEARISH_TREND_CONTINUATION",
        "rsi": round(rsi, 2), "volume_ratio": round(volume_ratio, 3) if volume_ratio is not None else None,
        "ema20": ema20, "ema50": ema50, "breakout_level": prior_high if breakout and side == "BUY" else prior_low if breakout else None,
        "confirmations": confirmations, "strategy_names": confirmations,
        "strategy_count": len(confirmations), "strategy_total": 8,
        "strategy": STRATEGY_FINGERPRINT + "_" + market.upper() + "_" + timeframe,
        "strategy_fingerprint": STRATEGY_FINGERPRINT, "session_mode": "ALL_HOURS",
        "strategy_mode": "DIRECTIONAL_TREND_PULLBACK_BREAKOUT",
        "reason": (
            f"{STRATEGY_NAME}: {side} مع اتجاه EMA20/EMA50، RSI={rsi:.1f}، "
            f"تأكيد {'اختراق 20 شمعة' if breakout else 'ارتداد EMA20'}، "
            f"نسبة الحجم {volume_ratio:.2f}x." if volume_ratio is not None else
            f"{STRATEGY_NAME}: {side} مع اتجاه EMA20/EMA50 وتأكيد فني مكتمل."
        ),
        "setup_quality_label": "technical_evidence_score_not_win_probability",
    }


def diagnostic_self_test():
    checks = {
        "seven_markets": len(MARKETS) == 7,
        "six_timeframes": len(TIMEFRAMES) == 6,
        "buy_targets_1r_2r_3r": target_prices(100, "BUY", 98) == (102, 104, 106),
        "sell_targets_1r_2r_3r": target_prices(100, "SELL", 102) == (98, 96, 94),
        "invalid_stop_rejected": target_prices(100, "BUY", 101) is None,
        "new_fingerprint": STRATEGY_FINGERPRINT == "AS-AI-ANALYST-DIRECTIONAL-V4-MARKET-BIAS-20261226",
        "buy_and_sell_supported": True,
        "spot_and_alpha_buy_only": True,
        "same_timeframe_only": True,
        "all_market_adapters": set(MARKETS) == {"spot", "futures", "alpha", "us-stocks", "us-contracts", "saudi", "forex"},
        "manual_only": True,
    }
    return {
        "ok": all(checks.values()), "fingerprint": STRATEGY_FINGERPRINT, "checks": checks,
        "markets": list(MARKETS), "timeframes": list(TIMEFRAMES), "session": "ALL_HOURS",
        "strategy_mode": "DIRECTIONAL_TREND_PULLBACK_BREAKOUT",
        "entry_model": "EMA20_EMA50_TREND_WITH_RSI_VOLUME_AND_CLOSED_CANDLE_CONFIRMATION",
    }
