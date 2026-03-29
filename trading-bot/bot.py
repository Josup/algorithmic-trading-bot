"""
Main trading bot — connects to Alpaca, runs the mean-reversion strategy.
Runs on a schedule during market hours (and 24/7 for monitoring).
"""

import time
import logging
from datetime import datetime, timedelta
import pandas as pd
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest, GetAssetsRequest
from alpaca.trading.enums import OrderSide, TimeInForce, AssetClass
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
import schedule

from config import (
    API_KEY, SECRET_KEY, BASE_URL,
    WATCHLIST, MAX_POSITION_VALUE, MAX_POSITIONS, LOOKBACK_DAYS
)
from strategy import compute_indicators, should_buy, should_sell, score_opportunity, get_atr_pct
from news import get_news_sentiment

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/bot.log")
    ]
)
log = logging.getLogger(__name__)

# Alpaca clients
trade_client = TradingClient(API_KEY, SECRET_KEY, paper=True)
data_client = StockHistoricalDataClient(API_KEY, SECRET_KEY)


def get_bars(symbol: str, days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """Fetch historical daily bars for a symbol."""
    end = datetime.now()
    start = end - timedelta(days=days)

    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Hour,
        start=start,
        end=end,
    )
    bars = data_client.get_stock_bars(request)
    df = bars.df

    if isinstance(df.index, pd.MultiIndex):
        df = df.xs(symbol, level=0)

    df = df.rename(columns={
        "open": "open", "high": "high", "low": "low",
        "close": "close", "volume": "volume"
    })
    return df


def get_account():
    return trade_client.get_account()


def get_positions() -> dict:
    """Return current open positions as {symbol: position}."""
    positions = trade_client.get_all_positions()
    return {p.symbol: p for p in positions}


def get_buying_power() -> float:
    account = get_account()
    return float(account.cash)


def place_buy(symbol: str, price: float):
    """Place a market buy order sized to MAX_POSITION_VALUE."""
    buying_power = get_buying_power()
    amount = min(MAX_POSITION_VALUE, buying_power * 0.95)

    if amount < 1:
        log.warning(f"Not enough buying power for {symbol}: ${buying_power:.2f}")
        return

    qty = round(amount / price, 4)  # fractional shares
    if qty <= 0:
        log.warning(f"Could not compute qty for {symbol} @ ${price:.2f}")
        return

    order = MarketOrderRequest(
        symbol=symbol,
        qty=qty,
        side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY,
    )
    result = trade_client.submit_order(order)
    log.info(f"BUY {qty} shares of {symbol} @ ~${price:.2f} | Order: {result.id}")
    return result


def place_sell(symbol: str, qty: float, reason: str):
    """Place a market sell order."""
    order = MarketOrderRequest(
        symbol=symbol,
        qty=int(qty),
        side=OrderSide.SELL,
        time_in_force=TimeInForce.DAY,
    )
    result = trade_client.submit_order(order)
    log.info(f"SELL {int(qty)} shares of {symbol} | Reason: {reason} | Order: {result.id}")
    return result


def is_market_open() -> bool:
    clock = trade_client.get_clock()
    return clock.is_open


def run_strategy():
    """Main strategy loop — scan watchlist, manage positions."""
    log.info("--- Running strategy scan ---")

    if not is_market_open():
        log.info("Market closed. Skipping scan.")
        return

    positions = get_positions()
    num_positions = len(positions)

    # --- Check exits on existing positions ---
    for symbol, pos in positions.items():
        try:
            df = get_bars(symbol)
            df = compute_indicators(df)
            entry_price = float(pos.avg_entry_price)
            qty = float(pos.qty)

            sell, reason = should_sell(df, entry_price)
            if sell:
                place_sell(symbol, qty, reason)
                num_positions -= 1
        except Exception as e:
            log.error(f"Error checking exit for {symbol}: {e}")

    # --- Scan for entries ---
    if num_positions >= MAX_POSITIONS:
        log.info(f"At max positions ({MAX_POSITIONS}). No new entries.")
        return

    opportunities = []
    for symbol in WATCHLIST:
        if symbol in positions:
            continue
        try:
            df = get_bars(symbol)
            df = compute_indicators(df)

            if should_buy(df):
                score = score_opportunity(df)
                price = df.iloc[-1]["close"]
                atr_pct = get_atr_pct(df)

                # News sentiment filter — skip if strongly negative news
                sentiment = get_news_sentiment(symbol, API_KEY, SECRET_KEY)
                if not sentiment["ok_to_buy"]:
                    log.info(f"  SKIPPED {symbol} — bearish news (score={sentiment['score']:.2f}, {sentiment['articles']} articles)")
                    continue

                opportunities.append((score, symbol, price, df, sentiment))
                log.info(
                    f"  Signal: {symbol} | Score: {score} | RSI: {df.iloc[-1]['rsi']:.1f} | "
                    f"ATR%: {atr_pct:.2f}% | News: {sentiment['verdict']} | Price: ${price:.2f}"
                )
        except Exception as e:
            log.error(f"Error scanning {symbol}: {e}")

    # Sort by score, take best opportunities
    opportunities.sort(reverse=True)
    slots = MAX_POSITIONS - num_positions

    for score, symbol, price, df, sentiment in opportunities[:slots]:
        log.info(f"Entering: {symbol} (score={score}, news={sentiment['verdict']})")
        place_buy(symbol, price)


def run_status():
    """Log account status."""
    account = get_account()
    positions = get_positions()
    log.info(f"Account | Cash: ${float(account.cash):.2f} | "
             f"Portfolio: ${float(account.portfolio_value):.2f} | "
             f"P&L: ${float(account.equity) - float(account.last_equity):.2f} today")
    for symbol, pos in positions.items():
        pnl = float(pos.unrealized_pl)
        pnl_pct = float(pos.unrealized_plpc) * 100
        log.info(f"  {symbol}: {pos.qty} shares | P&L: ${pnl:.2f} ({pnl_pct:.1f}%)")


if __name__ == "__main__":
    import os
    os.makedirs("logs", exist_ok=True)

    log.info("=== Trading Bot Started ===")
    run_status()

    # Schedule: scan every 30 min during market hours, status every hour
    schedule.every(30).minutes.do(run_strategy)
    schedule.every(1).hours.do(run_status)

    # Run immediately on start
    run_strategy()

    while True:
        schedule.run_pending()
        time.sleep(60)
