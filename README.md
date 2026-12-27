# STP SMART TRADING PRO — Global Market Terminal

Arabic-first, mobile-first research and paper-signal terminal. No broker execution and no exchange API keys.

## Markets
- US equities and ETFs (provider-discovered universe; not a claim of every listed security)
- US futures: CME equity index, micro index, metals, energy, rates and FX symbols where the data provider supports them
- Crypto spot and Binance USDT-margined perpetual markets (public endpoints)
- Saudi equities, FX and precious metals where provider coverage exists
- Options watchlist/data adapters are capability-gated; options chains require a suitable licensed data source.

## Run
Python 3.12+
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080
```
Optional external message-source ingestion: configure the connection credentials and source list in the service environment. Never commit credentials.

## Important
Public/free feeds can be delayed, rate-limited or incomplete. Each market reports provider/availability. The scanner refuses to manufacture prices or targets when candles are insufficient. Signals are research-only, paper tracking only, not financial advice. No automated order placement.
