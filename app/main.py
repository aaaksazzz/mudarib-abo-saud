import os
import asyncio
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .universe import MARKETS, TIMEFRAMES, US_FUTURES_GROUPS
from .market_data import ticker_snapshot, history, binance_klines
from .signals import analyze
from .telegram import telegram_status

BUILD_ID = "stp-2026-12-27-r1"
app=FastAPI(title="STP Global Market Terminal",version="1.0.1",description="Research and paper trading terminal")

@app.middleware("http")
async def prevent_stale_cache(request: Request, call_next):
 response = await call_next(request)
 if request.url.path == "/" or request.url.path.startswith("/api/") or request.url.path == "/health":
  response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
  response.headers["Pragma"] = "no-cache"
  response.headers["Expires"] = "0"
 elif request.url.path.startswith("/static/"):
  response.headers["Cache-Control"] = "no-cache, must-revalidate, max-age=0"
 return response

app.mount("/static",StaticFiles(directory="static"),name="static")
templates=Jinja2Templates(directory="templates")

@app.get("/",response_class=HTMLResponse)
async def home(request:Request):
 return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS,"build_id":BUILD_ID})

@app.get("/health")
async def health():
 return {"status":"ok","service":"STP","version":"1.0.1","build_id":BUILD_ID}

@app.get("/api/markets")
async def markets(): return {"markets":MARKETS,"timeframes":list(TIMEFRAMES),"futures_groups":US_FUTURES_GROUPS}

@app.get("/api/snapshot/{market}")
async def snapshot(market:str):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 try:
  rows,provider,status=await ticker_snapshot(market)
  return {"market":market,"provider":provider,"data_status":status,"count":len(rows),"items":rows[:250],"note":"التغطية حسب توفر مزود البيانات"}
 except Exception as e:
  return JSONResponse(status_code=503,content={"market":market,"data_status":"unavailable","items":[],"error":str(e)[:240]})

@app.get("/api/signal/{market}/{symbol:path}")
async def signal(market:str,symbol:str,timeframe:str="1h"):
 if market not in MARKETS or timeframe not in TIMEFRAMES: raise HTTPException(400,"Invalid market/timeframe")
 try:
  candles=await binance_klines(symbol,timeframe,market=="crypto_futures") if market in ("crypto_spot","crypto_futures") else history(symbol,timeframe)
  return {"market":market,"symbol":symbol,"timeframe":timeframe,"candles":len(candles),"result":analyze(candles),"data_status":"available" if candles else "unavailable"}
 except Exception as e: return JSONResponse(status_code=503,content={"error":str(e)[:200],"result":{"status":"unavailable"}})

@app.get("/api/telegram/status")
async def telegram(): return telegram_status()


@app.get("/api/scan/{market}")
async def scan(market: str, timeframe: str = "1h", limit: int = 30):
 if market not in MARKETS or timeframe not in TIMEFRAMES:
  raise HTTPException(400, "Invalid market/timeframe")
 limit = max(1, min(limit, 40))
 try:
  rows, provider, data_status = await ticker_snapshot(market)
  if market == "options":
   return {"market":market,"timeframe":timeframe,"provider":provider,"data_status":"not_connected","scanned":0,"count":0,"signals":[],"message":"مصدر بيانات الأوبشن غير مربوط"}
  # Scan the most liquid symbols first; never fabricate a trade when data is missing.
  if market in ("crypto_spot","crypto_futures"):
   symbols = [x["symbol"] for x in rows[:limit]]
  else:
   symbols = [x["symbol"] for x in rows[:limit]]
  sem = asyncio.Semaphore(6)
  async def inspect(symbol):
   async with sem:
    try:
     if market in ("crypto_spot","crypto_futures"):
      candles = await binance_klines(symbol,timeframe,market=="crypto_futures",300)
     else:
      candles = await asyncio.to_thread(history,symbol,timeframe)
     result = analyze(candles)
     return {"symbol":symbol,"candles":len(candles),"result":result}
    except Exception as exc:
     return {"symbol":symbol,"candles":0,"result":{"status":"unavailable","reason":str(exc)[:120]}}
  checked = await asyncio.gather(*(inspect(s) for s in symbols))
  signals = [x for x in checked if x["result"].get("status") == "candidate"]
  signals.sort(key=lambda x: x["result"].get("risk_reward",0),reverse=True)
  reasons = {}
  for item in checked:
   status = item["result"].get("status","unknown")
   reasons[status] = reasons.get(status,0)+1
  return {"market":market,"timeframe":timeframe,"provider":provider,"data_status":data_status,"scanned":len(checked),"count":len(signals),"signals":signals,"reasons":reasons,"message":"لا توجد فرصة مطابقة للشروط حاليًا" if not signals else "تم العثور على فرص مطابقة للشروط"}
 except Exception as exc:
  return JSONResponse(status_code=503,content={"market":market,"timeframe":timeframe,"data_status":"unavailable","scanned":0,"count":0,"signals":[],"error":str(exc)[:200]})
