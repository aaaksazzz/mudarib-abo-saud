"""Evidence-led market study: breadth, multi-timeframe context and benchmark leaders."""
import asyncio
import math
import time
from datetime import datetime, timezone

from .market_data import ticker_snapshot
from .scanner import _candles
from .signals import analyze
from .universe import MARKETS, eligible_market_rows

TIMEFRAMES = ("15m", "1h", "4h", "1d", "1w")
CRYPTO_BENCHMARKS = ("BTCUSDT", "ETHUSDT", "XRPUSDT")
_STUDY_CACHE = {}
_STUDY_LOCKS = {}
_STUDY_TTL = 60


def _direction(result):
    return result.get("direction", "NEUTRAL") if result.get("status") == "candidate" else "NEUTRAL"


def _pct(value):
    return round(value, 1) if value is not None and math.isfinite(value) else None


def _bias_from_breadth(up_pct, down_pct, total, average_change=None):
    """Choose the larger side; average return breaks an exact breadth tie."""
    if total < 5:
        return "UNAVAILABLE"
    if down_pct > up_pct:
        return "SELL"
    if up_pct > down_pct:
        return "BUY"
    if average_change is not None and math.isfinite(average_change):
        if average_change < 0:
            return "SELL"
        if average_change > 0:
            return "BUY"
    return "TIE"


def _timeframe_bias(up, down, total):
    if total < 4:
        return "UNAVAILABLE"
    if down > up:
        return "SELL"
    if up > down:
        return "BUY"
    return "TIE"


async def _technical_direction(market, symbol, timeframe, semaphore):
    async with semaphore:
        try:
            candles = await _candles(market, symbol, timeframe)
            if len(candles) < 60:
                return None
            result = analyze(candles)
            return {
                "symbol": symbol, "timeframe": timeframe,
                "direction": _direction(result),
                "status": result.get("status"),
                "confidence": result.get("confidence", 0),
                "price": candles[-1]["close"],
            }
        except Exception:
            return None


def _asset_story(asset, reports):
    by_tf = {x["timeframe"]: x for x in reports}
    short = [by_tf[t]["direction"] for t in ("15m", "1h") if t in by_tf]
    higher = [by_tf[t]["direction"] for t in ("4h", "1d", "1w") if t in by_tf]
    short_up = short.count("BUY") >= 1 and short.count("BUY") > short.count("SELL")
    higher_down = higher.count("SELL") >= 2
    higher_up = higher.count("BUY") >= 2
    if higher_down and short_up:
        state, narrative = "BOUNCE_IN_DOWNTREND", "ارتداد صاعد قصير داخل اتجاه أعلى هابط؛ لا يُعامل كانعكاس مؤكد."
    elif higher_up and short.count("SELL") > short.count("BUY"):
        state, narrative = "PULLBACK_IN_UPTREND", "تصحيح هابط قصير داخل اتجاه أعلى صاعد؛ لا يُعامل كانعكاس مؤكد."
    elif higher_down:
        state, narrative = "DOWNTREND", "الاتجاه الهابط ظاهر على الأطر الأعلى."
    elif higher_up:
        state, narrative = "UPTREND", "الاتجاه الصاعد ظاهر على الأطر الأعلى."
    elif short_up:
        state, narrative = "SHORT_TERM_BULLISH", "زخم صاعد قصير، والاتجاه الأعلى لم يتأكد بعد."
    elif short.count("SELL") > short.count("BUY"):
        state, narrative = "SHORT_TERM_BEARISH", "زخم هابط قصير، والاتجاه الأعلى لم يتأكد بعد."
    else:
        state, narrative = "MIXED", "الإشارات متباينة؛ لا يوجد اتجاه فني واضح."
    return {"symbol": asset, "state": state, "narrative": narrative, "timeframes": reports}


