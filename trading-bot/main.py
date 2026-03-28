#!/usr/bin/env python3
"""
Crypto Trading Bot - BTC-USD on Coinbase Advanced Trade
Paper trading mode by default. Runs every hour on the candle close.

Usage:
    python3 main.py              # run live loop
    python3 main.py --backtest   # backtest on recent data
    python3 main.py --status     # show portfolio status only
"""

import sys
import time
import logging
import yaml
from datetime import datetime

from exchange import CoinbaseClient
from strategy import get_signal
from portfolio import PaperPortfolio

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def run_once(client: CoinbaseClient, portfolio: PaperPortfolio, cfg: dict):
    """Single iteration: fetch data, evaluate signal, act."""
    pair = cfg["trading"]["pair"]
    strategy_cfg = cfg["strategy"]
    max_position_pct = cfg["trading"]["max_position_pct"]

    try:
        candles = client.get_candles(
            pair,
            granularity=strategy_cfg["candle_interval"],
            limit=100
        )
        current_price = float(candles[-1]["close"])
    except Exception as e:
        logger.error(f"Failed to fetch market data: {e}")
        return

    logger.info(f"BTC-USD: ${current_price:,.2f}")

    # Check stop loss / take profit first
    stop_reason = portfolio.check_stops(current_price)
    if stop_reason:
        portfolio.exit(current_price, stop_reason)
        print(portfolio.summary(current_price))
        return

    # Get strategy signal
    signal = get_signal(candles, strategy_cfg)
    logger.info(f"Signal: {signal.action} | {signal.reason} | RSI: {signal.rsi:.1f}")

    # Act on signal
    if signal.action == "BUY" and not portfolio.has_position():
        usd_to_spend = portfolio.cash * max_position_pct
        if usd_to_spend < 5:
            logger.warning("Not enough cash to trade (min $5)")
            return
        portfolio.enter(current_price, usd_to_spend, pair)
        print(portfolio.summary(current_price))

    elif signal.action == "SELL" and portfolio.has_position():
        portfolio.exit(current_price, signal.reason)
        print(portfolio.summary(current_price))

    else:
        if len(portfolio.trades) > 0 or portfolio.has_position():
            print(portfolio.summary(current_price))


def backtest(client: CoinbaseClient, cfg: dict):
    """Simple backtest using recent historical candles."""
    pair = cfg["trading"]["pair"]
    strategy_cfg = cfg["strategy"]
    capital = cfg["trading"]["starting_capital"]
    stop_pct = cfg["trading"]["stop_loss_pct"]
    tp_pct = cfg["trading"]["take_profit_pct"]

    logger.info("Running backtest on last 500 hours of BTC-USD data...")
    candles = client.get_candles(pair, granularity="ONE_HOUR", limit=500)

    portfolio = PaperPortfolio(capital, stop_pct, tp_pct)
    window = 30  # minimum candles before we start trading

    for i in range(window, len(candles)):
        window_candles = candles[:i]
        current_price = float(candles[i]["close"])

        stop_reason = portfolio.check_stops(current_price)
        if stop_reason:
            portfolio.exit(current_price, stop_reason)
            continue

        signal = get_signal(window_candles, strategy_cfg)

        if signal.action == "BUY" and not portfolio.has_position():
            usd = portfolio.cash * cfg["trading"]["max_position_pct"]
            if usd >= 5:
                portfolio.enter(current_price, usd, pair)

        elif signal.action == "SELL" and portfolio.has_position():
            portfolio.exit(current_price, signal.reason)

    # Close any open position at end
    if portfolio.has_position():
        last_price = float(candles[-1]["close"])
        portfolio.exit(last_price, "Backtest end")

    print("\n" + "="*40)
    print("      BACKTEST RESULTS")
    print("="*40)
    print(portfolio.summary(float(candles[-1]["close"])))

    if portfolio.trades:
        total_pnl = sum(t["pnl"] for t in portfolio.trades)
        avg_pnl = total_pnl / len(portfolio.trades)
        wins = [t for t in portfolio.trades if t["pnl"] > 0]
        losses = [t for t in portfolio.trades if t["pnl"] <= 0]
        win_rate = len(wins) / len(portfolio.trades) * 100

        print(f"\n  Win rate:   {win_rate:.1f}%")
        print(f"  Avg P&L:    ${avg_pnl:+.2f} per trade")
        if wins:
            print(f"  Avg win:    ${sum(t['pnl'] for t in wins)/len(wins):+.2f}")
        if losses:
            print(f"  Avg loss:   ${sum(t['pnl'] for t in losses)/len(losses):+.2f}")
        print(f"  Total P&L:  ${total_pnl:+.2f}")
    print("="*40)


def main():
    cfg = load_config()
    mode = cfg["trading"]["paper_mode"]
    logger.info(f"🤖 Trading Bot starting | Mode: {'PAPER' if mode else '🔴 LIVE'} | Pair: {cfg['trading']['pair']}")

    client = CoinbaseClient(
        api_key=cfg["coinbase"]["api_key"],
        api_secret=cfg["coinbase"]["api_secret"],
        paper_mode=mode,
    )

    # Backtest mode (no API keys needed for public candle data)
    if "--backtest" in sys.argv:
        backtest(client, cfg)
        return

    portfolio = PaperPortfolio(
        starting_capital=cfg["trading"]["starting_capital"],
        stop_loss_pct=cfg["trading"]["stop_loss_pct"],
        take_profit_pct=cfg["trading"]["take_profit_pct"],
    )

    # Status only
    if "--status" in sys.argv:
        try:
            candles = client.get_candles(cfg["trading"]["pair"], limit=1)
            price = float(candles[-1]["close"])
        except Exception:
            price = 0
        print(portfolio.summary(price))
        return

    # Main loop — runs every hour
    logger.info("Bot is running. Press Ctrl+C to stop.")
    while True:
        try:
            now = datetime.utcnow()
            logger.info(f"━━━ Tick @ {now.strftime('%Y-%m-%d %H:%M UTC')} ━━━")
            run_once(client, portfolio, cfg)

            # Sleep until next hour boundary (±30s)
            seconds_past = (now.minute * 60) + now.second
            sleep_for = 3600 - seconds_past + 30
            logger.info(f"Sleeping {sleep_for//60}m {sleep_for%60}s until next candle...")
            time.sleep(sleep_for)

        except KeyboardInterrupt:
            logger.info("Bot stopped by user.")
            break
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            logger.info("Retrying in 60 seconds...")
            time.sleep(60)


if __name__ == "__main__":
    main()
