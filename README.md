# SMART TRADING PRO

Production-oriented market intelligence terminal.

## Implemented foundation
- Responsive Arabic RTL / English LTR interface with dark and light themes.
- Independent market sections with separate public data adapters. Missing provider data is treated as unavailable; the app does not fabricate prices or signals.
- Server-side authentication, role checks, section controls, subscription grants and audit history.
- Public read-only market signal pages and trade journal; administrative actions remain protected.
- Liveness endpoint `GET /health` and readiness endpoint `GET /ready`.

## Market data integrations
- **Binance Spot / USD-M Futures:** active USDT pairs and perpetual contracts, stablecoin base assets excluded, 24-hour quote-volume floor of at least $5M applied.
- **Binance Alpha:** public Alpha symbol, ticker and candle endpoints.
- **US stocks:** Yahoo public screeners are merged and filtered using 24-hour traded value of at least $1M. This is a broad public screener universe, not a guaranteed exhaustive list of every US-listed security.
- **US contracts:** the supported Yahoo futures-symbol list is filtered at $1M estimated 24-hour USD notional using each contract's multiplier; it is not a complete exchange directory.
- **Tadawul:** public Saudi Exchange data is preferred, with Yahoo, a public ticker directory and TradingView fallbacks. Saudi equities are not filtered by the $1M threshold; public-feed coverage can be incomplete during provider restrictions.
- **Forex & Gold:** public Yahoo symbol list; FX tick volume is not represented as exchange-traded dollar volume.

## Active engine: AS AI ANALYST QUANT ENGINE
- The single active trade-generation engine is `as_ai_analyst_strategy.py`, fingerprint `AS-AI-ANALYST-DIRECTIONAL-V3-20261220`. The previous false-breakout reversal engine and separate US entry engine are no longer selected for live signal generation.
- One shared analysis model covers all seven markets: Binance Spot, Binance Futures, Binance Alpha, US stocks, US contracts, Saudi equities, and Forex/Gold. Each market retains its own public data adapter and eligibility universe.
- Six completed-candle timeframes are evaluated independently: 15m, 1h, 4h, 1d, 1w and 1M. The engine combines EMA20/EMA50 trend alignment and slope, RSI momentum, 20-candle relative volume, confirmed breakout or EMA20 pullback, directional candle confirmation, ATR and recent swing structure.
- A trade is published only when the evidence score meets the minimum threshold and the structural stop passes timeframe-specific risk limits. Spot and Alpha remain BUY-only; short-capable markets publish BUY only in a confirmed uptrend and SELL only in a confirmed downtrend. The 15m entry scan must agree with the completed 4h trend. Neutral or conflicting trends produce no trade; missing or stale data never creates a signal.
- Entry is anchored to a validated live quote. TP1/TP2/TP3 are 1R/2R/3R and stop placement is structural. Displayed technical score is an evidence-quality score, not a calibrated win probability.
- This is a deterministic quantitative analyst, not a hosted generative LLM. Market scanning and trade publication do not require `OPENAI_API_KEY`; no AI API call is made by the signal engine.
- All signals remain paper/manual. No broker credentials, account API keys, or automatic order execution are used.

## Signal lifecycle
- Every market and timeframe is evaluated independently by the AS AI Analyst Quant engine.
- A timeframe batch is replaced only when that scan produces at least one fresh setup. Previous rows remain in trade history and expire after 24 hours.
- Market-page requests only read committed results and never launch heavy scans synchronously. The staggered scanner continues on its configured schedule.
- Historical engine trades are superseded as the new engine scans each market; retired strategy modules are not used to publish live signals.
- The separate research backtester remains research-only and does not activate candidate strategies.

## Autonomous site manager
- The private administrator console is available at `/autopilot` after admin login.
- Market-news digests and other generative AI autopilot tasks may still use `OPENAI_API_KEY`. The daily educational blog is published independently without an LLM or OpenAI key.
- The twice-daily market review delegates to the same AS AI Analyst scanner used by the 15-minute market schedule; it does not call a second model or publish a competing strategy. Signal generation needs no OpenAI API key.
- Hourly health checks record each market scanner state. A weekly design review may select one of three constrained, contrast-checked palettes; it cannot rewrite page source or deploy arbitrary code.
- AI jobs use a dedicated single-worker executor so remote model calls do not block the existing market scanner. Daily limits default to 14 AI market reviews and 120,000 total tokens; tune with `AI_AUTOPILOT_MAX_ANALYSES_PER_DAY` and `AI_AUTOPILOT_DAILY_TOKEN_LIMIT`.
- The site agent does not change user permissions, payments, credentials, subscription state, broker orders, or source code. Source-code/page-structure changes remain controlled GitHub deployments.