async def _study_market_uncached(market):
    if market not in MARKETS:
        raise ValueError("Unknown market")
    rows, provider, provider_status = await ticker_snapshot(market)
    rows = eligible_market_rows(market, rows)
    valid = []
    for row in rows:
        try:
            change = float(row.get("change_pct"))
            if math.isfinite(change):
                valid.append((row, change))
        except (TypeError, ValueError):
            continue

    total = len(valid)
    bullish = sum(change > 0 for _, change in valid)
    bearish = sum(change < 0 for _, change in valid)
    neutral = total - bullish - bearish
    up_pct = _pct(bullish / total * 100) if total else 0
    down_pct = _pct(bearish / total * 100) if total else 0
    neutral_pct = _pct(neutral / total * 100) if total else 0
    average_change = _pct(sum(change for _, change in valid) / total) if total else None
    breadth_bias = _bias_from_breadth(up_pct, down_pct, total, average_change)

    related_market = None
    if market in ("crypto_futures", "crypto_spot"):
        companion = "crypto_spot" if market == "crypto_futures" else "crypto_futures"
        companion_rows, companion_provider, companion_status = await ticker_snapshot(companion)
        companion_rows = eligible_market_rows(companion, companion_rows)
        companion_total = len(companion_rows)
        companion_up = sum(float(x.get("change_pct") or 0) > 0 for x in companion_rows)
        companion_down = sum(float(x.get("change_pct") or 0) < 0 for x in companion_rows)
        companion_flat = companion_total - companion_up - companion_down
        related_market = {
            "market": companion, "provider": companion_provider, "data_status": companion_status,
            "universe_size": companion_total,
            "bullish_pct": _pct(companion_up / companion_total * 100) if companion_total else None,
            "bearish_pct": _pct(companion_down / companion_total * 100) if companion_total else None,
            "neutral_pct": _pct(companion_flat / companion_total * 100) if companion_total else None,
            "direction": _bias_from_breadth(
                _pct(companion_up / companion_total * 100) if companion_total else 0,
                _pct(companion_down / companion_total * 100) if companion_total else 0,
                companion_total),
        }

    leaders = sorted(valid, key=lambda item: item[1], reverse=True)[:5]
    laggards = sorted(valid, key=lambda item: item[1])[:5]
    liquid = sorted((row for row, _ in valid),
                    key=lambda row: float(row.get("quote_volume") or 0), reverse=True)
    sample = liquid[:12]
    semaphore = asyncio.Semaphore(8)

    timeframe_rows = []
    for timeframe in TIMEFRAMES:
        outcomes = await asyncio.gather(*(
            _technical_direction(market, row["symbol"], timeframe, semaphore) for row in sample
        ))
        outcomes = [x for x in outcomes if x]
        up = sum(x["direction"] == "BUY" for x in outcomes)
        down = sum(x["direction"] == "SELL" for x in outcomes)
        flat = len(outcomes) - up - down
        timeframe_rows.append({
            "timeframe": timeframe, "analyzed": len(outcomes),
            "bullish": up, "bearish": down, "neutral": flat,
            "bullish_pct": _pct(up / len(outcomes) * 100) if outcomes else None,
            "bearish_pct": _pct(down / len(outcomes) * 100) if outcomes else None,
            "direction": _timeframe_bias(up, down, len(outcomes)),
        })

    higher = [x for x in timeframe_rows if x["timeframe"] in ("4h", "1d", "1w")
              and x["direction"] in ("BUY", "SELL")]
    higher_buy = sum(x["direction"] == "BUY" for x in higher)
    higher_sell = sum(x["direction"] == "SELL" for x in higher)
    technical_bias = ("SELL" if higher_sell > higher_buy else
                      "BUY" if higher_buy > higher_sell else
                      "TIE" if higher else "UNAVAILABLE")
    all_valid_tf = [x for x in timeframe_rows if x["direction"] in ("BUY", "SELL")]
    all_buy = sum(x["direction"] == "BUY" for x in all_valid_tf)
    all_sell = sum(x["direction"] == "SELL" for x in all_valid_tf)
    all_tf_bias = ("SELL" if all_sell > all_buy else
                   "BUY" if all_buy > all_sell else "TIE" if all_valid_tf else "UNAVAILABLE")

    # Full-universe breadth is primary; all timeframe votes break exact ties.
    if breadth_bias in ("BUY", "SELL"):
        bias = breadth_bias
        conviction = "HIGH" if technical_bias == bias else "MODERATE"
    elif all_tf_bias in ("BUY", "SELL"):
        bias, conviction = all_tf_bias, "LOW"
    else:
        bias, conviction = "UNAVAILABLE", "LOW"

    benchmark_assets = []
    if market in ("crypto_futures", "crypto_spot"):
        benchmark_rows = await asyncio.gather(*(
            _technical_direction(market, symbol, timeframe, semaphore)
            for symbol in CRYPTO_BENCHMARKS for timeframe in ("1h", "4h", "1d")
        ))
        for symbol in CRYPTO_BENCHMARKS:
            reports = [x for x in benchmark_rows if x and x["symbol"] == symbol]
            ticker = next((change for row, change in valid if row["symbol"] == symbol), None)
            story = _asset_story(symbol, reports)
            story["change_24h_pct"] = _pct(ticker)
            benchmark_assets.append(story)

    short_up = any(x["direction"] == "BUY" for x in timeframe_rows if x["timeframe"] in ("15m", "1h"))
    higher_down = sum(x["direction"] == "SELL" for x in timeframe_rows if x["timeframe"] in ("4h", "1d", "1w")) >= 2
    if bias == "SELL" and short_up and higher_down:
        phase = "BEARISH_WITH_BULLISH_BOUNCES"
        phase_text = "السوق هابط إجمالاً، مع ارتدادات صاعدة قصيرة. ننتظر انتهاء الارتداد وتأكيد استئناف الهبوط قبل الشورت."
    elif bias == "BUY" and higher_down:
        phase = "BULLISH_WITH_BEARISH_PULLBACKS"
        phase_text = "السوق صاعد إجمالاً، مع تصحيحات هابطة قصيرة. ننتظر انتهاء التصحيح وتأكيد استئناف الصعود."
    elif bias == "SELL":
        phase, phase_text = "BEARISH", "السوق يميل للهبوط؛ نبحث عن فرص بيع بعد تأكيد فني، لا أثناء ارتداد غير مكتمل."
    elif bias == "BUY":
        phase, phase_text = "BULLISH", "السوق يميل للصعود؛ نبحث عن فرص شراء بعد تأكيد فني، لا أثناء تصحيح غير مكتمل."
    else:
        phase, phase_text = "DIRECTION_UNAVAILABLE", "تعذرت المفاضلة بسبب نقص بيانات الاتجاه؛ لا يتم اختلاق اتجاه أو صفقة."

    return {
        "market": market, "provider": provider,
        "data_status": provider_status if total else "unavailable",
        "market_direction": bias, "breadth_direction": breadth_bias,
        "technical_direction": technical_bias, "timeframe_majority": all_tf_bias, "conviction": conviction,
        "market_phase": phase, "market_summary": phase_text, "related_market": related_market,
        "universe_size": total,
        "breadth": {"bullish": bullish, "bearish": bearish, "neutral": neutral,
                    "bullish_pct": up_pct, "bearish_pct": down_pct,
                    "neutral_pct": neutral_pct, "average_change_pct": average_change},
        "timeframe_study": timeframe_rows,
        "benchmarks": benchmark_assets,
        "leaders": [{"symbol": row["symbol"], "change_pct": round(change, 3)}
                    for row, change in leaders],
        "laggards": [{"symbol": row["symbol"], "change_pct": round(change, 3)}
                     for row, change in laggards],
        "technical_sample": len(sample),
        "study_scope": "الانتشار اليومي محسوب لكل الأدوات المؤهلة من المزود؛ الدراسة الفنية متعددة الفواصل لعينة أعلى 12 أداة سيولة، مع BTC وETH وXRP في أسواق الكريبتو.",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "message": phase_text if total else "بيانات السوق غير متاحة؛ لم يتم اعتماد اتجاه أو صفقة.",
    }


async def study_market(market):
    """Cache a completed study briefly so the subsequent hunt uses the same evidence."""
    if market not in MARKETS:
        raise ValueError("Unknown market")
    now = time.monotonic()
    cached = _STUDY_CACHE.get(market)
    if cached and now - cached[0] < _STUDY_TTL:
        return cached[1]
    lock = _STUDY_LOCKS.setdefault(market, asyncio.Lock())
    async with lock:
        now = time.monotonic()
        cached = _STUDY_CACHE.get(market)
        if cached and now - cached[0] < _STUDY_TTL:
            return cached[1]
        result = await _study_market_uncached(market)
        _STUDY_CACHE[market] = (time.monotonic(), result)
        return result
