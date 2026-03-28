# 🤖 Alpaca Stock Trading Bot

Trades SPY, QQQ, AAPL using RSI reversal + trend confirmation.
Paper trading by default via Alpaca's free paper account.

## Setup

1. Create a free Alpaca account: **alpaca.markets**
   - Click "Create Account" → verify email
   - Go to **Paper Trading** section
   - Click "Your API Keys" → Generate new keys
   - Copy the Key ID and Secret Key

2. Add keys to `config.yaml`:
   ```yaml
   alpaca:
     api_key: "your-key-id"
     api_secret: "your-secret-key"
   ```

3. Install dependencies:
   ```
   pip3 install -r requirements.txt
   ```

## Usage

```bash
# Backtest on recent data
python3 main.py --backtest

# Check signals + portfolio status
python3 main.py --status

# Start paper trading bot
python3 main.py
```

## Strategy

**RSI Reversal + Trend Confirmation**
- Buys when RSI turns upward from oversold (<35) above the 50-period MA
- Sells when RSI overbought (>65) or bearish MA crossover
- 2% stop loss, 6% take profit
- Trades SPY, QQQ, AAPL — one position per symbol at a time

## Key Advantages over Crypto

- US stocks trend upward long-term
- Market hours = less overnight risk
- No fees on Alpaca (commission-free)
- SPY/QQQ are highly liquid with clean trends

## Files

| File | Purpose |
|------|---------|
| `config.yaml` | Settings + API keys |
| `main.py` | Entry point |
| `exchange.py` | Alpaca API client |
| `strategy.py` | Signal generation |
| `portfolio.py` | Position + P&L tracking |
| `bot.log` | Trade log |
| `portfolio_state.json` | Persistent state |
