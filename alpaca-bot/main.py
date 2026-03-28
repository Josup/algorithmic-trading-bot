#!/usr/bin/env python3
"""
Alpaca Stock Trading Bot
Trades SPY, QQQ, AAPL using RSI reversal + trend confirmation.

Usage:
    python3 main.py              # live paper trading loop
    python3 main.py --backtest   # backtest on recent data
    python3 main.py --status     # show portfolio + current signals
"""

import sys
import time
import logging
import yaml
from datetime import datetime, timezone

from exchange import AlpacaClient
from strategy import get_signal
from portfolio import Portfolio

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger(__name__)


def load_config(path="config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def run_once(client: AlpacaClient, portfolio: Portfolio, cfg: dict):
    """Single tick: check all symbols, act on signals."""
    symbols   = cfg["trading"]["symbols"]
    strat_cfg = cfg["strategy"]
    max_pct   = cfg["trading"]["max_position_pct"]

    # Check market hours
    if not client.is_market_open():
        logger.info("Market is closed — skipping tick.")
        return

    prices = {}
    for symbol in symbols:
        try:
            price = client.get_price(symbol)
            prices[symbol] = price
        except Exception as e:
            logger.error(f"Could not get price for {symbol}: {e}")
            continue

        # Check stop loss / take profit first
        stop_reason = portfolio.check_stops(symbol, price)
        if stop_reason:
            client.place_sell(symbol)
            portfolio.exit(symbol, price, stop_reason)
            print(portfolio.summary(prices))
            continue

        # Fetch candles and get signal
        try:
            candles = client.get_candles(symbol, timeframe=strat_cfg["timeframe"], limit=100)
        except Exception as e:
            logger.error(f"Could not fetch candles for {symbol}: {e}")
            continue

        signal = get_signal(candles, strat_cfg)
        logger.info(f"{symbol} @ ${price:.2f} | {signal.action} | {signal.reason}")

        if signal.action == "BUY" and not portfolio.has_position(symbol):
            usd = portfolio.cash * max_pct
            if usd < 1:
                logger.warning(f"Not enough cash to buy {symbol}")
                continue
            client.place_buy(symbol, usd)
            portfolio.enter(symbol, price, usd)
            print(portfolio.summary(prices))

        elif signal.action == "SELL" and portfolio.has_position(symbol):
            client.place_sell(symbol)
            portfolio.exit(symbol, price, signal.reason)
            print(portfolio.summary(prices))

    if portfolio.any_position() or portfolio.trades:
        print(portfolio.summary(prices))


def backtest(client: AlpacaClient, cfg: dict):
    """Backtest on recent historical data for all symbols."""
    symbols   = cfg["trading"]["symbols"]
    strat_cfg = cfg["strategy"]
    capital   = cfg["trading"]["starting_capital"]
    stop_pct  = cfg["trading"]["stop_loss_pct"]
    tp_pct    = cfg["trading"]["take_profit_pct"]
    max_pct   = cfg["trading"]["max_position_pct"]

    logger.info(f"Backtesting {symbols} on last ~500 hourly bars...")
    portfolio = Portfolio(capital, stop_pct, tp_pct)

    for symbol in symbols:
        logger.info(f"--- {symbol} ---")
        try:
            candles = client.get_candles(symbol, timeframe=strat_cfg["timeframe"], limit=500)
        except Exception as e:
            logger.error(f"Could not fetch {symbol}: {e}")
            continue

        window = 60
        for i in range(window, len(candles)):
            price = float(candles[i]["close"])
            prices = {symbol: price}

            stop_reason = portfolio.check_stops(symbol, price)
            if stop_reason:
                portfolio.exit(symbol, price, stop_reason)
                continue

            signal = get_signal(candles[:i], strat_cfg)

            if signal.action == "BUY" and not portfolio.has_position(symbol):
                usd = portfolio.cash * max_pct
                if usd >= 1:
                    portfolio.enter(symbol, price, usd)

            elif signal.action == "SELL" and portfolio.has_position(symbol):
                portfolio.exit(symbol, price, signal.reason)

        # Close any open position at end
        if portfolio.has_position(symbol):
            last_price = float(candles[-1]["close"])
            portfolio.exit(symbol, last_price, "Backtest end")

    last_prices = {s: float(client.get_candles(s, limit=1)[-1]["close"]) for s in symbols}

    print("\n" + "="*40)
    print("       BACKTEST RESULTS")
    print("="*40)
    print(portfolio.summary(last_prices))

    if portfolio.trades:
        total_pnl = sum(t["pnl"] for t in portfolio.trades)
        wins   = [t for t in portfolio.trades if t["pnl"] > 0]
        losses = [t for t in portfolio.trades if t["pnl"] <= 0]
        win_rate = len(wins) / len(portfolio.trades) * 100

        print(f"\n  Win rate:    {win_rate:.1f}%")
        print(f"  Total P&L:   ${total_pnl:+.2f}")
        print(f"  Avg P&L:     ${total_pnl/len(portfolio.trades):+.2f} per trade")
        if wins:
            print(f"  Avg win:     ${sum(t['pnl'] for t in wins)/len(wins):+.2f}")
        if losses:
            print(f"  Avg loss:    ${sum(t['pnl'] for t in losses)/len(losses):+.2f}")

        print("\n  Recent trades:")
        for t in portfolio.trades[-8:]:
            emoji = "✅" if t["pnl"] > 0 else "❌"
            print(f"    {emoji} {t['symbol']} | {t['pnl_pct']:+.1f}% | {t['reason']}")
    print("="*40)


def main():
    cfg = load_config()
    paper = cfg["alpaca"]["paper"]
    logger.info(f"🤖 Alpaca Bot | Mode: {'PAPER' if paper else '🔴 LIVE'} | "
                f"Symbols: {cfg['trading']['symbols']}")

    client = AlpacaClient(
        api_key=cfg["alpaca"]["api_key"],
        api_secret=cfg["alpaca"]["api_secret"],
        paper=paper,
    )

    if "--backtest" in sys.argv:
        backtest(client, cfg)
        return

    portfolio = Portfolio(
        starting_capital=cfg["trading"]["starting_capital"],
        stop_loss_pct=cfg["trading"]["stop_loss_pct"],
        take_profit_pct=cfg["trading"]["take_profit_pct"],
    )

    if "--status" in sys.argv:
        prices = {}
        for sym in cfg["trading"]["symbols"]:
            try:
                prices[sym] = client.get_price(sym)
                candles = client.get_candles(sym, limit=100)
                sig = get_signal(candles, cfg["strategy"])
                logger.info(f"{sym} @ ${prices[sym]:.2f} | Signal: {sig.action} | {sig.reason}")
            except Exception as e:
                logger.error(f"{sym}: {e}")
        print(portfolio.summary(prices))
        return

    # Main loop — checks every hour
    logger.info("Bot running. Press Ctrl+C to stop.")
    while True:
        try:
            now = datetime.now(timezone.utc)
            logger.info(f"━━━ Tick @ {now.strftime('%Y-%m-%d %H:%M UTC')} ━━━")
            run_once(client, portfolio, cfg)

            # Sleep until next hour + 2 min (let candle fully close)
            seconds_past = (now.minute * 60) + now.second
            sleep_for = 3600 - seconds_past + 120
            logger.info(f"Sleeping {sleep_for//60}m until next candle...")
            time.sleep(sleep_for)

        except KeyboardInterrupt:
            logger.info("Bot stopped.")
            break
        except Exception as e:
            logger.error(f"Error: {e}", exc_info=True)
            logger.info("Retrying in 60s...")
            time.sleep(60)


if __name__ == "__main__":
    main()
