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
    return {"connected": ready, "configured": ready, "channels": channels,
            "source":"external_market_sources",
            "message":"مصدر الرسائل جاهز للفحص" if ready else
            "يلزم إعداد بيانات الاتصال بمصدر الرسائل في إعدادات الخدمة"}

def _market_match(market, text, symbol):
    t = text.upper()
    s = (symbol or "").upper()
    if market in ("crypto_spot", "crypto_futures"):
        crypto = bool(re.search(r"(USDT|USDC|BTC|ETH|BINANCE|CRYPTO|كريبتو|عملات رقمية)", s+" "+t))
        futures = bool(re.search(r"(FUTURES|PERP|PERPETUAL|LEVERAGE|\b[0-9]{1,3}X\b|فيوتشر|عقود|رافعة|\bLONG\b|\bSHORT\b|لونغ|شورت)", t+" "+s))
        spot = bool(re.search(r"(SPOT|فوري)", t))
        return crypto and (futures if market == "crypto_futures" else (spot or not futures))
    if market == "us_stocks":
        return bool(re.search(r"(NASDAQ|NYSE|STOCK|SHARES|EQUITY|أسهم أمريكية|السهم الأمريكي)", t) or re.fullmatch(r"[A-Z]{1,5}", s))
    if market == "saudi":
        return bool(re.search(r"(TADAWUL|SAUDI|السوق السعودي|تاسي|تداول السعودية|\b\d{4}\b)", t+" "+s))
    if market == "us_futures":
        return bool(re.search(r"(CME|COMEX|NYMEX|\b(?:ES|NQ|YM|RTY|CL|GC|SI)\b|ES1!?|NQ1!?|YM1!?|RTY1!?|CL1!?|GC1!?|SI1!?|US FUTURES|عقود أمريكية)", t+" "+s))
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
    if not sym:
        # Saudi Tadawul symbols are four-digit numeric tickers.
        sym = re.search(r"(?:\b(?:SYMBOL|TICKER|الرمز|السهم)\s*[:=]?\s*)(\d{4})\b", clean, re.I)
    if not sym and re.search(r"(?:تاسي|تداول السعودية|السوق السعودي|TADAWUL|SAUDI)", clean, re.I):
        sym = re.search(r"\b(\d{4})\b", clean)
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
    # Accept common unnumbered target labels without fabricating missing targets.
    if not targets:
        v = price([r"(?:TP|TAKE\s*PROFIT|TARGET|الهدف)\s*[:=@-]?\s*([0-9]+(?:\.[0-9]+)?)"])
        if v is not None: targets.append(v)
    if not symbol: return None
    tf = re.search(r"\b(15M|30M|1H|2H|4H|1D|1W|1M)\b", upper)
    return {"symbol":symbol,"result":{"status":"source_idea","direction":direction,"entry":entry,"stop":stop,
            "targets":targets,"timeframe":tf.group(1).lower() if tf else "4h"},
            "source_channel":channel,"message_id":msg_id,"published_at":sent_at.isoformat(),
            "source_completeness":int(entry is not None)+int(stop is not None)+len(targets)}


