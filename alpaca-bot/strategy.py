"""
Strategy: RSI Reversal with Trend Confirmation

Key improvements over v1:
- Trend filter: only buy when price is above 50-period MA (no fighting macro downtrend)
- RSI reversal: wait for RSI to turn UP from oversold (confirms bounce, not falling knife)
- Wider take profit (9%) vs stop loss (3%) = 3:1 risk/reward
- Sell on RSI overbought OR MA momentum cross

Based on "151 Trading Strategies" (Kakushadze & Serur):
- Strategy #14: RSI mean reversion with trend filter
- Strategy #22: Moving average momentum confirmation
"""

import pandas as pd
import numpy as np
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Signal:
    action: str        # 'BUY', 'SELL', 'HOLD'
    reason: str
    rsi: float
    fast_ma: float
    slow_ma: float
    price: float


def candles_to_df(candles: list) -> pd.DataFrame:
    rows = []
    for c in candles:
        rows.append({
            "timestamp": int(c["start"]),
            "open":   float(c["open"]),
            "high":   float(c["high"]),
            "low":    float(c["low"]),
            "close":  float(c["close"]),
            "volume": float(c["volume"]),
        })
    return pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def compute_signals(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rsi_period = cfg.get("rsi_period", 14)
    ma_fast    = cfg.get("ma_fast", 9)
    ma_slow    = cfg.get("ma_slow", 21)
    ma_trend   = cfg.get("ma_trend", 50)

    df["rsi"]      = compute_rsi(df["close"], rsi_period)
    df["ma_fast"]  = df["close"].ewm(span=ma_fast,  adjust=False).mean()
    df["ma_slow"]  = df["close"].ewm(span=ma_slow,  adjust=False).mean()
    df["ma_trend"] = df["close"].ewm(span=ma_trend, adjust=False).mean()
    return df


def get_signal(candles: list, cfg: dict) -> Signal:
    min_candles = cfg.get("rsi_period", 14) + cfg.get("ma_trend", 50) + 5
    if len(candles) < min_candles:
        return Signal("HOLD", "Not enough data", 50, 0, 0, 0)

    df = candles_to_df(candles)
    df = compute_signals(df, cfg)

    # Need at least 3 candles for RSI direction
    last  = df.iloc[-1]
    prev  = df.iloc[-2]
    prev2 = df.iloc[-3]

    rsi       = last["rsi"]
    fast_ma   = last["ma_fast"]
    slow_ma   = last["ma_slow"]
    trend_ma  = last["ma_trend"]
    price     = last["close"]

    rsi_oversold   = cfg.get("rsi_oversold", 38)
    rsi_overbought = cfg.get("rsi_overbought", 62)

    # Trend states
    above_trend = price > trend_ma          # price above 50 MA = macro uptrend
    uptrend     = fast_ma > slow_ma         # short-term uptrend
    downtrend   = fast_ma < slow_ma

    # RSI direction — is it turning up from oversold?
    rsi_turning_up = (rsi > prev["rsi"]) and (prev["rsi"] <= prev2["rsi"])
    rsi_turning_dn = (rsi < prev["rsi"])

    # MA bearish crossover
    ma_cross_down = prev["ma_fast"] >= prev["ma_slow"] and fast_ma < slow_ma

    # ── BUY CONDITIONS ────────────────────────────────────────────────────────
    # Primary: RSI turning up from oversold AND price in macro uptrend
    if rsi < rsi_oversold and rsi_turning_up and above_trend:
        return Signal("BUY",
                      f"RSI reversal from oversold ({rsi:.1f}↑) + above trend MA",
                      rsi, fast_ma, slow_ma, price)

    # Secondary: RSI turning up from oversold + short-term uptrend (relax trend filter slightly)
    if rsi < rsi_oversold and rsi_turning_up and uptrend:
        return Signal("BUY",
                      f"RSI reversal ({rsi:.1f}↑) + short uptrend",
                      rsi, fast_ma, slow_ma, price)

    # ── SELL CONDITIONS ───────────────────────────────────────────────────────
    if rsi > rsi_overbought:
        return Signal("SELL", f"RSI overbought ({rsi:.1f})", rsi, fast_ma, slow_ma, price)

    if ma_cross_down:
        return Signal("SELL", "MA bearish crossover", rsi, fast_ma, slow_ma, price)

    trend = "up" if uptrend else "down"
    macro = "above" if above_trend else "below"
    return Signal("HOLD",
                  f"No signal | RSI: {rsi:.1f} | trend: {trend} | macro: {macro} 50MA",
                  rsi, fast_ma, slow_ma, price)
