# MEMORY.md — Jarvis Long-Term Memory

## Josh
- Name: Josh
- Timezone: America/New_York (EDT)
- PC: DESKTOP-PJPO9R7, running WSL/Ubuntu

## Active Projects

### Trading Bot (started 2026-03-28)
- Mean-reversion swing trading bot, Alpaca paper trading
- Files: `trading-bot/` in workspace
- Strategy: RSI + Bollinger Bands, energy sector + quality stocks
- Backtest: 64.3% win rate, +8.6% annual return on $200
- Status: PAPER TRADING (started 2026-03-28, run for 2-4 weeks before going live)
- Bot process runs in WSL — PC must stay on
- Pre-live TODO: build local web dashboard, migrate to VPS for 24/7 uptime
- Alpaca keys in `trading-bot/.env`
- Cron monitor set up: notifies on trades during market hours via Telegram + webchat
- Telegram: @JewTradingBot | token + chat ID in `trading-bot/.env` | Josh's chat ID: 1652522045

## Lessons Learned
- Crypto momentum bot had 20% win rate in bear market — momentum fails when trend is down
- Mean-reversion works better in choppy/bear conditions
- Energy sector (XLE, XOM, CVX, COP, SLB) has geopolitical tailwind as of March 2026
- Keep speculative/junk stocks OFF the watchlist — they collapse, not bounce
