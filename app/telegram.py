"""Telegram-only trade-signal ingestion with a per-market 12/24-hour server-side scan gate."""
import os, re, json, sqlite3, asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("STP_SCAN_DB", "./data/telegram_scans.sqlite3"))
_LOCKS = {}
_DB_LOCK = asyncio.Lock()

def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.execute("""CREATE TABLE IF NOT EXISTS market_scans (
        market TEXT PRIMARY KEY, scanned_at REAL NOT NULL, interval_hours INTEGER NOT NULL,
        payload TEXT NOT NULL
    )""")
    con.commit()
    return con

def telegram_status():
    ready = bool(os.getenv("TELEGRAM_API_ID") and os.getenv("TELEGRAM_API_HASH") and os.getenv("TELEGRAM_SESSION"))
    channels = [x.strip() for x in os.getenv("TELEGRAM_CHANNELS","").split(",") if x.strip()]
    return {"connected": ready and bool(channels), "configured": ready, "channels": channels,
            "source":"Telegram only",
            "message":"جاهز لجلب توصيات القنوات" if ready and channels else
            "يلزم إعداد TELEGRAM_API_ID وTELEGRAM_API_HASH وTELEGRAM_SESSION وTELEGRAM_CHANNELS في متغيرات الخدمة"}

def _market_match(market, text, symbol):
    t = text.upper()
    s = (symbol or "").upper()
    if market in ("crypto_spot", "crypto_futures"):
        crypto = bool(re.search(r"(USDT|USDC|BTC|ETH|BINANCE|CRYPTO|كريبتو|عملات رقمية)", s+" "+t))
        futures = bool(re.search(r"(FUTURES|PERP|PERPETUAL|LEVERAGE|\b[0-9]{1,3}X\b|فيوتشر|عقود|رافعة)", t+" "+s))
        spot = bool(re.search(r"(SPOT|فوري)", t))
        return crypto and (futures if market == "crypto_futures" else (spot or not futures))
    if market == "us_stocks":
        return bool(re.search(r"(NASDAQ|NYSE|STOCK|SHARES|EQUITY|أسهم أمريكية|السهم الأمريكي)", t) or re.fullmatch(r"[A-Z]{1,5}", s))
    if market == "saudi":
        return bool(re.search(r"(TADAWUL|SAUDI|السوق السعودي|تاسي|تداول السعودية|\b\d{4}\b)", t+" "+s))
    if market == "us_futures":
        return bool(re.search(r"(CME|COMEX|NYMEX|ES1!?|NQ1!?|YM1!?|RTY1!?|CL1!?|GC1!?|SI1!?|US FUTURES|عقود أمريكية)", t+" "+s))
    if market == "forex_metals":
        return bool(re.search(r"(FOREX|FX|XAU|XAG|GOLD|SILVER|EURUSD|GBPUSD|USDJPY|AUDUSD|فوركس|ذهب|فضة)", t+" "+s))
    if market == "options":
        return bool(re.search(r"(CALL|PUT|OPTION|OPTIONS|عقد أوبشن|أوبشن)", t))
    return False

def _extract(text, channel, msg_id, sent_at):
    clean = text.replace(",", "")
    sym = re.search(r"(?:\$|\b(?:SYMBOL|TICKER|الرمز|السهم)\s*[:=]?\s*)([A-Z0-9!]{2,15}(?:[/_-][A-Z0-9]{2,8})?)", clean, re.I)
    if not sym:
        sym = re.search(r"\b([A-Z]{2,8}(?:USDT|USDC|USD|PERP))\b", clean)
    symbol = sym.group(1).upper() if sym else ""
    upper = clean.upper()
    if re.search(r"\b(SELL|SHORT)\b|بيع|هبوط|شورت", upper, re.I): direction = "SELL"
    elif re.search(r"\b(BUY|LONG)\b|شراء|صعود|لونغ", upper, re.I): direction = "BUY"
    else: return None
    def price(patterns):
        for pattern in patterns:
            m = re.search(pattern, clean, re.I|re.M)
            if m:
                try: return float(m.group(1))
                except (ValueError, TypeError): pass
        return None
    entry = price([r"(?:ENTRY|ENTER|دخول|منطقة الدخول)\s*[:=@-]?\s*([0-9]+(?:\.[0-9]+)?)",
                   r"(?:BUY|SELL|LONG|SHORT)\s*(?:ZONE|AREA)?\s*[:=@-]\s*([0-9]+(?:\.[0-9]+)?)"])
    stop = price([r"(?:STOP(?:\s*LOSS)?|SL|وقف(?:\s*الخسارة)?)\s*[:=@-]?\s*([0-9]+(?:\.[0-9]+)?)"])
    targets = []
    for n in (1,2,3):
        v = price([r"(?:TP\s*"+str(n)+r"|TARGET\s*"+str(n)+r"|الهدف\s*"+str(n)+r")\s*[:=@-]?\s*([0-9]+(?:\.[0-9]+)?)"])
        if v is not None: targets.append(v)
    if entry is None or stop is None or not targets or not symbol: return None
    tf = re.search(r"\b(15M|30M|1H|2H|4H|1D|1W|1M)\b", upper)
    return {"symbol":symbol,"result":{"status":"candidate","direction":direction,"entry":entry,"stop":stop,
            "targets":targets,"timeframe":tf.group(1).lower() if tf else "غير محدد"},
            "source_channel":channel,"message_id":msg_id,"published_at":sent_at.isoformat()}

