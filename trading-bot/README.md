# 🤖 Crypto Trading Bot

BTC-USD momentum + RSI strategy on Coinbase Advanced Trade.
Paper trading by default — no real money at risk.

## Setup

1. Install dependencies:
   ```
   pip3 install -r requirements.txt
   ```

2. Add your Coinbase API keys to `config.yaml`:
   ```yaml
   coinbase:
     api_key: "your-key-here"
     api_secret: "your-secret-here"
   ```
   Get keys at: coinbase.com → Settings → API
   Required permissions: View, Trade

3. Keep `paper_mode: true` until you're confident.

## Usage

```bash
# Run backtest on recent data (no API keys needed)
python3 main.py --backtest

# Check current portfolio status
python3 main.py --status

# Start the live paper trading bot
python3 main.py
```

## Strategy

**RSI + Moving Average Momentum**
- Buys when RSI < 35 AND fast MA > slow MA (oversold dip in an uptrend)
- Sells when RSI > 65 OR MA crossover turns bearish
- 3% stop loss, 6% take profit (2:1 risk/reward)
- Max 25% of capital per trade

## Files

| File | Purpose |
|------|---------|
| `config.yaml` | All settings (API keys, strategy params) |
| `main.py` | Entry point, main loop |
| `exchange.py` | Coinbase API client |
| `strategy.py` | Signal generation |
| `portfolio.py` | Paper trade tracking, P&L |
| `bot.log` | Trade log |
| `portfolio_state.json` | Persistent state across restarts |

## ⚠️ Warnings

- Never commit `config.yaml` to git (contains API keys)
- Test with backtest before running live
- Paper trade for at least a week before going live
- Past performance does not guarantee future results
