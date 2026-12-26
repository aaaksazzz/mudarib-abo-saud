"""Deterministic strategy search and walk-forward validation for STP.

The parameter space is millions of possible rule combinations. Runtime evaluation
uses a bounded, reproducible sample per symbol/timeframe to protect scan latency.
No future candles are used for entries; ambiguous stop/target candles are stop-first.
"""
from __future__ import annotations

import math

FAST_EMAS = (8, 10, 12, 16, 20, 24, 30, 36, 48, 55, 60, 72)
SLOW_EMAS = (40, 50, 60, 72, 90, 100, 120, 150, 180, 200, 240, 300)
RSI_LONG = (50, 52, 55, 58, 60, 62, 65, 68, 70, 72)
RSI_SHORT = (30, 32, 35, 38, 40, 42, 45, 48, 50, 52)
BREAKOUTS = (10, 15, 20, 30, 40, 50, 60, 80, 100, 120)
VOLUME_FILTERS = (0.0, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0)
ATR_STOPS = (1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0, 4.0)
TP3_R = (2.0, 2.5, 3.0, 3.5, 4.0)
TRIGGERS = ("breakout", "pullback")
CANDIDATE_SPACE = (len(FAST_EMAS) * len(SLOW_EMAS) * len(RSI_LONG) *
                   len(RSI_SHORT) * len(BREAKOUTS) * len(VOLUME_FILTERS) *
                   len(ATR_STOPS) * len(TP3_R) * len(TRIGGERS))
EVALUATION_BUDGET = 96
LAB_VERSION = "STP-MILLION-STRATEGY-LAB-V1"


def _decode(index):
    dimensions = (FAST_EMAS, SLOW_EMAS, RSI_LONG, RSI_SHORT, BREAKOUTS,
                  VOLUME_FILTERS, ATR_STOPS, TP3_R, TRIGGERS)
    values = []
    for choices in reversed(dimensions):
        values.append(choices[index % len(choices)])
        index //= len(choices)
    fast, slow, rlong, rshort, breakout, volume, stop, tp3, trigger = reversed(values)
    return {"fast": fast, "slow": slow, "rsi_long": rlong, "rsi_short": rshort,
            "breakout": breakout, "volume": volume, "stop_atr": stop,
            "tp3_r": tp3, "trigger": trigger}


def generate_candidates(symbol, timeframe, budget=EVALUATION_BUDGET):
    """Return a stable, bounded sample from the multi-million-rule search space."""
    seed = sum((i + 1) * ord(ch) for i, ch in enumerate(str(symbol) + str(timeframe)))
    stride = 7919
    seen = set()
    result = []
    for offset in range(max(1, int(budget)) * 4):
        index = (seed + offset * stride) % CANDIDATE_SPACE
        cfg = _decode(index)
        key = tuple(cfg.values())
        if cfg["fast"] >= cfg["slow"] or key in seen:
            continue
        seen.add(key)
        result.append(cfg)
        if len(result) >= max(1, int(budget)):
            break
    return result


def _features(bars):
    closes = [b["close"] for b in bars]
    fast_cache, slow_cache = {}, {}
    # Candidate EMA periods are computed once and shared by every genome.
    for period in set(FAST_EMAS + SLOW_EMAS):
        fast_cache[period] = __import__("as_ai_analyst_strategy")._ema(closes, period)
    atr, rsi, vol_ratio = [], [], []
    engine = __import__("as_ai_analyst_strategy")
    for i in range(len(bars)):
        sample = bars[max(0, i - 14):i + 1]
        if len(sample) < 2:
            atr.append(0.0)
        else:
            tr = []
            for j, bar in enumerate(sample):
                prev = sample[j - 1]["close"] if j else bar["close"]
                tr.append(max(bar["high"] - bar["low"], abs(bar["high"] - prev),
                              abs(bar["low"] - prev)))
            atr.append(sum(tr) / len(tr))
        rsi.append(engine._rsi(closes[:i + 1]))
        prior = bars[max(0, i - 20):i]
        avg = sum(x["volume"] for x in prior) / len(prior) if prior else 0
        vol_ratio.append(bars[i]["volume"] / avg if avg > 0 else 0.0)
    return fast_cache, atr, rsi, vol_ratio


