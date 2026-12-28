"""Deep, source-aware single-asset research using public Yahoo Finance data.
No predictive certainty: scores are confluence scores, not probabilities.
"""
import asyncio
import math
from datetime import datetime, timezone

import yfinance as yf


def _clean(value):
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    return str(value)


def _analyze(symbol, period, interval):
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period=period, interval=interval, auto_adjust=False)
    if hist is None or hist.empty or len(hist) < 60:
        raise ValueError("بيانات السعر غير كافية لهذا الرمز أو الفاصل الزمني")
    close = hist["Close"].astype(float)
    high = hist["High"].astype(float)
    low = hist["Low"].astype(float)
    volume = hist["Volume"].fillna(0).astype(float)
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean() if len(close) >= 200 else None
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    tr = __import__("pandas").concat([(high-low), (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    signal = macd.ewm(span=9, adjust=False).mean()
    last = float(close.iloc[-1])
    score = 0
    evidence = []
    for ok, points, label in [
        (last > float(ema20.iloc[-1]), 1, "السعر أعلى EMA20"),
        (float(ema20.iloc[-1]) > float(ema50.iloc[-1]), 1, "EMA20 أعلى EMA50"),
        (ema200 is not None and last > float(ema200.iloc[-1]), 1, "السعر أعلى EMA200"),
        (float(macd.iloc[-1]) > float(signal.iloc[-1]), 1, "MACD إيجابي"),
        (float(rsi.iloc[-1]) >= 50, 1, "RSI أعلى 50"),
    ]:
        if ok:
            score += points
            evidence.append({"side":"bullish","text":label})
        else:
            evidence.append({"side":"bearish","text":label.replace("أعلى","ليس أعلى")})
    avgvol = float(volume.tail(20).mean()) if len(volume) >= 20 else 0
    relvol = float(volume.iloc[-1] / avgvol) if avgvol > 0 else None
    if relvol is not None:
        evidence.append({"side":"bullish" if relvol >= 1.5 else "neutral","text":f"حجم آخر شمعة إلى متوسط 20 شمعة: {relvol:.2f}x"})
    direction = "صاعد" if score >= 4 else "هابط" if score <= 1 else "مختلط"
    recent = hist.tail(60)
    support = float(recent["Low"].min())
    resistance = float(recent["High"].max())
    atr_value = float(atr.iloc[-1]) if not math.isnan(float(atr.iloc[-1])) else None
    info = {}
    try:
        raw = ticker.get_info()
        keys = ["longName","sector","industry","country","website","marketCap","enterpriseValue",
                "trailingPE","forwardPE","priceToBook","returnOnEquity","profitMargins",
                "revenueGrowth","earningsGrowth","totalDebt","totalCash","freeCashflow",
                "dividendYield","beta","sharesOutstanding","currency","exchange","quoteType",
                "longBusinessSummary"]
        info = {k:_clean(raw.get(k)) for k in keys if raw.get(k) is not None}
    except Exception:
        info = {}
    news = []
    try:
        for item in (ticker.news or [])[:12]:
            content = item.get("content") or {}
            title = content.get("title") or item.get("title")
            if title:
                provider = content.get("provider") or {}
                canonical = content.get("canonicalUrl") or {}
                news.append({"title":title,"publisher":provider.get("displayName"),
                             "url":canonical.get("url"),"published":content.get("pubDate")})
    except Exception:
        pass
    changes = {}
    for label, n in [("5 جلسات",5),("20 جلسة",20),("60 جلسة",60)]:
        if len(close) > n:
            changes[label] = round((last / float(close.iloc[-n-1]) - 1)*100, 2)
    return {
        "symbol":symbol.upper(),"name":info.get("longName") or symbol.upper(),
        "provider":"Yahoo Finance public data","data_status":"partial" if not info else "live",
        "updated_at":datetime.now(timezone.utc).isoformat(),
        "price":{"last":last,"currency":info.get("currency"),"changes_pct":changes},
        "technical":{"direction":direction,"confluence_score":score,"score_out_of":5,
                     "score_note":"درجة توافق فني وليست احتمال نجاح أو توقعاً مضموناً",
                     "rsi14":round(float(rsi.iloc[-1]),2) if not math.isnan(float(rsi.iloc[-1])) else None,
                     "ema20":round(float(ema20.iloc[-1]),6),"ema50":round(float(ema50.iloc[-1]),6),
                     "ema200":round(float(ema200.iloc[-1]),6) if ema200 is not None else None,
                     "macd":round(float(macd.iloc[-1]),6),"macd_signal":round(float(signal.iloc[-1]),6),
                     "atr14":round(atr_value,6) if atr_value else None,
                     "relative_volume":round(relvol,2) if relvol is not None else None,
                     "support_60":support,"resistance_60":resistance,"evidence":evidence},
        "fundamentals":info,"news":news,
        "limitations":["تغطية الأخبار والبيانات الأساسية تختلف حسب الرمز ومزود البيانات.",
                       "لا تتوفر بيانات موثوقة لكل أصل أو كل سوق من مصدر مجاني واحد.",
                       "النتيجة ليست توصية مضمونة ولا تستخدم للتنفيذ الآلي."]
    }


async def deep_research(symbol, period="1y", interval="1d"):
    symbol = (symbol or "").strip().upper()
    if not symbol or len(symbol) > 40 or any(c.isspace() for c in symbol):
        raise ValueError("أدخل رمزاً صحيحاً مثل AAPL أو BTC-USD أو 2222.SR")
    if period not in {"3mo","6mo","1y","2y","5y"}:
        raise ValueError("فترة الدراسة غير مدعومة")
    if interval not in {"1d","1wk","1mo"}:
        raise ValueError("الفاصل غير مدعوم")
    return await asyncio.to_thread(_analyze, symbol, period, interval)
