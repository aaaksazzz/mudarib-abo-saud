"""Market-wide study stage. It does not create trade recommendations."""
import asyncio
import math
from datetime import datetime, timezone

from .market_data import ticker_snapshot
from .scanner import _candles
from .signals import analyze
from .universe import MARKETS, TIMEFRAMES, eligible_market_rows


def _direction(result):
    if result.get("status") != "candidate":
        return "NEUTRAL"
    return result.get("direction", "NEUTRAL")


async def study_market(market):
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
    up_pct = round(bullish / total * 100, 1) if total else 0
    down_pct = round(bearish / total * 100, 1) if total else 0
    neutral_pct = round(neutral / total * 100, 1) if total else 0
    average_change = round(sum(change for _, change in valid) / total, 3) if total else None
    if total < 5:
        bias = "UNAVAILABLE"
    elif up_pct - down_pct >= 8:
        bias = "BUY"
    elif down_pct - up_pct >= 8:
        bias = "SELL"
    else:
        bias = "NEUTRAL"

    leaders = sorted(valid, key=lambda item: item[1], reverse=True)[:5]
    laggards = sorted(valid, key=lambda item: item[1])[:5]
    sample = sorted((row for row, _ in valid), key=lambda row: float(row.get("quote_volume") or 0), reverse=True)[:10]
    timeframes = ("15m", "1h", "4h", "1d", "1w")
    timeframe_rows = []
    semaphore = asyncio.Semaphore(6)

    async def inspect(row, timeframe):
        async with semaphore:
            try:
                candles = await _candles(market, row["symbol"], timeframe)
                if len(candles) < 60:
                    return None
                result = analyze(candles)
                return {"symbol": row["symbol"], "direction": _direction(result),
                        "status": result.get("status"), "confidence": result.get("confidence", 0)}
            except Exception:
                return None

    for timeframe in timeframes:
        outcomes = await asyncio.gather(*(inspect(row, timeframe) for row in sample))
        outcomes = [item for item in outcomes if item]
        up = sum(item["direction"] == "BUY" for item in outcomes)
        down = sum(item["direction"] == "SELL" for item in outcomes)
        flat = len(outcomes) - up - down
        timeframe_rows.append({
            "timeframe": timeframe, "analyzed": len(outcomes),
            "bullish": up, "bearish": down, "neutral": flat,
            "direction": "BUY" if up > down and up >= max(3, math.ceil(len(outcomes) * .5))
                         else "SELL" if down > up and down >= max(3, math.ceil(len(outcomes) * .5))
                         else "NEUTRAL" if outcomes else "UNAVAILABLE",
        })

    return {
        "market": market, "provider": provider, "data_status": provider_status if total else "unavailable",
        "market_direction": bias, "universe_size": total,
        "breadth": {"bullish": bullish, "bearish": bearish, "neutral": neutral,
                    "bullish_pct": up_pct, "bearish_pct": down_pct, "neutral_pct": neutral_pct,
                    "average_change_pct": average_change},
        "timeframe_study": timeframe_rows,
        "leaders": [{"symbol": row["symbol"], "change_pct": round(change, 3)}
                    for row, change in leaders],
        "laggards": [{"symbol": row["symbol"], "change_pct": round(change, 3)}
                     for row, change in laggards],
        "technical_sample": len(sample),
        "study_scope": "دراسة اتجاه واتساع السوق مع عينة فنية من أعلى الأدوات سيولة؛ ليست تغطية كاملة لكل شمعة لكل رمز.",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "message": "اكتملت الدراسة؛ يمكن الآن البحث عن فرصة متوافقة معها." if total else "بيانات السوق غير متاحة، لذلك لا يمكن اعتماد دراسة أو البحث عن صفقة.",
    }