async def scan_telegram_market(market, interval_hours):
    lock = _LOCKS.setdefault(market, asyncio.Lock())
    async with lock:
        now = datetime.now(timezone.utc).timestamp()
        con = _db()
        row = con.execute("SELECT scanned_at, payload FROM market_scans WHERE market=?", (market,)).fetchone()
        con.close()
        if row and now - row[0] < interval_hours * 3600:
            payload = json.loads(row[1])
            payload.update({"cached":True,"interval_hours":interval_hours,
                            "next_scan_at":datetime.fromtimestamp(row[0]+interval_hours*3600,timezone.utc).isoformat()})
            return payload
        status = telegram_status()
        if not status["connected"]:
            return {"market":market,"source":"Telegram","data_status":"not_configured","signals":[],"count":0,
                    "scanned":0,"cached":False,"interval_hours":interval_hours,"channels":status["channels"],"message":status["message"]}
        try:
            from telethon import TelegramClient
            from telethon.sessions import StringSession
        except ImportError as exc: raise RuntimeError("حزمة Telethon غير مثبتة؛ أعد نشر المتطلبات") from exc
        client = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION"]), int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"])
        signals, scanned, seen = [], 0, set()
        mention_stats = {}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=interval_hours)
        try:
            await client.connect()
            if not await client.is_user_authorized(): raise RuntimeError("جلسة تيليجرام غير مصادق عليها؛ حدّث TELEGRAM_SESSION")
            for channel in status["channels"]:
                try:
                    entity = await client.get_entity(channel)
                    async for msg in client.iter_messages(entity, limit=500):
                        if not msg.date: continue
                        sent_at = msg.date.replace(tzinfo=timezone.utc) if msg.date.tzinfo is None else msg.date.astimezone(timezone.utc)
                        if sent_at < cutoff: break
                        if not msg.message: continue
                        scanned += 1
                        text = msg.message
                        # Count every ticker mention, including discussion posts without a complete trade setup.
                        candidates = set(re.findall(r"(?<![A-Z0-9])\\$?([A-Z]{2,12}(?:USDT|USDC|PERP)?)(?![A-Z0-9])", text.upper()))
                        candidates.update(re.findall(r"(?<!\\d)(\\d{4})(?!\\d)", text))
                        for ticker in candidates:
                            if not _market_match(market, text, ticker):
                                continue
                            stat = mention_stats.setdefault(ticker, {"mention_count":0,"channels":set(),"views":0,"forwards":0,"replies":0,"last_mentioned":sent_at.isoformat()})
                            stat["mention_count"] += 1
                            stat["channels"].add(channel)
                            stat["views"] += int(getattr(msg,"views",0) or 0)
                            stat["forwards"] += int(getattr(msg,"forwards",0) or 0)
                            stat["replies"] += int(getattr(msg,"replies",0) or 0)
                            if sent_at.isoformat() > stat["last_mentioned"]:
                                stat["last_mentioned"] = sent_at.isoformat()
                        item = _extract(text, channel, msg.id, sent_at)
                        if item and _market_match(market, text, item["symbol"]):
                            key=(channel,msg.id)
                            if key not in seen: seen.add(key); signals.append(item)
                except Exception: continue
        finally: await client.disconnect()
        for ticker, stat in mention_stats.items():
            stat["channel_count"] = len(stat["channels"])
            stat["channels"] = sorted(stat["channels"])
            stat["popularity_score"] = round(stat["mention_count"]*10 + stat["channel_count"]*5 +
                                               stat["views"]*0.001 + stat["forwards"]*0.5 + stat["replies"]*0.25, 2)
        for signal in signals:
            stats = mention_stats.get(signal["symbol"], {})
            signal["popularity"] = stats or {"mention_count":1,"channel_count":1,"channels":[signal["source_channel"]],"views":0,"forwards":0,"replies":0,"popularity_score":10}
        signals.sort(key=lambda x:(x["popularity"].get("popularity_score",0),x["popularity"].get("mention_count",0),x["published_at"]),reverse=True)
        trending = sorted(
            [{"symbol":ticker,**stat} for ticker,stat in mention_stats.items()],
            key=lambda x:(x["popularity_score"],x["mention_count"],x["channel_count"]),reverse=True
        )[:100]
        payload={"market":market,"source":"Telegram","provider":"Telegram channels only","data_status":"available",
                 "scanned":scanned,"count":len(signals),"signals":signals[:100],"trending":trending,"cached":False,"interval_hours":interval_hours,
                 "channels":status["channels"],"ranking":"telegram_mentions_channels_engagement",
                 "message":"تم ترتيب الرموز حسب كثافة ذكرها في قنوات تيليجرام" if trending else
                 "لم نعثر على رموز متداولة في رسائل تيليجرام خلال الفترة المحددة"}
        con=_db()
        con.execute("INSERT INTO market_scans(market,scanned_at,interval_hours,payload) VALUES(?,?,?,?) "
                    "ON CONFLICT(market) DO UPDATE SET scanned_at=excluded.scanned_at, interval_hours=excluded.interval_hours, payload=excluded.payload",
                    (market,now,interval_hours,json.dumps(payload,ensure_ascii=False)))
        con.commit(); con.close()
        payload["next_scan_at"]=datetime.fromtimestamp(now+interval_hours*3600,timezone.utc).isoformat()
        return payload