async def _complete_from_technical(market, signal):
    """Use technical analysis only to complete missing levels from a Telegram idea."""
    result = signal.get("result") or {}
    missing = result.get("entry") is None or result.get("stop") is None or len(result.get("targets") or []) < 3
    if not missing:
        result["completion_source"] = "telegram"
        return signal
    try:
        from .market_data import binance_klines, history
        from .signals import analyze
        symbol = signal["symbol"]
        timeframe = result.get("timeframe") or "4h"
        if timeframe not in ("15m","1h","4h","1d","1w","1M"):
            timeframe = "4h"
        if market in ("crypto_spot","crypto_futures"):
            pair = symbol if symbol.endswith(("USDT","USDC")) else symbol + "USDT"
            candles = await binance_klines(pair, timeframe, futures=(market=="crypto_futures"), limit=300)
        else:
            yahoo_symbol = symbol
            if market == "saudi" and not yahoo_symbol.endswith(".SR"):
                yahoo_symbol += ".SR"
            elif market == "forex_metals" and yahoo_symbol in ("XAUUSD","XAGUSD"):
                yahoo_symbol += "=X"
            elif market == "forex_metals" and len(yahoo_symbol)==6 and yahoo_symbol.isalpha():
                yahoo_symbol += "=X"
            elif market == "us_futures":
                yahoo_symbol = {"ES1!":"ES=F","NQ1!":"NQ=F","YM1!":"YM=F",
                    "RTY1!":"RTY=F","GC1!":"GC=F","SI1!":"SI=F",
                    "CL1!":"CL=F"}.get(yahoo_symbol, yahoo_symbol)
            candles = await asyncio.to_thread(history, yahoo_symbol, timeframe)
        technical = analyze(candles)
        if technical.get("status") != "candidate" or technical.get("direction") != result.get("direction"):
            result["completion_status"] = "not_confirmed_by_technical_data"
            signal["result"] = result
            return signal
        for field in ("entry","stop"):
            if result.get(field) is None:
                result[field] = technical[field]
        existing_targets = [float(x) for x in (result.get("targets") or [])]
        if len(existing_targets) < 3:
            entry, stop = float(result["entry"]), float(result["stop"])
            risk = abs(entry-stop)
            sign = 1 if result.get("direction") == "BUY" else -1
            generated = [round(entry + sign*risk*multiple, 8) for multiple in (1.5,2.5,3.5)]
            for target in generated:
                if len(existing_targets) >= 3:
                    break
                if all(abs(target-current) > max(abs(entry)*1e-8, 1e-10) for current in existing_targets):
                    existing_targets.append(target)
            result["targets"] = sorted(existing_targets, reverse=(result.get("direction") == "SELL"))
        result["completion_source"] = "telegram_plus_technical"
        result["technical_method"] = technical.get("method")
        result["timeframe"] = timeframe
        signal["result"] = result
        return signal
    except Exception as exc:
        result["completion_status"] = "technical_data_unavailable"
        result["completion_error"] = type(exc).__name__
        signal["result"] = result
        return signal

