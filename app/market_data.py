import httpx, yfinance as yf
from .universe import MARKETS, TIMEFRAMES

BINANCE="https://api.binance.com"
FAPI="https://fapi.binance.com"

async def binance_symbols(futures=False):
 url=(FAPI if futures else BINANCE)+"/fapi/v1/exchangeInfo" if futures else BINANCE+"/api/v3/exchangeInfo"
 async with httpx.AsyncClient(timeout=15) as c:
  r=await c.get(url); r.raise_for_status(); data=r.json()
 return [x["symbol"] for x in data.get("symbols",[]) if x.get("status")=="TRADING" and x.get("quoteAsset")=="USDT" and (not futures or x.get("contractType")=="PERPETUAL") and not any(k in x["symbol"] for k in ["UPUSDT","DOWNUSDT","BULLUSDT","BEARUSDT"])]

def history(symbol, timeframe="1h", period=None):
 interval=TIMEFRAMES.get(timeframe,"1h")
 if period is None: period={"15m":"7d","1h":"1mo","4h":"3mo","1d":"1y","1w":"5y","1M":"10y"}.get(timeframe,"1mo")
 df=yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False)
 if df is None or df.empty: return []
 df=df.dropna(subset=["Open","High","Low","Close"])
 return [{"time":int(i.timestamp()),"open":float(r.Open),"high":float(r.High),"low":float(r.Low),"close":float(r.Close),"volume":float(r.Volume or 0)} for i,r in df.iterrows()]

async def binance_klines(symbol, timeframe="1h", futures=False, limit=300):
 endpoint=FAPI+"/fapi/v1/klines" if futures else BINANCE+"/api/v3/klines"
 interval={"15m":"15m","1h":"1h","4h":"4h","1d":"1d","1w":"1w","1M":"1M"}.get(timeframe,"1h")
 async with httpx.AsyncClient(timeout=15) as c:
  r=await c.get(endpoint,params={"symbol":symbol,"interval":interval,"limit":limit}); r.raise_for_status()
 return [{"time":int(x[0]/1000),"open":float(x[1]),"high":float(x[2]),"low":float(x[3]),"close":float(x[4]),"volume":float(x[5])} for x in r.json()]

async def ticker_snapshot(market):
 cfg=MARKETS[market]
 if market in ("crypto_spot","crypto_futures"):
  symbols=await binance_symbols(market=="crypto_futures")
  endpoint=(FAPI if market=="crypto_futures" else BINANCE)+("/fapi/v1/ticker/24hr" if market=="crypto_futures" else "/api/v3/ticker/24hr")
  async with httpx.AsyncClient(timeout=20) as c:
   r=await c.get(endpoint); r.raise_for_status(); rows=r.json()
  allowed=set(symbols)
  out=[{"symbol":x["symbol"],"price":float(x["lastPrice"]),"change_pct":float(x["priceChangePercent"]),"quote_volume":float(x["quoteVolume"])} for x in rows if x["symbol"] in allowed and float(x["quoteVolume"])>0]
  return sorted(out,key=lambda x:x["quote_volume"],reverse=True), "Binance public REST", "live"
 out=[]
 for s in cfg["symbols"]:
  try:
   t=yf.Ticker(s).fast_info
   price=float(t.get("last_price") or 0)
   prev=float(t.get("previous_close") or 0)
   if price>0: out.append({"symbol":s,"price":price,"change_pct":((price/prev)-1)*100 if prev else None,"quote_volume":None})
  except Exception: continue
 return out,cfg["provider"],"best_effort"
