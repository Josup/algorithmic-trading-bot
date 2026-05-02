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
- **Updated 2026-05-02:** Disabled time-based exits, tightened stop loss to 3.5%
- Backtest (Dec 2025 - Mar 2026): 72.9% win rate, 48 trades, -$0.44 total (breakeven)
  - BULL regime: 74.4% win rate
  - Best exit signal: BB mid crossing (89.5% win rate)
  - Problem: Time exits have 37.5% win rate (DISABLED)
  - Problem: Profit factor 0.36x (avg loss 2.7x avg win) — next: test tighter TP
- Live trading (Apr 28-May 1): 4/4 filled trades, +$72.80, 1.74% avg return
- Status: PAPER TRADING → Ready for $1-2K live deployment (after 8-12 week validation)
- Bot process runs in WSL — PC must stay on
- Pre-live TODO: monitor live results, build dashboard, migrate to VPS
- Alpaca keys in `trading-bot/.env`
- Cron monitor set up: notifies on trades during market hours via Telegram + webchat
- Telegram: @JewTradingBot | token + chat ID in `trading-bot/.env` | Josh's chat ID: 1652522045

## Lessons Learned
- Crypto momentum bot had 20% win rate in bear market — momentum fails when trend is down
- Mean-reversion works better in choppy/bear conditions
- Energy sector (XLE, XOM, CVX, COP, SLB) has geopolitical tailwind as of March 2026
- Keep speculative/junk stocks OFF the watchlist — they collapse, not bounce
