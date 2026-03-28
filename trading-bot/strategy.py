"""
Mean-Reversion Swing Trading Strategy
Based on: Kakushadze & Serur (2018) - Strategy 3.9

Logic:
- Stock drops significantly below its mean (oversold RSI + below lower Bollinger Band)
- We buy expecting a bounce back toward the mean
- Exit when price recovers (RSI overbought or take profit / stop loss hit)
"""

import pandas as pd
import numpy as np
import ta
from config import RSI_PERIOD, RSI_OVERSOLD, RSI_OVERBOUGHT, BB_PERIOD, BB_STD


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add RSI and Bollinger Bands to a price DataFrame."""
    df = df.copy()

    # RSI
    df["rsi"] = ta.momentum.RSIIndicator(
        close=df["close"], window=RSI_PERIOD
    ).rsi()

    # Bollinger Bands
    bb = ta.volatility.BollingerBands(
        close=df["close"], window=BB_PERIOD, window_dev=BB_STD
    )
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_mid"] = bb.bollinger_mavg()

    return df


def should_buy(df: pd.DataFrame) -> bool:
    """
    Buy signal:
    - RSI below oversold threshold
    - Price at or below lower Bollinger Band
    - RSI turning up (momentum recovering)
    - Price above 50-day MA (trend filter — dip, not collapse)
    """
    if len(df) < 55:
        return False

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    rsi_oversold = latest["rsi"] < RSI_OVERSOLD
    # Price near or below lower BB (within 1% counts)
    below_bb = latest["close"] <= latest["bb_lower"] * 1.01
    # RSI turning up (momentum starting to recover)
    rsi_turning = latest["rsi"] > prev["rsi"]
    # Trend filter: price above 50-day MA (long-term uptrend)
    ma50 = df["close"].rolling(50).mean().iloc[-1]
    above_trend = latest["close"] > ma50 * 0.92  # allow 8% below MA

    return rsi_oversold and below_bb and rsi_turning and above_trend


def should_sell(df: pd.DataFrame, entry_price: float) -> tuple[bool, str]:
    """
    Sell signal - returns (should_sell, reason):
    - RSI overbought (mean restored)
    - Price crossed back above middle BB
    - Stop loss hit
    - Take profit hit
    """
    from config import STOP_LOSS_PCT, TAKE_PROFIT_PCT

    latest = df.iloc[-1]
    current_price = latest["close"]

    pct_change = (current_price - entry_price) / entry_price

    if pct_change <= -STOP_LOSS_PCT:
        return True, f"STOP LOSS ({pct_change:.1%})"

    if pct_change >= TAKE_PROFIT_PCT:
        return True, f"TAKE PROFIT ({pct_change:.1%})"

    if latest["rsi"] >= RSI_OVERBOUGHT:
        return True, f"RSI overbought ({latest['rsi']:.1f})"

    if current_price >= latest["bb_mid"]:
        return True, "Price crossed above BB mid (mean restored)"

    return False, ""


def score_opportunity(df: pd.DataFrame) -> float:
    """
    Score a potential buy from 0-100.
    Higher = stronger mean-reversion setup.
    Used to rank watchlist when we can only take limited positions.
    """
    if len(df) < BB_PERIOD + 5:
        return 0

    latest = df.iloc[-1]

    rsi = latest["rsi"]
    price = latest["close"]
    bb_lower = latest["bb_lower"]
    bb_mid = latest["bb_mid"]

    if pd.isna(rsi) or pd.isna(bb_lower):
        return 0

    # How far below BB lower (as % of BB width)
    bb_width = bb_mid - bb_lower
    bb_score = max(0, (bb_lower - price) / bb_width * 50) if bb_width > 0 else 0

    # How oversold RSI is (30 = 0 pts, 10 = 50 pts)
    rsi_score = max(0, (RSI_OVERSOLD - rsi) / RSI_OVERSOLD * 50)

    return round(bb_score + rsi_score, 2)
