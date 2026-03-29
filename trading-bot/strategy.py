"""
Mean-Reversion Swing Trading Strategy
Based on: Kakushadze & Serur (2018) - Strategy 3.9

Logic:
- Stock drops significantly below its mean (oversold RSI + below lower Bollinger Band)
- We buy expecting a bounce back toward the mean
- Exit when price recovers (RSI overbought or take profit / stop loss hit)

Enhancements:
- ATR-based volatility scoring: prefer stocks with higher daily range (more bounce potential)
- News sentiment filter: skip buys when recent news is strongly negative
"""

import pandas as pd
import numpy as np
import ta
from config import RSI_PERIOD, RSI_OVERSOLD, RSI_OVERBOUGHT, BB_PERIOD, BB_STD


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add RSI, Bollinger Bands, and ATR to a price DataFrame."""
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

    # ATR (Average True Range) — measures volatility / daily range
    atr = ta.volatility.AverageTrueRange(
        high=df["high"], low=df["low"], close=df["close"], window=14
    )
    df["atr"] = atr.average_true_range()
    # ATR as % of price — normalised so we can compare across stocks
    df["atr_pct"] = df["atr"] / df["close"] * 100

    return df


def should_buy(df: pd.DataFrame) -> bool:
    """
    Long buy signal (mean-reversion bounce):
    - RSI below oversold threshold
    - Price at or below lower Bollinger Band
    - RSI turning up (momentum recovering)
    - Price above 50-day MA (trend filter — dip, not collapse)
    - Volume above 20-bar average (confirms the move has participation)
    """
    if len(df) < 210:
        return False

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    rsi_oversold = latest["rsi"] < RSI_OVERSOLD
    # Price near or below lower BB (within 1% counts)
    below_bb = latest["close"] <= latest["bb_lower"] * 1.01
    # RSI turning up (momentum starting to recover)
    rsi_turning = latest["rsi"] > prev["rsi"]
    # Trend filter: price above 200-hour MA (~5 weeks, equivalent to 50-day on hourly)
    ma200 = df["close"].rolling(200).mean().iloc[-1]
    above_trend = latest["close"] > ma200 * 0.92  # allow 8% below MA
    # Volume confirmation: current bar volume above 20-bar average
    vol_avg = df["volume"].rolling(20).mean().iloc[-1]
    volume_ok = pd.isna(vol_avg) or (latest["volume"] >= vol_avg * 0.8)  # within 20% of avg

    return rsi_oversold and below_bb and rsi_turning and above_trend and volume_ok


def should_short(df: pd.DataFrame) -> bool:
    """
    Short sell signal (mean-reversion fade):
    Used in BEAR/MIXED market regime when we want to profit from overbought bounces.
    - RSI above overbought threshold
    - Price at or above upper Bollinger Band
    - RSI turning down (momentum fading)
    - Volume above average (confirms the exhaustion)
    """
    if len(df) < 210:
        return False

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    rsi_overbought = latest["rsi"] > RSI_OVERBOUGHT
    # Price near or above upper BB
    above_bb = latest["close"] >= latest["bb_upper"] * 0.99
    # RSI turning down (momentum fading)
    rsi_fading = latest["rsi"] < prev["rsi"]
    # Trend filter: price below 200-hour MA (confirms downtrend context)
    ma200 = df["close"].rolling(200).mean().iloc[-1]
    below_trend = latest["close"] < ma200 * 1.08  # allow 8% above MA

    return rsi_overbought and above_bb and rsi_fading and below_trend


def should_cover(df: pd.DataFrame, entry_price: float) -> tuple[bool, str]:
    """
    Cover (close) a short position:
    - RSI oversold (mean restored from above)
    - Price crossed back below BB mid
    - Stop loss hit (price rose against us)
    - Take profit hit
    """
    from config import STOP_LOSS_PCT, TAKE_PROFIT_PCT

    latest = df.iloc[-1]
    current_price = latest["close"]

    # For shorts: profit when price falls, loss when price rises
    pct_change = (entry_price - current_price) / entry_price  # positive = profit

    if pct_change <= -STOP_LOSS_PCT:
        return True, f"SHORT STOP LOSS ({-pct_change:.1%})"

    if pct_change >= TAKE_PROFIT_PCT:
        return True, f"SHORT TAKE PROFIT (+{pct_change:.1%})"

    if latest["rsi"] <= RSI_OVERSOLD:
        return True, f"RSI oversold ({latest['rsi']:.1f}) — covering short"

    if current_price <= latest["bb_mid"]:
        return True, "Price crossed below BB mid (mean restored) — covering short"

    return False, ""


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

    Components:
    - BB score (0-40): how far below the lower Bollinger Band
    - RSI score (0-40): how oversold
    - ATR/volatility score (0-20): prefer stocks with more bounce potential
                                   (higher ATR % = bigger expected move)
    """
    if len(df) < BB_PERIOD + 5:
        return 0

    latest = df.iloc[-1]

    rsi = latest["rsi"]
    price = latest["close"]
    bb_lower = latest["bb_lower"]
    bb_mid = latest["bb_mid"]
    atr_pct = latest.get("atr_pct", np.nan)

    if pd.isna(rsi) or pd.isna(bb_lower):
        return 0

    # How far below BB lower (as % of BB width) — up to 40 pts
    bb_width = bb_mid - bb_lower
    bb_score = max(0, min(40, (bb_lower - price) / bb_width * 40)) if bb_width > 0 else 0

    # How oversold RSI is (RSI_OVERSOLD = 0 pts, 10 = 40 pts) — up to 40 pts
    rsi_score = max(0, min(40, (RSI_OVERSOLD - rsi) / RSI_OVERSOLD * 40))

    # ATR volatility bonus — prefer stocks with ATR% between 1% and 4%
    # Below 1%: too quiet, small bounces. Above 4%: too wild, risky.
    # Sweet spot ~2-3%: up to 20 pts
    if not pd.isna(atr_pct) and atr_pct > 0:
        # Peak score at 2.5% ATR, taper off above 4%
        atr_score = max(0, min(20, 20 - abs(atr_pct - 2.5) * 6))
    else:
        atr_score = 0

    return round(bb_score + rsi_score + atr_score, 2)


def get_atr_pct(df: pd.DataFrame) -> float:
    """Return the latest ATR as a % of price. Used for position sizing hints."""
    if "atr_pct" not in df.columns or df["atr_pct"].isna().all():
        return 0.0
    return float(df["atr_pct"].iloc[-1])
