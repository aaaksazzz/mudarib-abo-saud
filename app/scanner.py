"""Independent multi-market scanner using public market data and technical confirmation."""
import asyncio
import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .market_data import ticker_snapshot, history, binance_klines
from .signals import analyze
from .universe import MARKETS, TIMEFRAMES, eligible_market_rows

DB_PATH = Path(os.getenv("STP_SCANNER_DB", "./data/market_scanner.sqlite3"))
_DB_LOCK = asyncio.Lock()
_SCAN_LOCKS = {}
_SCAN_LOCKS_GUARD = asyncio.Lock()
_CRYPTO_BATCH_SIZE = 100
_SCANNER_VERSION = 7


def market_bias(rows, threshold_pct=8.0, minimum_count=5):
    """Return BUY/SELL only when daily market breadth has a decisive lead."""
    valid = []
    for row in rows:
        try:
            value = float(row.get("change_pct"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            valid.append(value)
    if len(valid) < minimum_count:
        return "UNAVAILABLE"
    bullish = sum(value > 0 for value in valid)
    bearish = sum(value < 0 for value in valid)
    up_pct = bullish / len(valid) * 100
    down_pct = bearish / len(valid) * 100
    if up_pct > down_pct:
        return "BUY"
    if down_pct > up_pct:
        return "SELL"
    average = sum(valid) / len(valid)
    if average > 0:
        return "BUY"
    if average < 0:
        return "SELL"
    return "TIE"


def _filter_signals_by_bias(signals, bias):
    """Never publish trades against a decisive market-wide direction."""
    if bias not in ("BUY", "SELL"):
        return []
    return [item for item in signals if (item.get("result") or {}).get("direction") == bias]


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("""CREATE TABLE IF NOT EXISTS scan_cache (
        market TEXT NOT NULL, timeframe TEXT NOT NULL, scanned_at REAL NOT NULL,
        interval_hours INTEGER NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(market, timeframe)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS scan_cursor (
        market TEXT PRIMARY KEY, next_offset INTEGER NOT NULL DEFAULT 0
    )""")
    con.commit()
    return con


def _read_cache(market, timeframe, interval_hours):
    con = _connect()
    row = con.execute(
        "SELECT scanned_at, interval_hours, payload FROM scan_cache WHERE market=? AND timeframe=?",
        (market, timeframe),
    ).fetchone()
    con.close()
    if not row:
        return None
    scanned_at, saved_interval, payload = row
    if saved_interval != interval_hours or datetime.now(timezone.utc).timestamp() >= scanned_at + interval_hours * 3600:
        return None
    try:
        result = json.loads(payload)
    except (TypeError, json.JSONDecodeError):
        con = _connect()
        con.execute("DELETE FROM scan_cache WHERE market=? AND timeframe=?", (market, timeframe))
        con.commit()
        con.close()
        return None
    if result.get("scanner_version") != _SCANNER_VERSION:
        return None
    result["cached"] = True
    result["next_scan_at"] = datetime.fromtimestamp(scanned_at + interval_hours * 3600, timezone.utc).isoformat()
    return result


async def _save_cache(market, timeframe, interval_hours, payload, next_offset=None):
    async with _DB_LOCK:
        con = _connect()
        now = datetime.now(timezone.utc).timestamp()
        con.execute(
            "INSERT INTO scan_cache(market,timeframe,scanned_at,interval_hours,payload) VALUES(?,?,?,?,?) "
            "ON CONFLICT(market,timeframe) DO UPDATE SET scanned_at=excluded.scanned_at,"
            "interval_hours=excluded.interval_hours,payload=excluded.payload",
            (market, timeframe, now, interval_hours, json.dumps(payload, ensure_ascii=False)),
        )
        if next_offset is not None:
            con.execute(
                "INSERT INTO scan_cursor(market,next_offset) VALUES(?,?) "
                "ON CONFLICT(market) DO UPDATE SET next_offset=excluded.next_offset",
                (market, next_offset),
            )
        con.commit()
        con.close()


def _cursor(market):
    con = _connect()
    row = con.execute("SELECT next_offset FROM scan_cursor WHERE market=?", (market,)).fetchone()
    con.close()
    return int(row[0]) if row else 0


def _closed_candles(candles, timeframe):
    """Drop the currently forming candle so signals use completed bars only."""
    if not candles:
        return candles
    stamp = datetime.fromtimestamp(int(candles[-1]["time"]), timezone.utc)
    if timeframe == "1M":
        end = (stamp.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        seconds = {"15m": 900, "1h": 3600, "4h": 14400,
                   "1d": 86400, "1w": 604800}.get(timeframe)
        if not seconds:
            return candles
        end = stamp + timedelta(seconds=seconds)
    return candles[:-1] if end > datetime.now(timezone.utc) else candles


async def _candles(market, symbol, timeframe):
    if market in ("crypto_spot", "crypto_futures"):
        candles = await binance_klines(
            symbol, timeframe, futures=(market == "crypto_futures"), limit=300
        )
        return _closed_candles(candles, timeframe)
    candles = await asyncio.to_thread(history, symbol, timeframe)
    return _closed_candles(candles, timeframe)


def _higher_timeframe(timeframe):
    return {
        "15m": "4h", "1h": "4h", "4h": "1d",
        "1d": "1w", "1w": "1M", "1M": None,
    }.get(timeframe, "4h")


async def _analyze_symbol(market, symbol, timeframe, semaphore):
    async with semaphore:
        try:
            candles = await _candles(market, symbol, timeframe)
            if len(candles) < 60:
                return None, "insufficient_candles"
            result = analyze(candles)
            if result.get("status") != "candidate":
                return None, "technical_filter"

            higher = _higher_timeframe(timeframe)
            if higher:
                higher_candles = await _candles(market, symbol, higher)
                if len(higher_candles) < 60:
                    return None, "higher_timeframe_unavailable"
                higher_result = analyze(higher_candles)
                if higher_result.get("status") != "candidate" or higher_result.get("direction") != result.get("direction"):
                    return None, "higher_timeframe_conflict"

            now = datetime.now(timezone.utc).isoformat()
            return {
                "symbol": symbol,
                "published_at": now,
                "result": {
                    **result,
                    "timeframe": timeframe,
                    "higher_timeframe": higher or "لا يوجد فاصل أعلى متاح",
                    "completion_source": "independent_technical_scan",
                    "source": "public_market_data",
                },
            }, None
        except Exception as exc:
            return None, type(exc).__name__


async def _scan_market(market, interval_hours=24, timeframe="1h", limit=40, study_bias=None):
    if market not in MARKETS:
        raise ValueError("Unknown market")
    if interval_hours not in (12, 24):
        raise ValueError("interval_hours must be 12 or 24")
    if timeframe not in TIMEFRAMES:
        raise ValueError("Unsupported timeframe")
    limit = max(1, min(int(limit), 100))

    if study_bias not in (None, "BUY", "SELL", "NEUTRAL", "TIE", "UNAVAILABLE"):
        raise ValueError("Unsupported study bias")
    if study_bias in ("NEUTRAL", "TIE", "UNAVAILABLE"):
        return {
            "market": market, "timeframe": timeframe, "market_bias": study_bias,
            "strategy_bias": study_bias, "strategy_mode": "NORMAL",
            "data_status": "study_not_decisive", "signals": [], "count": 0,
            "scanned": 0, "scanned_symbols": [], "cached": False,
            "message": "دراسة السوق لم تحدد اتجاهاً واضحاً؛ تم إيقاف البحث عن الصفقات.",
        }
    cached = _read_cache(market, timeframe, interval_hours) if study_bias is None else None
    if cached:
        return cached

    if market == "options":
        return {
            "market": market, "timeframe": timeframe, "data_status": "not_connected",
            "signals": [], "count": 0, "scanned": 0, "scanned_symbols": [],
            "cached": False, "interval_hours": interval_hours,
            "message": "بيانات الأوبشن غير متصلة؛ لم يتم إنشاء توصيات تقديرية.",
        }

    rows, provider, data_status = await ticker_snapshot(market)
    if not rows:
        return {
            "market": market, "timeframe": timeframe, "provider": provider,
            "data_status": "unavailable", "signals": [], "count": 0, "scanned": 0,
            "scanned_symbols": [], "cached": False, "interval_hours": interval_hours,
            "message": "مزود الأسعار لم يُرجع أدوات قابلة للفحص. تحقق من توفر البيانات.",
        }

    provider_universe_size = len(rows)
    rows = eligible_market_rows(market, rows)
    bias = study_bias if study_bias is not None else market_bias(rows)
    rows = sorted(rows, key=lambda row: float(row.get("quote_volume") or 0), reverse=True)
    minimum_turnover = 1_000_000 if market in ("crypto_spot", "crypto_futures", "us_stocks", "saudi") else None
    if not rows:
        return {
            "market": market, "timeframe": timeframe, "provider": provider,
            "data_status": "unavailable", "signals": [], "count": 0, "scanned": 0,
            "universe_size": 0, "provider_universe_size": provider_universe_size,
            "market_bias": "UNAVAILABLE", "scanned_symbols": [],
            "cached": False, "interval_hours": interval_hours,
            "message": "لا توجد أدوات مؤهلة بعد تطبيق شروط السيولة والبيانات.",
        }

    offset = _cursor(market) % len(rows)
    rotated = rows[offset:] + rows[:offset]
    selected = rotated[:min(limit, _CRYPTO_BATCH_SIZE)]
    next_offset = (offset + len(selected)) % len(rows)

    semaphore = asyncio.Semaphore(8)
    outcomes = await asyncio.gather(*[
        _analyze_symbol(market, row["symbol"], timeframe, semaphore) for row in selected
    ])
    signals = [item for item, error in outcomes if item]
    # Opportunity direction must agree with the market-wide study.
    strategy_bias = bias
    signals = _filter_signals_by_bias(signals, strategy_bias)
    # Publish only the single strongest confirmed opportunity for this study.
    signals = sorted(signals, key=lambda item: (
        float((item.get("result") or {}).get("confidence") or 0),
        float((item.get("result") or {}).get("risk_reward") or 0)
    ), reverse=True)[:1]
    errors = {}
    for item, error in outcomes:
        if error:
            errors[error] = errors.get(error, 0) + 1

    now = datetime.now(timezone.utc)
    payload = {
        "market": market,
        "timeframe": timeframe,
        "scanner_version": _SCANNER_VERSION,
        "market_bias": bias,
        "strategy_bias": strategy_bias,
        "strategy_mode": "NORMAL",
        "provider": provider,
        "provider_status": data_status,
        "data_status": ("available" if signals else "partial" if errors or data_status == "partial" else "scanned_no_candidates"),
        "signals": signals,
        "count": len(signals),
        "scanned": len(selected),
        "universe_size": len(rows),
        "provider_universe_size": provider_universe_size,
        "minimum_turnover": minimum_turnover,
        "scanned_symbols": [row["symbol"] for row in selected],
        "cached": False,
        "interval_hours": interval_hours,
        "freshness_window_hours": 24,
        "analysis_errors": errors,
        "message": (
            f"اكتمل فحص {len(selected)} أداة من أصل {len(rows)} مؤهلة وظهرت {len(signals)} فرصة متوافقة مع اتجاه السوق {bias}."
            if signals else
            "بيانات الاتجاه غير كافية؛ لا يمكن اختيار جهة تداول موثوقة."
            if bias not in ("BUY", "SELL") else
            f"اكتمل فحص {len(selected)} أداة من أصل {len(rows)} مؤهلة؛ لا توجد فرصة اجتازت شروط الاتجاه والمخاطرة."
            if selected else
            "لم توجد أدوات تجاوزت حد السيولة المحدد أو لم تتوفر رموز مدعومة من المزود."
        ),
        "updated_at": now.isoformat(),
        "next_scan_at": (now + timedelta(hours=interval_hours)).isoformat(),
    }
    if study_bias is None:
        await _save_cache(market, timeframe, interval_hours, payload, next_offset)
    return payload


async def scan_market(market, interval_hours=24, timeframe="1h", limit=40, study_bias=None):
    """Serialize identical market/timeframe scans and reuse the first result."""
    if study_bias is not None:
        return await _scan_market(market, interval_hours, timeframe, limit, study_bias)
    key = (market, timeframe)
    async with _SCAN_LOCKS_GUARD:
        lock = _SCAN_LOCKS.setdefault(key, asyncio.Lock())
    async with lock:
        return await _scan_market(market, interval_hours, timeframe, limit)
