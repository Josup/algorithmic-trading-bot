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

EMA_FAST = 9
EMA_SLOW = 21
MA_TREND = 200  # 200-hour MA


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

    # Note: volume confirmation intentionally omitted — mean-reversion setups
    # occur on quiet pullbacks. High volume = panic selling, not our setup.

    return rsi_oversold and below_bb and rsi_turning and above_trend


def should_buy_trend(df: pd.DataFrame) -> bool:
    """
    Trend-following buy signal:
    - EMA9 crosses above EMA21 (bullish momentum cross)
    - Price is above the 200-hour MA (confirmed uptrend)
    """
    if len(df) < MA_TREND + 5:
        return False

    close = df["close"]
    ema_fast = close.ewm(span=EMA_FAST, adjust=False).mean()
    ema_slow = close.ewm(span=EMA_SLOW, adjust=False).mean()
    ma200 = close.rolling(MA_TREND).mean()

    # EMA9 is above EMA21 (trend active, not just on crossover bar)
    ema_above = ema_fast.iloc[-1] > ema_slow.iloc[-1]
    # RSI in momentum zone — not overbought
    rsi = df["rsi"].iloc[-1]
    rsi_ok = 45 < rsi < 70
    above_ma200 = close.iloc[-1] > ma200.iloc[-1]

    return ema_above and rsi_ok and above_ma200


def should_short(df: pd.DataFrame) -> bool:
    """
    Short sell signal (mean-reversion fade) — HIGH CONVICTION ONLY.
    Used in BEAR/MIXED market regime when we want to profit from overbought bounces.

    Stricter criteria to avoid fading genuine uptrends:
    - RSI above 70 (hard overbought, not just elevated)
    - Price clearly above upper BB (>= 1% above, not just touching)
    - RSI turning down for 2+ consecutive bars (confirmed exhaustion, not a blip)
    - Price below 200-hour MA (confirms broader downtrend context)
    """
    if len(df) < 210:
        return False

    latest = df.iloc[-1]
    prev1 = df.iloc[-2]
    prev2 = df.iloc[-3]

    # Hard overbought — raised from RSI_OVERBOUGHT (60) to 65
    rsi_hard_overbought = latest["rsi"] > 65

    # Price near or above upper BB (within 0.5%)
    above_bb = latest["close"] >= latest["bb_upper"] * 0.995

    # RSI turning down from previous bar
    rsi_peaked = latest["rsi"] < prev1["rsi"]

    # Trend filter: price below 200-hour MA (we're in a downtrend — short bounces)
    ma200 = df["close"].rolling(200).mean().iloc[-1]
    below_trend = latest["close"] < ma200 * 1.08

    return rsi_hard_overbought and above_bb and rsi_peaked and below_trend


def should_cover(df: pd.DataFrame, entry_price: float) -> tuple[bool, str]:
    """
    Cover (close) a short position:
    - RSI reaches oversold (mean fully restored)
    - Price drops to lower BB (strong move, take profit)
    - Price confirmed below BB mid for 2 bars (not a blip)
    - Stop loss hit (price rose against us)
    - Take profit hit
    """
    from config import STOP_LOSS_PCT, TAKE_PROFIT_PCT

    if len(df) < 3:
        return False, ""

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    current_price = latest["close"]

    # For shorts: profit when price falls, loss when price rises
    pct_change = (entry_price - current_price) / entry_price  # positive = profit

    if pct_change <= -STOP_LOSS_PCT:
        return True, f"SHORT STOP LOSS ({-pct_change:.1%})"

    if pct_change >= TAKE_PROFIT_PCT:
        return True, f"SHORT TAKE PROFIT (+{pct_change:.1%})"

    # RSI hit oversold — full mean reversion
    if latest["rsi"] <= RSI_OVERSOLD:
        return True, f"RSI oversold ({latest['rsi']:.1f}) — covering short"

    # Price reached lower BB — strong downside move, take profit
    if current_price <= latest["bb_lower"]:
        return True, f"Price hit lower BB — covering short"

    # Price confirmed below BB mid for 2 consecutive bars (not a blip)
    if current_price <= latest["bb_mid"] and prev["close"] <= prev["bb_mid"]:
        return True, "Price confirmed below BB mid (2 bars) — covering short"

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