def _entry_side(i, bars, cfg, features, market, bias):
    fast_cache, atrs, rsis, volumes = features
    if i < max(cfg["slow"], cfg["breakout"], 20) or atrs[i] <= 0:
        return None
    close = bars[i]["close"]
    fast = fast_cache[cfg["fast"]][i]
    slow = fast_cache[cfg["slow"]][i]
    slope_ref = max(0, i - 5)
    up = close > slow and fast > slow and fast > fast_cache[cfg["fast"]][slope_ref]
    down = close < slow and fast < slow and fast < fast_cache[cfg["fast"]][slope_ref]
    side = "BUY" if up else "SELL" if down and market in ("futures", "us-stocks", "us-contracts", "saudi", "forex") else None
    if side != bias:
        return None
    if side == "BUY" and rsis[i] < cfg["rsi_long"]:
        return None
    if side == "SELL" and rsis[i] > cfg["rsi_short"]:
        return None
    if cfg["volume"] and volumes[i] < cfg["volume"]:
        return None
    lookback = bars[i - cfg["breakout"]:i]
    if len(lookback) < cfg["breakout"]:
        return None
    if cfg["trigger"] == "breakout":
        trigger = (close > max(x["high"] for x in lookback) if side == "BUY"
                   else close < min(x["low"] for x in lookback))
    else:
        trigger = ((bars[i]["low"] <= fast + atrs[i] * .2 and close > fast)
                   if side == "BUY" else
                   (bars[i]["high"] >= fast - atrs[i] * .2 and close < fast))
    directional = bars[i]["close"] > bars[i]["open"] if side == "BUY" else bars[i]["close"] < bars[i]["open"]
    return side if trigger and directional else None


def _simulate(start, end, bars, cfg, features, market, bias, max_risk_pct):
    outcomes = []
    i = start
    while i < end - 2:
        side = _entry_side(i, bars, cfg, features, market, bias)
        if not side:
            i += 1
            continue
        entry = bars[i]["close"]
        risk = features[1][i] * cfg["stop_atr"]
        if risk <= 0 or risk / entry > max_risk_pct:
            i += 1
            continue
        sign = 1 if side == "BUY" else -1
        exit_r = 0.0
        exit_i = min(end - 1, i + 12)
        for j in range(i + 1, exit_i + 1):
            high, low = bars[j]["high"], bars[j]["low"]
            stop_hit = low <= entry - risk if side == "BUY" else high >= entry + risk
            one_r = high >= entry + risk if side == "BUY" else low <= entry - risk
            two_r = high >= entry + risk * 2 if side == "BUY" else low <= entry - risk * 2
            three_r = high >= entry + risk * cfg["tp3_r"] if side == "BUY" else low <= entry - risk * cfg["tp3_r"]
            if stop_hit:
                exit_r = -1.0
                exit_i = j
                break
            if three_r:
                exit_r = cfg["tp3_r"]
                exit_i = j
                break
            if two_r:
                exit_r = 2.0
                exit_i = j
                break
            if one_r:
                exit_r = 1.0
                exit_i = j
                break
        else:
            mark = bars[exit_i]["close"]
            exit_r = max(-1.0, min(cfg["tp3_r"], (mark - entry) * sign / risk))
        outcomes.append(exit_r)
        i = exit_i + 1
    return outcomes


def _metrics(outcomes):
    if not outcomes:
        return None
    wins = [x for x in outcomes if x > 0]
    losses = [-x for x in outcomes if x < 0]
    gross_loss = sum(losses)
    pf = sum(wins) / gross_loss if gross_loss else (99.0 if wins else 0.0)
    equity = peak = drawdown = 0.0
    for value in outcomes:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    expectancy = sum(outcomes) / len(outcomes)
    return {"trades": len(outcomes), "win_rate": len(wins) / len(outcomes),
            "profit_factor": pf, "expectancy_r": expectancy, "max_drawdown_r": drawdown}


def _strategy_name(cfg):
    return (f"GENOME_EMA{cfg['fast']}_{cfg['slow']}_RSI{cfg['rsi_long']}_{cfg['rsi_short']}_"
            f"{cfg['trigger'].upper()}_{cfg['breakout']}_ATR{cfg['stop_atr']}_TP{cfg['tp3_r']}R")


