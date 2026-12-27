# STP SMART TRADING PRO — Global Market Terminal

Arabic-first, mobile-first multi-market research and paper-signal terminal. No broker execution and no exchange API keys.

## Markets
- US equities and ETFs (current provider-backed symbol universe; not every listed security)
- US futures: equity indexes, micro indexes, metals, energy, rates and FX symbols where provider data is available
- Crypto spot and USDT-margined perpetual markets through public exchange market-data endpoints
- Saudi equities, FX and precious metals where provider coverage exists
- Options are marked unavailable until a licensed options-chain data source is connected.

## Independent scanner
The scanner obtains public OHLCV candles, evaluates EMA trend, RSI, MACD, ATR, ADX/DI, Supertrend, Bollinger bands, swing levels, Fibonacci zones and volume context. A candidate must pass technical confirmation on its selected timeframe and agree with its higher timeframe. The scanner calculates entry, stop and three risk-multiple targets from the candle data. It does not fabricate missing prices or guarantee that targets will be reached.

Select 15m, 1h, 4h, 1d, 1w or 1M and a 12/24-hour scan interval. Crypto instruments with at least $1m quote volume are processed in rotating batches; other markets use the symbols currently returned by their configured public data provider. Coverage is limited by those providers and the symbol lists in app/universe.py.

## Run
Python 3.12+
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080
```
Use a persistent writable volume for ./data or set STP_SCANNER_DB to a persistent path.

## Important
Public/free feeds can be delayed, rate-limited or incomplete. No signal is a valid outcome when filters do not agree. Signals are research-only and paper tracking only. No automated order placement.