def _fresh_signal(signal, now_utc=None, max_age_hours=24):
    """Reject expired, future-dated, or structurally invalid trade ideas."""
    now_utc = now_utc or datetime.now(timezone.utc)
    try:
        published = datetime.fromisoformat(str(signal.get("published_at", "")).replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        else:
            published = published.astimezone(timezone.utc)
        age = now_utc - published
        if age < timedelta(minutes=-5) or age > timedelta(hours=max_age_hours):
            return False
        result = signal.get("result") or {}
        entry, stop = float(result["entry"]), float(result["stop"])
        targets = [float(x) for x in result.get("targets", [])]
        direction = str(result.get("direction", "")).upper()
        if not targets or entry <= 0 or stop <= 0:
            return False
        if direction == "BUY":
            return stop < entry and all(x > entry for x in targets) and targets == sorted(targets)
        if direction == "SELL":
            return stop > entry and all(x < entry for x in targets) and targets == sorted(targets, reverse=True)
        return False
    except (TypeError, ValueError, KeyError):
        return False


def _fresh_trending(items, now_utc=None, max_age_hours=24):
    now_utc = now_utc or datetime.now(timezone.utc)
    fresh = []
    for item in items or []:
        try:
            seen = datetime.fromisoformat(str(item.get("last_mentioned", "")).replace("Z", "+00:00"))
            if seen.tzinfo is None:
                seen = seen.replace(tzinfo=timezone.utc)
            if timedelta(minutes=-5) <= now_utc - seen.astimezone(timezone.utc) <= timedelta(hours=max_age_hours):
                fresh.append(item)
        except (TypeError, ValueError):
            continue
    return fresh

def _global_search_terms(market):
    return {
        "crypto_spot":["USDT","SPOT","شراء"], "crypto_futures":["USDT","LONG","SHORT"],
        "us_stocks":["$","BUY","ENTRY"], "saudi":["تاسي","تداول السعودية","شراء"],
        "us_futures":["NQ","ES","YM","RTY"], "forex_metals":["XAUUSD","XAGUSD","EURUSD","GBPUSD"],
        "options":["CALL","PUT","STRIKE"]
    }.get(market, ["BUY","SELL"])


def _message_peer_label(msg, chats_by_id):
    peer = getattr(msg, "peer_id", None)
    peer_id = getattr(peer, "channel_id", None) or getattr(peer, "chat_id", None)
    chat = chats_by_id.get(peer_id)
    if chat:
        return getattr(chat, "username", None) or getattr(chat, "title", None) or "public"
    return "public"


async def scan_telegram_market(market, interval_hours):
    lock = _LOCKS.setdefault(market, asyncio.Lock())
    async with lock:
        now = datetime.now(timezone.utc).timestamp()
        con = _db()
        row = con.execute("SELECT scanned_at, payload FROM market_scans WHERE market=?", (market,)).fetchone()
        con.close()
        if row and now - row[0] < interval_hours * 3600:
            payload = json.loads(row[1])
            now_utc = datetime.now(timezone.utc)
            payload["signals"] = [s for s in payload.get("signals", []) if _fresh_signal(s, now_utc, 24)]
            payload["trending"] = _fresh_trending(payload.get("trending", []), now_utc, 24)
            payload["count"] = len(payload["signals"])
            payload.update({"cached":True,"interval_hours":interval_hours,
                "freshness_window_hours":24,
                "next_scan_at":datetime.fromtimestamp(row[0]+interval_hours*3600,timezone.utc).isoformat()})
            # Persist the pruned cache so expired ideas cannot reappear on a later request.
            con = _db()
            con.execute("UPDATE market_scans SET payload=? WHERE market=?",
                (json.dumps(payload,ensure_ascii=False), market))
            con.commit(); con.close()
            return payload
        status = telegram_status()
        if not status["connected"]:
            return {"market":market,"data_status":"not_configured","signals":[],"count":0,"scanned":0,
                "cached":False,"interval_hours":interval_hours,
                "message":"يلزم تفعيل الاتصال بمصدر الرسائل في إعدادات الخدمة"}
        try:
            from telethon import TelegramClient, functions, types
            from telethon.sessions import StringSession
        except ImportError as exc:
            raise RuntimeError("حزمة Telethon غير مثبتة؛ أعد نشر المتطلبات") from exc
        client = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION"]),
            int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"])
        signals, scanned, seen, mention_stats, errors = [], 0, set(), {}, []
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        search_terms = _global_search_terms(market)
        search_meta = {"scope":"configured_channels_plus_global_public_posts","queries":search_terms,"skipped_paid_queries":0}
        channel_scan = {"configured": len(status["channels"]), "scanned_channels": 0,
                        "messages": 0, "errors": []}
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise RuntimeError("جلسة مصدر الرسائل غير مفعلة؛ راجع إعدادات الاتصال")

            # Scan explicitly configured Telegram channels first, independently
            # of Telegram's global-post search quota.
            for channel_ref in status["channels"]:
                try:
                    entity = await client.get_entity(channel_ref)
                    channel_label = (getattr(entity, "username", None)
                                     or getattr(entity, "title", None) or channel_ref)
                    channel_scan["scanned_channels"] += 1
                    async for msg in client.iter_messages(entity, limit=1000):
                        sent_at = getattr(msg, "date", None)
                        if not sent_at:
                            continue
                        sent_at = (sent_at.replace(tzinfo=timezone.utc) if sent_at.tzinfo is None
                                   else sent_at.astimezone(timezone.utc))
                        if sent_at < cutoff:
                            break
                        text_body = getattr(msg, "message", None) or ""
                        if not text_body:
                            continue
                        key = (str(getattr(msg, "peer_id", channel_ref)), getattr(msg, "id", None))
                        if key in seen:
                            continue
                        seen.add(key)
                        scanned += 1
                        channel_scan["messages"] += 1
                        candidates = set(re.findall(r"(?<![A-Z0-9])\$?([A-Z]{2,12}(?:USDT|USDC|PERP)?)(?![A-Z0-9])", text_body.upper()))
                        candidates.update(re.findall(r"(?<!\d)(\d{4})(?!\d)", text_body))
                        for ticker in candidates:
                            if not _market_match(market, text_body, ticker):
                                continue
                            stat = mention_stats.setdefault(ticker, {
                                "mention_count": 0, "channels": set(), "views": 0,
                                "forwards": 0, "replies": 0, "last_mentioned": sent_at.isoformat()})
                            stat["mention_count"] += 1
                            stat["channels"].add(channel_label)
                            stat["views"] += int(getattr(msg, "views", 0) or 0)
                            stat["forwards"] += int(getattr(msg, "forwards", 0) or 0)
                            stat["replies"] += int(getattr(getattr(msg, "replies", None), "replies", 0) or 0)
                            stat["last_mentioned"] = max(stat["last_mentioned"], sent_at.isoformat())
                        item = _extract(text_body, channel_label, getattr(msg, "id", None), sent_at)
                        if item and _market_match(market, text_body, item["symbol"]):
                            signals.append(item)
                except Exception as exc:
                    channel_scan["errors"].append(str(channel_ref) + ": " + type(exc).__name__ + ": " + str(exc)[:120])

            for term in search_terms:
                try:
                    flood = await client(functions.channels.CheckSearchPostsFloodRequest(query=term))
                    if not bool(getattr(flood,"query_is_free",False)) and int(getattr(flood,"remains",0) or 0) <= 0:
                        # No Stars are spent automatically. Fall back to global search
                        # across chats/channels already accessible to the signed-in account.
                        search_meta["skipped_paid_queries"] += 1
                        search_meta.setdefault("joined_search_fallbacks", 0)
                        async for msg in client.iter_messages(None, search=term, limit=300):
                            sent_at = getattr(msg, "date", None)
                            if not sent_at: continue
                            sent_at = sent_at.replace(tzinfo=timezone.utc) if sent_at.tzinfo is None else sent_at.astimezone(timezone.utc)
                            if sent_at < cutoff: break
                            text_body = getattr(msg, "message", None) or ""
                            if not text_body: continue
                            try:
                                chat = await msg.get_chat()
                                label = getattr(chat, "username", None) or getattr(chat, "title", None) or "joined"
                            except Exception:
                                label = "joined"
                            key = (str(getattr(msg, "peer_id", "")), getattr(msg, "id", None))
                            if key in seen: continue
                            seen.add(key); scanned += 1
                            search_meta["joined_search_fallbacks"] += 1
                            candidates = set(re.findall(r"(?<![A-Z0-9])\$?([A-Z]{2,12}(?:USDT|USDC|PERP)?)(?![A-Z0-9])", text_body.upper()))
                            candidates.update(re.findall(r"(?<!\d)(\d{4})(?!\d)", text_body))
                            for ticker in candidates:
                                if not _market_match(market, text_body, ticker): continue
                                stat = mention_stats.setdefault(ticker, {"mention_count":0,"channels":set(),"views":0,"forwards":0,"replies":0,"last_mentioned":sent_at.isoformat()})
                                stat["mention_count"] += 1; stat["channels"].add(label)
                                stat["views"] += int(getattr(msg,"views",0) or 0)
                                stat["forwards"] += int(getattr(msg,"forwards",0) or 0)
                                stat["replies"] += int(getattr(getattr(msg,"replies",None),"replies",0) or 0)
                                stat["last_mentioned"] = max(stat["last_mentioned"], sent_at.isoformat())
                            item = _extract(text_body, label, getattr(msg,"id",None), sent_at)
                            if item and _market_match(market, text_body, item["symbol"]):
                                item["source_channel"] = label; signals.append(item)
                        continue
                    offset_rate, offset_id = 0, 0
                    offset_peer = types.InputPeerEmpty()
                    while True:
                        page = await client(functions.channels.SearchPostsRequest(
                            query=term,offset_rate=offset_rate,offset_peer=offset_peer,offset_id=offset_id,limit=100))
                        messages = list(getattr(page,"messages",[]) or [])
                        if not messages: break
                        chats = {getattr(c,"id",None):c for c in (getattr(page,"chats",[]) or [])}
                        old_page = False
                        for msg in messages:
                            sent_at = getattr(msg,"date",None)
                            if not sent_at: continue
                            sent_at = sent_at.replace(tzinfo=timezone.utc) if sent_at.tzinfo is None else sent_at.astimezone(timezone.utc)
                            if sent_at < cutoff:
                                old_page = True
                                continue
                            text_body = getattr(msg,"message",None) or ""
                            if not text_body: continue
                            label = _message_peer_label(msg,chats)
                            key=(str(getattr(msg,"peer_id","")),getattr(msg,"id",None))
                            if key in seen: continue
                            seen.add(key); scanned += 1
                            candidates=set(re.findall(r"(?<![A-Z0-9])\$?([A-Z]{2,12}(?:USDT|USDC|PERP)?)(?![A-Z0-9])",text_body.upper()))
                            candidates.update(re.findall(r"(?<!\d)(\d{4})(?!\d)",text_body))
                            for ticker in candidates:
                                if not _market_match(market,text_body,ticker): continue
                                stat=mention_stats.setdefault(ticker,{"mention_count":0,"channels":set(),"views":0,"forwards":0,"replies":0,"last_mentioned":sent_at.isoformat()})
                                stat["mention_count"]+=1; stat["channels"].add(label)
                                stat["views"]+=int(getattr(msg,"views",0) or 0)
                                stat["forwards"]+=int(getattr(msg,"forwards",0) or 0)
                                stat["replies"]+=int(getattr(getattr(msg,"replies",None),"replies",0) or 0)
                                stat["last_mentioned"]=max(stat["last_mentioned"],sent_at.isoformat())
                            item=_extract(text_body,label,getattr(msg,"id",None),sent_at)
                            if item and _market_match(market,text_body,item["symbol"]):
                                item["source_channel"]=label; signals.append(item)
                        if old_page or len(messages)<100: break
                        next_rate=getattr(page,"next_rate",None)
                        if next_rate is None: break
                        offset_rate=int(next_rate); last=messages[-1]
                        offset_id=int(getattr(last,"id",0) or 0)
                        try: offset_peer=await client.get_input_entity(last.peer_id)
                        except Exception: break
                except Exception as exc:
                    errors.append(type(exc).__name__+": "+str(exc)[:160])
        finally:
            await client.disconnect()
        # Telegram is primary. Technical analysis only fills missing levels,
        # and only when its direction confirms the channel idea.
        completed = []
        for signal in signals:
            signal = await _complete_from_technical(market, signal)
            if _fresh_signal(signal, datetime.now(timezone.utc), 24):
                completed.append(signal)
        signals = completed
        for ticker,stat in mention_stats.items():
            stat["channel_count"]=len(stat["channels"]); stat["channels"]=sorted(stat["channels"])
            stat["popularity_score"]=round(stat["mention_count"]*10+stat["channel_count"]*5+stat["views"]*.001+stat["forwards"]*.5+stat["replies"]*.25,2)
        for signal in signals:
            signal["popularity"]=mention_stats.get(signal["symbol"],{"mention_count":1,"channel_count":1,"channels":[signal["source_channel"]],"views":0,"forwards":0,"replies":0,"popularity_score":10})
        signals.sort(key=lambda x:(x["popularity"].get("popularity_score",0),x["popularity"].get("mention_count",0),x["published_at"]),reverse=True)
        trending=sorted([{"symbol":ticker,**stat} for ticker,stat in mention_stats.items()],key=lambda x:(x["popularity_score"],x["mention_count"],x["channel_count"]),reverse=True)
        if search_meta["skipped_paid_queries"]==len(search_terms) and not scanned:
            data_status="search_quota_exhausted"; message="انتهت عمليات البحث العامة المجانية المتاحة حالياً؛ لم يتم استخدام رصيد Stars."
        elif errors and not scanned:
            data_status="search_error"; message="تعذر إكمال البحث العام: "+errors[0]
        else:
            data_status="available"
            message=("اكتمل فحص القنوات المحددة والمنشورات العامة المتاحة" if scanned
                     else "لم تظهر رسائل مطابقة خلال آخر 24 ساعة في القنوات المحددة")
        payload={"market":market,"data_status":data_status,"scanned":scanned,"count":len(signals),"signals":signals,
            "trending":trending,"cached":False,"interval_hours":interval_hours,
            "search_scope":"configured_channels_plus_global_public_posts",
            "channel_scan":channel_scan,"search_meta":search_meta,
            "freshness_window_hours":24,"message":message}
        con=_db()
        con.execute("INSERT INTO market_scans(market,scanned_at,interval_hours,payload) VALUES(?,?,?,?) ON CONFLICT(market) DO UPDATE SET scanned_at=excluded.scanned_at,interval_hours=excluded.interval_hours,payload=excluded.payload",
            (market,now,interval_hours,json.dumps(payload,ensure_ascii=False)))
        con.commit(); con.close()
        payload["next_scan_at"]=datetime.fromtimestamp(now+interval_hours*3600,timezone.utc).isoformat()
        return payload
