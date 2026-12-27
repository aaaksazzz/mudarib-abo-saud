import asyncio
import time
import httpx
import yfinance as yf
from .universe import MARKETS, TIMEFRAMES

BINANCE="https://api.binance.com"
FAPI="https://fapi.binance.com"
YAHOO_CHART="https://query1.finance.yahoo.com/v8/finance/chart/{}"
_SNAPSHOT_CACHE = {}
_SNAPSHOT_LOCKS = {}
_SNAPSHOT_GUARD = asyncio.Lock()
_SNAPSHOT_TTL = 60

async def binance_symbols(futures=False):
 url=(FAPI+"/fapi/v1/exchangeInfo") if futures else (BINANCE+"/api/v3/exchangeInfo")
 async with httpx.AsyncClient(timeout=20) as c:
  r=await c.get(url); r.raise_for_status(); data=r.json()
 return [x["symbol"] for x in data.get("symbols",[]) if x.get("status")=="TRADING" and x.get("quoteAsset")=="USDT" and (not futures or x.get("contractType")=="PERPETUAL") and not any(k in x["symbol"] for k in ["UPUSDT","DOWNUSDT","BULLUSDT","BEARUSDT"])]

def history(symbol, timeframe="1h", period=None):
 interval="60m" if timeframe=="4h" else TIMEFRAMES.get(timeframe,"1h")
 if period is None: period={"15m":"7d","1h":"1mo","4h":"3mo","1d":"1y","1w":"5y","1M":"10y"}.get(timeframe,"1mo")
 df=yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False)
 if df is None or df.empty: return []
 df=df.dropna(subset=["Open","High","Low","Close"])
 rows=[{"time":int(i.timestamp()),"open":float(r.Open),"high":float(r.High),"low":float(r.Low),"close":float(r.Close),"volume":float(r.Volume or 0)} for i,r in df.iterrows()]
 if timeframe != "4h":
  return rows
 # Yahoo exposes hourly bars; aggregate four UTC hours into 4h candles.
 grouped={}
 for row in rows:
  bucket=row["time"]//14400
  candle=grouped.get(bucket)
  if candle is None:
   grouped[bucket]={"time":bucket*14400,"open":row["open"],"high":row["high"],
    "low":row["low"],"close":row["close"],"volume":row["volume"]}
  else:
   candle["high"]=max(candle["high"],row["high"])
   candle["low"]=min(candle["low"],row["low"])
   candle["close"]=row["close"]
   candle["volume"]+=row["volume"]
 return [grouped[key] for key in sorted(grouped)]

async def binance_klines(symbol, timeframe="1h", futures=False, limit=300):
 endpoint=FAPI+"/fapi/v1/klines" if futures else BINANCE+"/api/v3/klines"
 interval={"15m":"15m","1h":"1h","4h":"4h","1d":"1d","1w":"1w","1M":"1M"}.get(timeframe,"1h")
 async with httpx.AsyncClient(timeout=20) as c:
  r=await c.get(endpoint,params={"symbol":symbol,"interval":interval,"limit":limit}); r.raise_for_status()
 return [{"time":int(x[0]/1000),"open":float(x[1]),"high":float(x[2]),"low":float(x[3]),"close":float(x[4]),"volume":float(x[5])} for x in r.json()]

async def _yahoo_quote(client, symbol):
 url=YAHOO_CHART.format(symbol)
 try:
  response=await client.get(url,params={"range":"5d","interval":"1d"},headers={"User-Agent":"Mozilla/5.0 STP Market Research"})
  response.raise_for_status()
  payload=response.json().get("chart",{})
  if payload.get("error"): return None
  result=(payload.get("result") or [None])[0]
  if not result: return None
  meta=result.get("meta",{})
  quote=(result.get("indicators",{}).get("quote") or [{}])[0]
  closes=[x for x in (quote.get("close") or []) if x is not None]
  price=float(meta.get("regularMarketPrice") or (closes[-1] if closes else 0) or 0)
  previous=float(meta.get("chartPreviousClose") or meta.get("previousClose") or 0)
  if price<=0: return None
  volume=(quote.get("volume") or [])
  latest_volume=next((float(x) for x in reversed(volume) if x is not None),None)
  return {"symbol":symbol,"price":price,"change_pct":((price/previous)-1)*100 if previous>0 else None,"quote_volume":(price * latest_volume if latest_volume is not None else None)}
 except Exception:
  return None

async def _fetch_ticker_snapshot(market):
 cfg=MARKETS[market]
 if market in ("crypto_spot","crypto_futures"):
  futures=market=="crypto_futures"
  symbols=await binance_symbols(futures)
  endpoint=(FAPI if futures else BINANCE)+("/fapi/v1/ticker/24hr" if futures else "/api/v3/ticker/24hr")
  async with httpx.AsyncClient(timeout=25) as c:
   r=await c.get(endpoint); r.raise_for_status(); rows=r.json()
  allowed=set(symbols)
  out=[{"symbol":x["symbol"],"price":float(x["lastPrice"]),"change_pct":float(x["priceChangePercent"]),"quote_volume":float(x["quoteVolume"])} for x in rows if x["symbol"] in allowed and float(x["quoteVolume"])>0]
  return sorted(out,key=lambda x:x["quote_volume"],reverse=True), "Binance public REST", "live"
 if market=="options":
  return [],cfg["provider"],"not_connected"
 symbols=cfg["symbols"]
 limits=httpx.Limits(max_connections=12,max_keepalive_connections=8)
 async with httpx.AsyncClient(timeout=15,limits=limits,follow_redirects=True) as client:
  semaphore=asyncio.Semaphore(8)
  async def bounded_quote(symbol):
   async with semaphore:
    return await _yahoo_quote(client,symbol)
  results=await asyncio.gather(*[bounded_quote(s) for s in symbols])
 out=[x for x in results if x]
 return out,cfg["provider"],("available" if len(out)==len(symbols) else "partial" if out else "unavailable")


async def ticker_snapshot(market):
 """Share short-lived provider snapshots across scan and breadth requests."""
 now = time.monotonic()
 cached = _SNAPSHOT_CACHE.get(market)
 if cached and now - cached[0] < _SNAPSHOT_TTL:
  return [dict(row) for row in cached[1]], cached[2], cached[3]
 async with _SNAPSHOT_GUARD:
  lock = _SNAPSHOT_LOCKS.setdefault(market, asyncio.Lock())
 async with lock:
  now = time.monotonic()
  cached = _SNAPSHOT_CACHE.get(market)
  if cached and now - cached[0] < _SNAPSHOT_TTL:
   return [dict(row) for row in cached[1]], cached[2], cached[3]
  rows, provider, status = await _fetch_ticker_snapshot(market)
  _SNAPSHOT_CACHE[market] = (time.monotonic(), rows, provider, status)
  return [dict(row) for row in rows], provider, status
