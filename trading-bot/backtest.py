"""
Backtester — simulates the mean-reversion strategy on historical data.
Run this before going live to validate performance.

Usage: python3 backtest.py

Includes:
- SPY market regime filter (BULL/BEAR/MIXED)
- ATR-based volatility scoring
- Volume confirmation on entry
- Short selling in BEAR regime
- Time-based exit (MAX_HOLD_DAYS)
- News sentiment filter (skipped in backtest — historical news not available)
- Earnings filter (skipped in backtest — uses live calendar data)
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from config import (
    API_KEY, SECRET_KEY, WATCHLIST, SECTOR_MAP,
    MAX_POSITION_VALUE, MAX_POSITIONS,
    STOP_LOSS_PCT, TAKE_PROFIT_PCT
)
from strategy import compute_indicators, should_buy, should_sell, should_short, should_cover, score_opportunity
from market_regime import MA_FAST, MA_SLOW

data_client = StockHistoricalDataClient(API_KEY, SECRET_KEY)

BACKTEST_DAYS = 90
STARTING_CAPITAL = 200.0
MAX_HOLD_DAYS = 5


def fetch_history(symbol: str) -> pd.DataFrame:
    end = datetime.now()
    start = end - timedelta(days=BACKTEST_DAYS + 60)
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


def fetch_spy_daily() -> pd.DataFrame:
    end = datetime.now()
    start = end - timedelta(days=BACKTEST_DAYS + 80)
    request = StockBarsRequest(
        symbol_or_symbols="SPY",
        timeframe=TimeFrame.Day,
        start=start,
        end=end,
    )
    bars = data_client.get_stock_bars(request)
    df = bars.df
    if isinstance(df.index, pd.MultiIndex):
        df = df.xs("SPY", level=0)
    df = df.reset_index()
    df["ma_fast"] = df["close"].rolling(MA_FAST).mean()
    df["ma_slow"] = df["close"].rolling(MA_SLOW).mean()
    return df


def get_regime_for_date(spy_df: pd.DataFrame, date) -> dict:
    """Get SPY regime for a given date."""
    spy_to_date = spy_df[spy_df["timestamp"].dt.date <= date]
    if len(spy_to_date) < MA_SLOW:
        return {"regime": "BULL", "allow_longs": True, "allow_shorts": False, "size_factor": 1.0}

    row = spy_to_date.iloc[-1]
    spy_price = row["close"]
    ma_fast = row["ma_fast"]
    ma_slow = row["ma_slow"]

    if pd.isna(ma_fast) or pd.isna(ma_slow):
        return {"regime": "BULL", "allow_longs": True, "allow_shorts": False, "size_factor": 1.0}

    above_fast = spy_price > ma_fast
    above_slow = spy_price > ma_slow

    if above_fast and above_slow:
        return {"regime": "BULL", "allow_longs": True, "allow_shorts": False, "size_factor": 1.0}
    elif not above_fast and not above_slow:
        return {"regime": "BEAR", "allow_longs": False, "allow_shorts": True, "size_factor": 0.75}
    else:
        return {"regime": "MIXED", "allow_longs": True, "allow_shorts": False, "size_factor": 0.6}


def run_backtest():
    print(f"\n{'='*65}")
    print(f"  Mean-Reversion Backtest v2 | {BACKTEST_DAYS} days | ${STARTING_CAPITAL} capital")
    print(f"  Features: SPY regime filter | ATR scoring | Volume confirmation")
    print(f"            Short selling in BEAR | {MAX_HOLD_DAYS}-day time exit")
    print(f"{'='*65}\n")

    all_trades = []
    cash = STARTING_CAPITAL
    positions = {}  # symbol -> {qty, entry_price, entry_date, side: 'long'|'short'}

    # Fetch all data upfront
    print("Loading data...")
    data = {}
    for symbol in WATCHLIST:
        try:
            df = fetch_history(symbol)
            df = compute_indicators(df)
            data[symbol] = df
            print(f"  Loaded {symbol}: {len(df)} bars")
        except Exception as e:
            print(f"  Failed {symbol}: {e}")

    print("\nLoading SPY regime data...")
    spy_df = fetch_spy_daily()
    print(f"  SPY: {len(spy_df)} daily bars\n")

    # Get all trading days
    all_dates = sorted(set(
        date for df in data.values() for date in df["timestamp"].dt.date
    ))
    cutoff = all_dates[-BACKTEST_DAYS] if len(all_dates) > BACKTEST_DAYS else all_dates[0]
    sim_dates = [d for d in all_dates if d >= cutoff]

    print(f"Simulating {len(sim_dates)} trading days...\n")

    regime_counts = {"BULL": 0, "BEAR": 0, "MIXED": 0}

    for date in sim_dates:
        regime = get_regime_for_date(spy_df, date)
        regime_counts[regime["regime"]] += 1

        # --- Manage exits ---
        for symbol in list(positions.keys()):
            df = data.get(symbol)
            if df is None:
                continue
            df_to_date = df[df["timestamp"].dt.date <= date]
            if len(df_to_date) < 2:
                continue

            entry = positions[symbol]
            entry_price = entry["entry_price"]
            side = entry["side"]
            days_held = (date - entry["entry_date"]).days

            exit_triggered = False
            reason = ""

            # Time-based exit
            if days_held >= MAX_HOLD_DAYS:
                exit_triggered = True
                reason = f"TIME EXIT ({days_held}d)"
            elif side == "long":
                exit_triggered, reason = should_sell(df_to_date, entry_price)
            elif side == "short":
                exit_triggered, reason = should_cover(df_to_date, entry_price)

            if exit_triggered:
                exit_price = df_to_date.iloc[-1]["close"]
                qty = entry["qty"]

                if side == "long":
                    pnl = (exit_price - entry_price) * qty
                    pnl_pct = (exit_price - entry_price) / entry_price
                else:  # short: profit when price falls
                    pnl = (entry_price - exit_price) * qty
                    pnl_pct = (entry_price - exit_price) / entry_price

                cash += exit_price * qty if side == "long" else entry_price * qty + pnl

                all_trades.append({
                    "symbol": symbol,
                    "side": side,
                    "entry_date": entry["entry_date"],
                    "exit_date": date,
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "qty": qty,
                    "pnl": pnl,
                    "pnl_pct": pnl_pct,
                    "hold_days": days_held,
                    "reason": reason,
                    "win": pnl > 0,
                    "regime": entry["regime"],
                })
                del positions[symbol]

        # --- Scan for entries ---
        if len(positions) >= MAX_POSITIONS:
            continue

        # Sector count — enforce max 2 per sector to prevent clustering
        from collections import Counter
        held_sector_counts = Counter(SECTOR_MAP.get(sym, sym) for sym in positions)

        opportunities = []
        for symbol, df in data.items():
            if symbol in positions:
                continue
            df_to_date = df[df["timestamp"].dt.date <= date]
            if len(df_to_date) < 30:
                continue

            sector = SECTOR_MAP.get(symbol, symbol)
            if held_sector_counts.get(sector, 0) >= 2:
                continue  # already holding 2 in this sector

            price = df_to_date.iloc[-1]["close"]
            score = score_opportunity(df_to_date)

            if regime["allow_longs"] and should_buy(df_to_date):
                amount = min(MAX_POSITION_VALUE * regime["size_factor"], cash * 0.95)
                opportunities.append((score, symbol, price, "long", amount, sector))

            elif regime["allow_shorts"] and should_short(df_to_date):
                amount = min(MAX_POSITION_VALUE * regime["size_factor"], cash * 0.95)
                opportunities.append((score, symbol, price, "short", amount, sector))

        opportunities.sort(reverse=True)
        slots = MAX_POSITIONS - len(positions)

        from collections import Counter
        taken_sector_counts = Counter(held_sector_counts)
        for score, symbol, price, side, amount, sector in opportunities:
            if len(positions) >= MAX_POSITIONS or slots <= 0:
                break
            if taken_sector_counts.get(sector, 0) >= 2:
                continue
            qty = round(amount / price, 4)
            if qty <= 0 or cash < 1:
                continue

            cost = qty * price
            cash -= cost
            positions[symbol] = {
                "qty": qty,
                "entry_price": price,
                "entry_date": date,
                "side": side,
                "regime": regime["regime"],
            }
            taken_sector_counts[sector] = taken_sector_counts.get(sector, 0) + 1
            slots -= 1

    # --- Close remaining positions at last price ---
    for symbol, entry in positions.items():
        df = data.get(symbol)
        if df is not None and len(df) > 0:
            exit_price = df.iloc[-1]["close"]
            qty = entry["qty"]
            side = entry["side"]

            if side == "long":
                pnl = (exit_price - entry["entry_price"]) * qty
                pnl_pct = (exit_price - entry["entry_price"]) / entry["entry_price"]
            else:
                pnl = (entry["entry_price"] - exit_price) * qty
                pnl_pct = (entry["entry_price"] - exit_price) / entry["entry_price"]

            all_trades.append({
                "symbol": symbol,
                "side": side,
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
                "regime": entry["regime"],
            })

    # --- Results ---
    if not all_trades:
        print("No trades executed during backtest period.")
        return

    trades_df = pd.DataFrame(all_trades)
    total_trades = len(trades_df)
    wins = trades_df["win"].sum()
    win_rate = wins / total_trades * 100
    total_pnl = trades_df["pnl"].sum()
    final_equity = STARTING_CAPITAL + total_pnl
    avg_win = trades_df[trades_df["win"]]["pnl"].mean()
    avg_loss = trades_df[~trades_df["win"]]["pnl"].mean()
    avg_hold = trades_df["hold_days"].mean()

    long_trades = trades_df[trades_df["side"] == "long"]
    short_trades = trades_df[trades_df["side"] == "short"]

    print(f"{'='*65}")
    print(f"  BACKTEST RESULTS v2")
    print(f"{'='*65}")
    print(f"  Starting capital:  ${STARTING_CAPITAL:.2f}")
    print(f"  Final equity:      ${final_equity:.2f}")
    print(f"  Total P&L:         ${total_pnl:.2f} ({(final_equity/STARTING_CAPITAL-1)*100:.1f}%)")
    print(f"")
    print(f"  Total trades:      {total_trades} ({len(long_trades)} long / {len(short_trades)} short)")
    print(f"  Wins / Losses:     {int(wins)} / {total_trades - int(wins)}")
    print(f"  Win rate:          {win_rate:.1f}%")
    print(f"  Avg win:           ${avg_win:.2f}")
    print(f"  Avg loss:          ${avg_loss:.2f}")
    print(f"  Avg hold time:     {avg_hold:.1f} days")
    print(f"")
    print(f"  Market regime days: BULL={regime_counts['BULL']} | BEAR={regime_counts['BEAR']} | MIXED={regime_counts['MIXED']}")

    if len(long_trades) > 0:
        lwr = long_trades["win"].sum() / len(long_trades) * 100
        print(f"  Long win rate:     {lwr:.1f}% ({len(long_trades)} trades)")
    if len(short_trades) > 0:
        swr = short_trades["win"].sum() / len(short_trades) * 100
        print(f"  Short win rate:    {swr:.1f}% ({len(short_trades)} trades)")

    print(f"{'='*65}\n")

    print("Recent trades:")
    print(trades_df[["symbol","side","entry_date","exit_date","pnl","pnl_pct","reason","win","regime"]]
          .tail(20).to_string(index=False))

    trades_df.to_csv("logs/backtest_results.csv", index=False)
    print(f"\nFull results saved to logs/backtest_results.csv")


if __name__ == "__main__":
    import os
    os.makedirs("logs", exist_ok=True)
    run_backtest()
