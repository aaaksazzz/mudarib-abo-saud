from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .universe import MARKETS, TIMEFRAMES, US_FUTURES_GROUPS
from .market_data import ticker_snapshot, history, binance_klines
from .signals import analyze
from .telegram import telegram_status

app=FastAPI(title="STP Global Market Terminal",version="1.0.0",description="Research and paper trading terminal")
app.mount("/static",StaticFiles(directory="static"),name="static")
templates=Jinja2Templates(directory="templates")

@app.get("/",response_class=HTMLResponse)
async def home(request:Request):
 return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS})

@app.get("/health")
async def health(): return {"status":"ok","service":"STP","version":"1.0.0"}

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
