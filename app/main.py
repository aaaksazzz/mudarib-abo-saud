import logging
import math
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .universe import MARKETS, TIMEFRAMES, US_FUTURES_GROUPS, eligible_market_rows
from .scanner import scan_market, market_bias
from .market_data import ticker_snapshot
from .research import study_market

BUILD_ID = "stp-2027-01-01-autonomous-analysis-v3"
app=FastAPI(title="SMART MARKET AI — Study-First Global Research Terminal",version="2.0.0",description="Study each market first, then find one aligned paper-trading opportunity")

@app.middleware("http")
async def prevent_stale_cache(request: Request, call_next):
 response = await call_next(request)
 if not request.url.path.startswith("/static/"):
  response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
  response.headers["Pragma"] = "no-cache"
  response.headers["Expires"] = "0"
  response.headers["X-Content-Type-Options"] = "nosniff"
  response.headers["X-Frame-Options"] = "DENY"
  response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
  response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
 elif request.url.path.startswith("/static/"):
  response.headers["Cache-Control"] = "no-cache, must-revalidate, max-age=0"
 return response

app.mount("/static",StaticFiles(directory="static"),name="static")
templates=Jinja2Templates(directory="templates")

@app.get("/",response_class=HTMLResponse)
async def home(request:Request):
 return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS,"active_market":None,"page_title":"الرئيسية","canonical_path":"/","canonical_url":str(request.base_url).rstrip("/")+"/","build_id":BUILD_ID})

@app.get("/market/{market}",response_class=HTMLResponse)
async def market_page(request: Request, market: str):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 label=MARKETS[market]["label"]
 return templates.TemplateResponse("index.html",{"request":request,"markets":MARKETS,"futures_groups":US_FUTURES_GROUPS,"active_market":market,"page_title":label,"canonical_path":f"/market/{market}","canonical_url":str(request.base_url).rstrip("/")+f"/market/{market}","build_id":BUILD_ID})

@app.get("/blog", response_class=HTMLResponse)
@app.get("/news", response_class=HTMLResponse)
@app.get("/login", response_class=HTMLResponse)
@app.get("/register", response_class=HTMLResponse)
@app.get("/admin", response_class=HTMLResponse)
async def content_page(request: Request):
 section = request.url.path.strip("/")
 pages = {
  "blog": ("المدونة والتحليلات", "مقالات تعليمية وتحليلات للأسواق واستراتيجيات إدارة المخاطر.", "محتوى تحريري"),
  "news": ("أخبار الأسواق", "مساحة مخصصة لمتابعة أخبار الأسواق والأحداث المؤثرة مع توضيح المصدر وتاريخ النشر.", "موجز الأسواق"),
  "login": ("تسجيل الدخول", "واجهة الدخول إلى حساب STP. يلزم ربط مزود حسابات آمن قبل تفعيل تسجيل الدخول.", "حساب المستخدم"),
  "register": ("إنشاء حساب", "واجهة إنشاء حساب جديد. التسجيل غير مفعّل حتى تجهيز قاعدة بيانات ومزود مصادقة آمن.", "حساب جديد"),
  "admin": ("دخول الإدارة", "بوابة الإدارة مخصصة للمشرفين فقط. لا يتم منح صلاحية إدارية من هذه الصفحة قبل إعداد المصادقة والتحقق من الصلاحيات.", "منطقة محمية"),
 }
 if section not in pages: raise HTTPException(404, "Page not found")
 title, description, eyebrow = pages[section]
 return templates.TemplateResponse("section.html", {"request":request,"page_title":title,"description":description,"eyebrow":eyebrow,"section":section,"canonical_url":str(request.base_url).rstrip("/")+"/"+section,"build_id":BUILD_ID})

@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots(request: Request):
 base = str(request.base_url).rstrip("/")
 return "\n".join(["User-agent: *", "Allow: /", "Disallow: /api/", "Disallow: /login", "Disallow: /register", "Disallow: /admin", f"Sitemap: {base}/sitemap.xml", ""])

@app.get("/sitemap.xml")
async def sitemap(request: Request):
 base = str(request.base_url).rstrip("/")
 paths = ["/"] + [f"/market/{key}" for key in MARKETS if key != "options"]
 urls = "".join(f"<url><loc>{base}{path}</loc></url>" for path in paths)
 xml = '<?xml version="1.0" encoding="UTF-8"?>' + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>'
 return PlainTextResponse(xml, media_type="application/xml")

@app.get("/sw.js", include_in_schema=False)
async def service_worker():
 response = FileResponse("static/sw.js", media_type="application/javascript")
 response.headers["Service-Worker-Allowed"] = "/"
 response.headers["Cache-Control"] = "no-cache"
 return response

@app.get("/health")
async def health():
 return {"status":"ok","service":"STP","version":"2.0.0","build_id":BUILD_ID,"trade_source":"public_market_data"}

@app.get("/api/markets")
async def markets(): return {"markets":MARKETS,"timeframes":list(TIMEFRAMES),"futures_groups":US_FUTURES_GROUPS}

