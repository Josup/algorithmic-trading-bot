"""
Backtester — simulates the mean-reversion strategy on historical data.
Run this before going live to validate performance.

Usage: python3 backtest.py

Includes:
- ATR-based volatility scoring (active)
- News sentiment filter (skipped in backtest — historical news not available)
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from config import (
    API_KEY, SECRET_KEY, WATCHLIST,
    MAX_POSITION_VALUE, MAX_POSITIONS,
    STOP_LOSS_PCT, TAKE_PROFIT_PCT
)
from strategy import compute_indicators, should_buy, should_sell, score_opportunity

data_client = StockHistoricalDataClient(API_KEY, SECRET_KEY)

BACKTEST_DAYS = 90  # 90 days on hourly bars = ~585 bars per stock
STARTING_CAPITAL = 200.0


def fetch_history(symbol: str) -> pd.DataFrame:
    end = datetime.now()
    start = end - timedelta(days=BACKTEST_DAYS + 30)  # extra for indicator warmup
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
    return df.reset_index()


def run_backtest():
    print(f"\n{'='*60}")
    print(f"  Mean-Reversion Backtest | {BACKTEST_DAYS} days | ${STARTING_CAPITAL} capital")
    print(f"{'='*60}\n")

    all_trades = []
    cash = STARTING_CAPITAL
    positions = {}  # symbol -> {qty, entry_price, entry_date}

    # Fetch all data upfront
    data = {}
    for symbol in WATCHLIST:
        try:
            df = fetch_history(symbol)
            df = compute_indicators(df)
            data[symbol] = df
            print(f"  Loaded {symbol}: {len(df)} bars")
        except Exception as e:
            print(f"  Failed {symbol}: {e}")

    # Get all trading days
    all_dates = sorted(set(
        date for df in data.values() for date in df["timestamp"].dt.date
    ))
    # Only simulate last BACKTEST_DAYS
    cutoff = all_dates[-BACKTEST_DAYS] if len(all_dates) > BACKTEST_DAYS else all_dates[0]
    sim_dates = [d for d in all_dates if d >= cutoff]

    print(f"\nSimulating {len(sim_dates)} trading days...\n")

    for date in sim_dates:
        # Check exits
        for symbol in list(positions.keys()):
            df = data.get(symbol)
            if df is None:
                continue
            df_to_date = df[df["timestamp"].dt.date <= date]
            if len(df_to_date) < 2:
                continue

            entry = positions[symbol]
            sell, reason = should_sell(df_to_date, entry["entry_price"])

            if sell:
                exit_price = df_to_date.iloc[-1]["close"]
                qty = entry["qty"]
                pnl = (exit_price - entry["entry_price"]) * qty
                pnl_pct = (exit_price - entry["entry_price"]) / entry["entry_price"]
                hold_days = (date - entry["entry_date"]).days
                cash += exit_price * qty

                all_trades.append({
                    "symbol": symbol,
                    "entry_date": entry["entry_date"],
                    "exit_date": date,
                    "entry_price": entry["entry_price"],
                    "exit_price": exit_price,
                    "qty": qty,
                    "pnl": pnl,
                    "pnl_pct": pnl_pct,
                    "hold_days": hold_days,
                    "reason": reason,
                    "win": pnl > 0,
                })
                del positions[symbol]

        # Check entries
        if len(positions) < MAX_POSITIONS:
            opportunities = []
            for symbol, df in data.items():
                if symbol in positions:
                    continue
                df_to_date = df[df["timestamp"].dt.date <= date]
                if len(df_to_date) < 30:
                    continue
                if should_buy(df_to_date):
                    score = score_opportunity(df_to_date)
                    price = df_to_date.iloc[-1]["close"]
                    opportunities.append((score, symbol, price))

            opportunities.sort(reverse=True)
            slots = MAX_POSITIONS - len(positions)

            for score, symbol, price in opportunities[:slots]:
                amount = min(MAX_POSITION_VALUE, cash * 0.95)
                qty = round(amount / price, 4)  # fractional shares
                if qty <= 0 or cash < 1:
                    continue
                cost = qty * price
                cash -= cost
                positions[symbol] = {
                    "qty": qty,
                    "entry_price": price,
                    "entry_date": date,
                }

    # Close remaining positions at last price
    for symbol, entry in positions.items():
        df = data.get(symbol)
        if df is not None and len(df) > 0:
            exit_price = df.iloc[-1]["close"]
            qty = entry["qty"]
            pnl = (exit_price - entry["entry_price"]) * qty
            pnl_pct = (exit_price - entry["entry_price"]) / entry["entry_price"]
            all_trades.append({
                "symbol": symbol,
                "entry_date": entry["entry_date"],
                "exit_date": sim_dates[-1],
                "entry_price": entry["entry_price"],
                "exit_price": exit_price,
                "qty": qty,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "hold_days": (sim_dates[-1] - entry["entry_date"]).days,
                "reason": "END OF TEST",
                "win": pnl > 0,
            })

    # Results
    if not all_trades:
        print("No trades executed during backtest period.")
        return

    trades_df = pd.DataFrame(all_trades)
    total_trades = len(trades_df)
    wins = trades_df["win"].sum()
    losses = total_trades - wins
    win_rate = wins / total_trades * 100
    total_pnl = trades_df["pnl"].sum()
    final_equity = STARTING_CAPITAL + total_pnl
    avg_win = trades_df[trades_df["win"]]["pnl"].mean()
    avg_loss = trades_df[~trades_df["win"]]["pnl"].mean()
    avg_hold = trades_df["hold_days"].mean()

    print(f"{'='*60}")
    print(f"  BACKTEST RESULTS")
    print(f"{'='*60}")
    print(f"  Starting capital:  ${STARTING_CAPITAL:.2f}")
    print(f"  Final equity:      ${final_equity:.2f}")
    print(f"  Total P&L:         ${total_pnl:.2f} ({(final_equity/STARTING_CAPITAL-1)*100:.1f}%)")
    print(f"")
    print(f"  Total trades:      {total_trades}")
    print(f"  Wins:              {wins}")
    print(f"  Losses:            {losses}")
    print(f"  Win rate:          {win_rate:.1f}%")
    print(f"")
    print(f"  Avg win:           ${avg_win:.2f}")
    print(f"  Avg loss:          ${avg_loss:.2f}")
    print(f"  Avg hold time:     {avg_hold:.1f} days")
    print(f"{'='*60}\n")

    print("Recent trades:")
    print(trades_df[["symbol","entry_date","exit_date","pnl","pnl_pct","reason","win"]]
          .tail(20).to_string(index=False))

    trades_df.to_csv("logs/backtest_results.csv", index=False)
    print(f"\nFull results saved to logs/backtest_results.csv")


if __name__ == "__main__":
    import os
    os.makedirs("logs", exist_ok=True)
    run_backtest()