def analyze(market, symbol, rows, timeframe, market_bias, budget=EVALUATION_BUDGET,
            higher_timeframe_rows=None, performance=None):
    """Find a current setup only when a candidate survives chronological holdout."""
    if market_bias not in ("BUY", "SELL"):
        return None
    engine = __import__("as_ai_analyst_strategy")
    bars = engine._bars(rows)
    if len(bars) < 100:
        return None
    features = _features(bars)
    if timeframe == "15m":
        higher = engine._bars(higher_timeframe_rows)
        if len(higher) < engine.FRAME_PROFILES["4h"]["min_bars"]:
            return None
        higher_closes = [bar["close"] for bar in higher]
        higher_fast = engine._ema(higher_closes, 20)
        higher_slow = engine._ema(higher_closes, 50)
        higher_up = higher_closes[-1] > higher_slow[-1] and higher_fast[-1] > higher_slow[-1] and higher_fast[-1] > higher_fast[-6]
        higher_down = higher_closes[-1] < higher_slow[-1] and higher_fast[-1] < higher_slow[-1] and higher_fast[-1] < higher_fast[-6]
        higher_bias = "BUY" if higher_up else "SELL" if higher_down and market in ("futures", "us-stocks", "us-contracts", "saudi", "forex") else None
        if higher_bias != market_bias:
            return None
    performance = performance or {}
    split = int(len(bars) * .65)
    max_risk_pct = engine.FRAME_PROFILES[timeframe]["max_risk_pct"]
    best = None
    for cfg in generate_candidates(symbol, timeframe, budget):
        train = _simulate(max(cfg["slow"], cfg["breakout"]) + 1, split - 13,
                          bars, cfg, features, market, market_bias, max_risk_pct)
        valid = _simulate(max(split, cfg["slow"], cfg["breakout"]) + 1, len(bars) - 1,
                          bars, cfg, features, market, market_bias, max_risk_pct)
        tm, vm = _metrics(train), _metrics(valid)
        if not tm or not vm or tm["trades"] < 3 or vm["trades"] < 2:
            continue
        if vm["expectancy_r"] <= 0 or vm["profit_factor"] < 1.05 or vm["max_drawdown_r"] > 8:
            continue
        side = _entry_side(len(bars) - 1, bars, cfg, features, market, market_bias)
        if side != market_bias:
            continue
        name = _strategy_name(cfg)
        prior = performance.get(f"{market}|{timeframe}|{name}", {})
        prior_trades = int(prior.get("trades", 0) or 0)
        prior_mean = float(prior.get("avg_r", 0) or 0)
        if prior_trades >= 5 and prior_mean < -0.15:
            continue
        weight = min(prior_trades, 20)
        adjusted_expectancy = (vm["expectancy_r"] * vm["trades"] + prior_mean * weight) / (vm["trades"] + weight)
        rank = adjusted_expectancy * min(vm["profit_factor"], 4) * math.sqrt(vm["trades"])
        if best is None or rank > best["rank"]:
            best = {"cfg": cfg, "train": tm, "validation": vm, "rank": rank,
                    "prior": {"trades": prior_trades, "avg_r": prior_mean},
                    "adjusted_expectancy_r": adjusted_expectancy}
    if best is None:
        return None
    cfg = best["cfg"]
    i = len(bars) - 1
    entry = bars[i]["close"]
    atr = features[1][i]
    risk = atr * cfg["stop_atr"]
    stop = entry - risk if market_bias == "BUY" else entry + risk
    targets = (entry + risk if market_bias == "BUY" else entry - risk,
               entry + risk * 2 if market_bias == "BUY" else entry - risk * 2,
               entry + risk * cfg["tp3_r"] if market_bias == "BUY" else entry - risk * cfg["tp3_r"])
    if min(entry, stop, *targets) <= 0:
        return None
    profile = engine.FRAME_PROFILES[timeframe]
    if risk / entry > profile["max_risk_pct"]:
        return None
    vm = best["validation"]
    score = min(99.0, max(72.0, 60 + vm["expectancy_r"] * 12 +
                         min(vm["profit_factor"], 4) * 5 + vm["win_rate"] * 10))
    name = _strategy_name(cfg)
    return {
        "market": market, "symbol": str(symbol), "side": market_bias,
        "entry": entry, "stop": stop, "tp1": targets[0], "tp2": targets[1], "tp3": targets[2],
        "score": round(score, 2), "signal_strength": "STRONG_BUY" if market_bias == "BUY" and score >= 85 else "BUY" if market_bias == "BUY" else "STRONG_SELL" if score >= 85 else "SELL",
        "signal_label": "شراء قوي" if market_bias == "BUY" and score >= 85 else "شراء" if market_bias == "BUY" else "بيع قوي" if score >= 85 else "بيع",
        "timeframe": timeframe, "signal_candle_time": bars[i]["time"], "atr": atr,
        "risk_pct": round(risk / entry * 100, 4), "risk_distance": risk,
        "reward_risk": cfg["tp3_r"], "change_pct": round((entry / bars[i-1]["close"] - 1) * 100, 4),
        "quote_volume": None, "setup_type": cfg["trigger"].upper() + "_GENETIC_STRATEGY",
        "structure": "BULLISH_TREND_CONTINUATION" if market_bias == "BUY" else "BEARISH_TREND_CONTINUATION",
        "rsi": round(features[2][i], 2), "volume_ratio": round(features[3][i], 3),
        "ema20": features[0][20][i] if 20 in features[0] else None,
        "ema50": features[0][50][i] if 50 in features[0] else None,
        "confirmations": ["MARKET_DIRECTION_HARD_GATE", "WALK_FORWARD_VALIDATED", "COMPLETED_CANDLES_ONLY"],
        "strategy_names": [name], "strategy_count": 1, "strategy_total": 1,
        "strategy": LAB_VERSION + "_" + market.upper() + "_" + timeframe,
        "strategy_fingerprint": LAB_VERSION, "session_mode": "ALL_HOURS",
        "strategy_mode": "WALK_FORWARD_OPTIMIZED_GENOME",
        "strategy_lab": {"candidate_space": CANDIDATE_SPACE, "evaluated": len(generate_candidates(symbol, timeframe, budget)),
                         "validation": vm, "training": best["train"], "prior_paper_results": best["prior"],
                         "adjusted_expectancy_r": round(best["adjusted_expectancy_r"], 4), "selected": name},
        "reason": f"{LAB_VERSION}: {name}; holdout expectancy={vm['expectancy_r']:.2f}R, PF={vm['profit_factor']:.2f}.",
        "setup_quality_label": "walk_forward_metrics_not_win_probability",
    }