@app.get("/api/market-direction/{market}")
async def market_direction(market: str):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 try:
  rows, provider, data_status = await ticker_snapshot(market)
  rows = eligible_market_rows(market, rows)
  changes = []
  for row in rows:
   try:
    value = float(row.get("change_pct"))
   except (TypeError, ValueError):
    continue
   if math.isfinite(value):
    changes.append(value)
  bullish = sum(1 for value in changes if value > 0)
  bearish = sum(1 for value in changes if value < 0)
  total = len(changes)
  neutral = max(0, total - bullish - bearish)
  bias = market_bias(rows)
  pct = lambda n: round((n / total) * 100, 1) if total else 0
  return {"market":market,"provider":provider,"data_status":data_status if total else "unavailable","direction":bias,
   "total":total,"bullish":bullish,"bearish":bearish,"neutral":neutral,
   "bullish_pct":pct(bullish),"bearish_pct":pct(bearish),"neutral_pct":pct(neutral),
   "basis":"نسبة التغير اليومي للأدوات التي أعاد مزود البيانات تغيرها؛ لا يُستنتج اتجاه عند نقص البيانات",
   "updated_at":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
 except Exception:
  logging.exception("Market breadth provider failed for %s", market)
  return JSONResponse(status_code=503,content={"market":market,"data_status":"unavailable","direction":"UNAVAILABLE",
   "total":0,"bullish":0,"bearish":0,"neutral":0,"error":"Market data temporarily unavailable"})

@app.get("/api/movers/{market}")
async def daily_movers(market: str):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 try:
  rows, provider, data_status = await ticker_snapshot(market)
  rows = eligible_market_rows(market, rows)
  valid = []
  for row in rows:
   try:
    change = float(row.get("change_pct"))
    turnover = float(row.get("quote_volume") or 0)
    price = float(row.get("price") or 0)
   except (TypeError, ValueError):
    continue
   if math.isfinite(change) and math.isfinite(turnover) and turnover >= 1_000_000 and price > 0:
    valid.append({"symbol":row.get("symbol"),"price":price,"change_pct":round(change,4),
     "quote_volume":round(turnover,2)})
  gainers = sorted((x for x in valid if x["change_pct"] > 0),key=lambda x:x["change_pct"],reverse=True)
  losers = sorted((x for x in valid if x["change_pct"] < 0),key=lambda x:x["change_pct"])
  flat = sorted((x for x in valid if x["change_pct"] == 0),key=lambda x:x["quote_volume"],reverse=True)
  currency = "SAR" if market == "saudi" else "USD" if market == "us_stocks" else "USDT" if market.startswith("crypto") else "USD"
  return {"market":market,"provider":provider,"data_status":data_status if valid else "unavailable",
   "minimum_daily_turnover":1_000_000,"turnover_currency":currency,
   "total":len(valid),"gainers":gainers,"losers":losers,"unchanged":flat,
   "sort":"change_pct_desc_and_asc","universe_coverage":MARKETS[market].get("coverage","unknown"),"updated_at":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
 except Exception:
  logging.exception("Daily movers failed for %s",market)
  return JSONResponse(status_code=503,content={"market":market,"data_status":"unavailable",
   "total":0,"gainers":[],"losers":[],"unchanged":[],"message":"تعذر تحميل قائمة الحركة اليومية"})
 
@app.get("/api/study/{market}")
async def market_study(market: str):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 try:
  return await study_market(market)
 except ValueError as exc:
  raise HTTPException(400,str(exc))
 except Exception:
  logging.exception("Market study failed for %s", market)
  return JSONResponse(status_code=503,content={"market":market,"data_status":"unavailable",
   "message":"تعذر إكمال دراسة السوق بسبب عدم توفر بيانات كافية","error":"Market data temporarily unavailable"})

@app.get("/api/scan/{market}")
async def scan(market: str, interval_hours: int = 24, timeframe: str = "auto", limit: int = 100):
 if market not in MARKETS: raise HTTPException(404,"Unknown market")
 if interval_hours not in (12,24): raise HTTPException(400,"interval_hours must be 12 or 24")
 if timeframe != "auto" and timeframe not in TIMEFRAMES: raise HTTPException(400,"Unsupported timeframe")
 try:
  study = await study_market(market)
  bias = study["market_direction"]
  if bias not in ("BUY", "SELL"):
   return {"market":market,"timeframe":"auto","market_bias":bias,"data_status":"study_not_decisive",
    "signals":[],"count":0,"scanned":0,"message":"تعذر تحديد الأغلبية بسبب نقص بيانات الدراسة؛ لم يتم اختلاق اتجاه."}
  if timeframe == "auto":
   reports = {row.get("timeframe"):row for row in study.get("timeframe_study",[])}
   preference = ("1h","15m","4h","1d","1w","1M")
   ranked = [tf for tf in preference if tf in reports and reports[tf].get("direction") == bias]
   if not ranked:
    ranked = [tf for tf in preference if tf in reports]
   attempts=[]
   result=None
   for candidate_tf in ranked:
    attempt=await scan_market(market,interval_hours,candidate_tf,max(limit,100),bias)
    attempts.append({"timeframe":candidate_tf,"scanned":attempt.get("scanned",0),
     "count":attempt.get("count",0),"data_status":attempt.get("data_status")})
    if attempt.get("signals"):
     result=attempt
     break
   if result is None:
    result=attempt
   result["auto_timeframe"]=True
   result["timeframe_attempts"]=attempts
  else:
   result=await scan_market(market,interval_hours,timeframe,limit,bias)
  result["study_summary"]=study.get("market_summary")
  result["study_conviction"]=study.get("conviction")
  result["study_direction"]=bias
  result["study_universe_size"]=study.get("universe_size")
  result["study_timeframe_majority"]=study.get("timeframe_majority")
  return result
 except ValueError as exc:
  raise HTTPException(400,str(exc))
 except Exception:
  logging.exception("Market scan failed for %s %s",market,timeframe)
  return JSONResponse(status_code=503,content={"market":market,"timeframe":timeframe,
   "data_status":"unavailable","signals":[],"count":0,"scanned":0,
   "message":"تعذر فحص بيانات السوق حالياً","error":"Market data temporarily unavailable"})