## AI company · 100 employees\n- The private owner console is available at `/company` after administrator login, with exactly 100 specialist agent seats across ten departments and an executive-agent role.\n- The owner can assign a scoped task to an employee. With `OPENAI_API_KEY` configured, the employee agent produces a deliverable and a separate CEO review is recorded. Meetings call each selected specialist agent independently, then pass the separate statements to the CEO agent for synthesis, decisions and follow-up actions. They are AI-agent meetings, not human meetings or evidence of all 100 agents running continuously.\n- Daily limits default to 20 task executions and 80,000 model tokens across the last 24 hours. Configure `AI_COMPANY_MAX_TASKS_PER_DAY` and `AI_COMPANY_DAILY_TOKEN_LIMIT` to change these limits.\n- Add `OPENAI_API_KEY` as a Northflank secret and restart the service to enable task execution and meeting generation. Without it, the employee directory and task queue remain available but AI work cannot run.\n- Employees have no access to broker credentials, customer passwords, payments, live order execution, or direct production deployment. Code changes require the normal reviewed GitHub deployment process.\n\n## Production deployment
- Python runtime is pinned by `.python-version` to 3.15.2.
- Buildpack startup uses `Procfile`; Docker deployment is also supported.
- Expose port 8080.
- Prefer a persistent PostgreSQL database through `DATABASE_URL`. SQLite is acceptable only when `DATA_DIR` points to a persistent mounted volume; the default local SQLite path is not production-durable.
- Configure a persistent random `SECRET_KEY` and `COOKIE_SECURE=true`. The public sentiment dashboard scans on demand and does not require the legacy market scheduler.
- The active AS AI Analyst Quant scanner runs on a staggered 15-minute schedule across all seven markets using public candle data; trade signals remain paper/manual and do not require an OpenAI API key. It uses public candle data and paper/manual signals only.
- `/ready` requires a durable database configuration (PostgreSQL or an explicitly configured `DATA_DIR` volume) and a persistent `SECRET_KEY`; no background market scheduler is required.
- Configure `ADMIN_EMAIL` and a unique `ADMIN_PASSWORD` (14+ characters) before first boot if first-admin provisioning is needed.
- Never commit or share secrets. Rotate credentials after any security incident and update them at the provider and deployment environment.

## Validation
GitHub Actions runs JavaScript syntax validation, dependency installation, Python compilation, backend regression tests, and route/static-asset smoke checks.

## Membership, Binance Pay and support
- Subscription durations: 1 month ($29), 2 months ($58), 3 months ($87), 6 months ($165.30, 5% discount), and 12 months ($313.20, 10% discount). A renewal extends from the later of the current expiry or the current time.
- Binance Pay is presented using the configured account UID. Set the deployment secret `BINANCE_PAY_UID` to the receiving account UID; if unset, the existing configured UID is retained. Checkout collects the transfer reference/TxID and remains pending until an administrator verifies receipt. No Binance merchant API credentials or automatic payment verification are configured.
- The admin console can grant any supported subscription duration to an existing registered email or to a user in the account list. Manual grants are audited and extend any current active term. Lifetime access remains available.
- A floating support widget answers common website, plan, payment, account and signal-navigation questions. Unmatched messages become support tickets; an administrator can reply in the console and the visitor can see the reply in chat. Anonymous visitors should provide an email if they want an offline response.
- The daily Arabic trading-education blog is independently scheduled for 03:07 Asia/Riyadh and publishes from a curated topic library without an OpenAI key. This is deterministic editorial automation, not an LLM, live market reporting or personalized investment advice. Published articles appear in the existing SEO pages and sitemap.
- Configure `ENABLE_AUTO_BLOG=true` (default) to run the daily publisher independently of market scans. Set `ENABLE_AUTO_BLOG=false` only for tests or intentional maintenance.
- Configure the administrator's email and a new unique password through Northflank secrets (`ADMIN_EMAIL`, `ADMIN_PASSWORD`); optionally set `ADMIN_USERNAME` for username login. Do not reuse a password posted in chat.
- The admin panel can save the official HTTPS contact link; the verified-style contact icon appears only after a destination is configured.
