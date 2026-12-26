"""Explicit market universes and provider coverage metadata."""
MARKETS = {
 "us_stocks": {"label":"الأسهم الأمريكية","provider":"Yahoo Finance screener + symbols","coverage":"provider_discovered","symbols":["SPY","QQQ","AAPL","MSFT","NVDA","AMZN","META","TSLA","GOOGL","AMD"]},
 "us_futures": {"label":"العقود الأمريكية الآجلة","provider":"Yahoo Finance futures symbols","coverage":"symbol_watchlist","symbols":["ES=F","NQ=F","YM=F","RTY=F","MES=F","MNQ=F","MYM=F","M2K=F","GC=F","MGC=F","SI=F","SIL=F","CL=F","MCL=F","NG=F","ZB=F","ZN=F","6E=F","6J=F"]},
 "saudi": {"label":"السوق السعودي","provider":"Yahoo Finance","coverage":"symbol_watchlist","symbols":["2222.SR","1120.SR","2010.SR","1180.SR","1211.SR","7010.SR","1150.SR","2082.SR"]},
 "forex_metals": {"label":"الفوركس والمعادن","provider":"Yahoo Finance","coverage":"symbol_watchlist","symbols":["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X","USDCAD=X","USDCHF=X","GC=F","SI=F"]},
 "crypto_spot": {"label":"كريبتو فوري","provider":"Binance public API","coverage":"exchange_discovered","symbols":[]},
 "crypto_futures": {"label":"عقود كريبتو","provider":"Binance public API","coverage":"exchange_discovered","symbols":[]},
 "options": {"label":"الأوبشن","provider":"Licensed options data required","coverage":"not_connected","symbols":[]}
}
TIMEFRAMES={"15m":"15m","1h":"1h","4h":"4h","1d":"1d","1w":"1wk","1M":"1mo"}
US_FUTURES_GROUPS={"مؤشرات": ["ES=F","NQ=F","YM=F","RTY=F"],"المصغّرة": ["MES=F","MNQ=F","MYM=F","M2K=F"],"المعادن": ["GC=F","MGC=F","SI=F","SIL=F"],"الطاقة": ["CL=F","MCL=F","NG=F"],"السندات والعملات": ["ZB=F","ZN=F","6E=F","6J=F"]}
