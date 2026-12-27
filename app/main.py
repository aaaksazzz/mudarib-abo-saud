from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .universe import MARKETS, TIMEFRAMES, US_FUTURES_GROUPS
from .telegram import telegram_status, scan_telegram_market

BUILD_ID = "stp-2026-12-27-telegram-only"
app=FastAPI(title="STP Global Market Terminal",version="1.1.0",description="Telegram-only research and paper trading terminal")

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
 return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS,"active_market":None,"page_title":"الرئيسية","canonical_path":"/","build_id":BUILD_ID})

@app.get("/market/{market}",response_class=HTMLResponse)\nasync def market_page(request: Request, market: str):\n if market not in MARKETS: raise HTTPException(404,"Unknown market")\n label=MARKETS[market]["label"]\n return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS,"active_market":market,"page_title":label,"canonical_path":f"/market/{market}","build_id":BUILD_ID})\n\n@app.get("/health")
async def health():
 return {"status":"ok","service":"STP","version":"1.1.0","build_id":BUILD_ID,"trade_source":"telegram_only"}

@app.get("/api/markets")
async def markets(): return {"markets":MARKETS,"timeframes":list(TIMEFRAMES),"futures_groups":US_FUTURES_GROUPS}

@app.get("/api/telegram/status")
async def telegram(): return telegram_status()

@app.get("/api/telegram/scan/{market}")
async def telegram_scan(market: str, interval_hours: int = 12):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 if interval_hours not in (12,24): raise HTTPException(400,"interval_hours must be 12 or 24")
 try: return await scan_telegram_market(market, interval_hours)
 except Exception as exc:
  return JSONResponse(status_code=503,content={"market":market,"source":"Telegram","data_status":"unavailable","signals":[],"count":0,"error":str(exc)[:240]})

@app.get("/api/scan/{market}")
async def scan(market: str, interval_hours: int = 12, timeframe: str = "1h", limit: int = 30):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 if interval_hours not in (12,24): raise HTTPException(400,"interval_hours must be 12 or 24")
 try: return await scan_telegram_market(market, interval_hours)
 except Exception as exc:
  return JSONResponse(status_code=503,content={"market":market,"source":"Telegram","data_status":"unavailable","signals":[],"count":0,"error":str(exc)[:240]})
