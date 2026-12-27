import math

"""Explicit market universes and honest provider coverage metadata."""
MARKETS = {
 "us_stocks": {"label":"الأسهم الأمريكية","provider":"Yahoo Finance","coverage":"liquid_watchlist","symbols":[
  "SPY","QQQ","IWM","DIA","AAPL","MSFT","NVDA","AMZN","META","GOOGL","GOOG","TSLA","AVGO","BRK-B","LLY","JPM","WMT","V","MA","XOM","COST","ORCL","NFLX","HD","PG","JNJ","ABBV","BAC","KO","CRM","CVX","AMD","ADBE","PEP","CSCO","MRK","TMO","ACN","MCD","LIN","WFC","GE","IBM","QCOM","CAT","AMAT","INTU","DIS","UBER","PLTR","SMCI","MU","PANW","NOW","GS","MS","SHOP","ARM","COIN","HOOD"
 ]},
 "us_futures": {"label":"العقود الأمريكية الآجلة","provider":"Yahoo Finance futures symbols","coverage":"symbol_watchlist","symbols":[
  "ES=F","NQ=F","YM=F","RTY=F","MES=F","MNQ=F","MYM=F","M2K=F","GC=F","MGC=F","SI=F","SIL=F","PL=F","PA=F","HG=F","CL=F","MCL=F","NG=F","RB=F","HO=F","ZB=F","ZN=F","ZF=F","ZT=F","6E=F","6J=F","6B=F","6A=F","6C=F","6S=F"
 ]},
 "saudi": {"label":"السوق السعودي","provider":"Yahoo Finance","coverage":"liquid_watchlist","symbols":[
  "2222.SR","1120.SR","2010.SR","1180.SR","1211.SR","7010.SR","1150.SR","2082.SR","2223.SR","2380.SR","2350.SR","2001.SR","2020.SR","2030.SR","2040.SR","2050.SR","2060.SR","2070.SR","2080.SR","2090.SR","2100.SR","2110.SR","2120.SR","2130.SR","2140.SR","2150.SR","2160.SR","2170.SR","2180.SR","2190.SR","2200.SR","2210.SR","2230.SR","2240.SR","2250.SR","2290.SR","2300.SR","2310.SR","2320.SR","2330.SR","2340.SR","3003.SR","3004.SR","3005.SR","3007.SR","4001.SR","4002.SR","4003.SR","4004.SR","4005.SR","4006.SR","4007.SR","4008.SR","4010.SR","4011.SR","4012.SR","4030.SR","4031.SR","4040.SR","4050.SR","4061.SR","4070.SR","4081.SR","4090.SR","4100.SR","4110.SR","4130.SR","4140.SR","4150.SR","4160.SR","4170.SR","4180.SR","4190.SR","4200.SR","4210.SR","4220.SR","4230.SR","4240.SR","4260.SR","4270.SR","4280.SR","4290.SR","4300.SR","4310.SR","4320.SR","4330.SR","4331.SR","4332.SR","4333.SR","4334.SR","4335.SR","4336.SR","4337.SR","4338.SR","4339.SR","4340.SR","4342.SR","4344.SR","4345.SR","4346.SR","4347.SR","4348.SR","4349.SR","4350.SR"
 ]},
 "forex_metals": {"label":"الفوركس والمعادن","provider":"Yahoo Finance","coverage":"major_and_minor_pairs","symbols":[
  "EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X","USDCAD=X","USDCHF=X","NZDUSD=X","EURGBP=X","EURJPY=X","GBPJPY=X","AUDJPY=X","EURAUD=X","EURCHF=X","EURCAD=X","EURNZD=X","GBPAUD=X","GBPCAD=X","GBPCHF=X","GBPNZD=X","AUDCAD=X","AUDCHF=X","AUDNZD=X","CADJPY=X","CHFJPY=X","NZDJPY=X","NZDCAD=X","NZDCHF=X","CADCHF=X","GC=F","SI=F"
 ]},
 "crypto_spot": {"label":"كريبتو فوري","provider":"Binance public API","coverage":"exchange_discovered","symbols":[]},
 "crypto_futures": {"label":"عقود كريبتو","provider":"Binance public API","coverage":"exchange_discovered","symbols":[]},
 "options": {"label":"الأوبشن","provider":"Licensed options data required","coverage":"not_connected","symbols":[]}
}
TIMEFRAMES={"15m":"15m","1h":"1h","4h":"4h","1d":"1d","1w":"1wk","1M":"1mo"}
US_FUTURES_GROUPS={"مؤشرات":["ES=F","NQ=F","YM=F","RTY=F"],"المصغّرة":["MES=F","MNQ=F","MYM=F","M2K=F"],"المعادن":["GC=F","MGC=F","SI=F","SIL=F","HG=F"],"الطاقة":["CL=F","MCL=F","NG=F","RB=F"],"السندات والعملات":["ZB=F","ZN=F","ZF=F","6E=F","6J=F","6B=F"]}


_STABLE_BASES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "USDE", "USDS", "BUSD"}


def eligible_market_rows(market, rows):
    """Apply the exact same liquid instrument universe to breadth and scanning."""
    eligible = []
    for row in rows:
        try:
            turnover = float(row.get("quote_volume") or 0)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(turnover) or turnover <= 0:
            continue
        symbol = str(row.get("symbol") or "")
        if market in ("crypto_spot", "crypto_futures"):
            if turnover < 1_000_000 or not symbol.endswith("USDT"):
                continue
            if symbol[:-4] in _STABLE_BASES:
                continue
        elif market in ("us_stocks", "saudi") and turnover < 1_000_000:
            continue
        eligible.append(row)
    return eligible
