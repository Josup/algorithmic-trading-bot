"""
Market Regime Filter

Checks whether the broad market (SPY) is in an uptrend or downtrend.
This determines whether we favour long mean-reversion buys, short plays, or both.

Regime logic:
  BULL  — SPY above 20-day MA + 50-day MA. Normal long bias.
  BEAR  — SPY below both MAs. Favour shorts, reduce/pause longs.
  MIXED — Between the two. Neutral — allow both but smaller size.
"""

import logging
import pandas as pd
from datetime import datetime, timedelta
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

log = logging.getLogger(__name__)

REGIME_SYMBOL = "SPY"
MA_FAST = 20   # 20-day MA  (~100 hourly bars)
MA_SLOW = 50   # 50-day MA  (~250 hourly bars)


def get_market_regime(api_key: str, secret_key: str) -> dict:
    """
    Fetch SPY daily bars and determine market regime.

    Returns:
        {
            "regime":       "BULL" | "BEAR" | "MIXED",
            "spy_price":    float,
            "ma_fast":      float,
            "ma_slow":      float,
            "allow_longs":  bool,
            "allow_shorts": bool,
            "size_factor":  float,  # 1.0 = full size, 0.5 = half size, 0.0 = skip
        }
    """
    try:
        client = StockHistoricalDataClient(api_key=api_key, secret_key=secret_key)
        end = datetime.now()
        start = end - timedelta(days=80)  # enough for 50-day MA

        req = StockBarsRequest(
            symbol_or_symbols=REGIME_SYMBOL,
            timeframe=TimeFrame.Day,
            start=start,
            end=end,
        )
        bars = client.get_stock_bars(req)
        df = bars.df

        if isinstance(df.index, pd.MultiIndex):
            df = df.xs(REGIME_SYMBOL, level=0)
        df = df.reset_index()

        if len(df) < MA_SLOW:
            log.warning(f"Not enough SPY data for regime filter ({len(df)} bars). Defaulting to BULL.")
            return _default_regime()

        close = df["close"]
        ma_fast = close.rolling(MA_FAST).mean().iloc[-1]
        ma_slow = close.rolling(MA_SLOW).mean().iloc[-1]
        spy_price = close.iloc[-1]

        above_fast = spy_price > ma_fast
        above_slow = spy_price > ma_slow

        if above_fast and above_slow:
            regime = "BULL"
            allow_longs = True
            allow_shorts = False
            size_factor = 1.0     # full size
        elif not above_fast and not above_slow:
            regime = "BEAR"
            allow_longs = True    # still trade longs but smaller
            allow_shorts = True   # fade overbought bounces in downtrend
            size_factor = 0.75    # reduced size — more caution in downtrend
            log.info("Regime BEAR: trades will be sized down to 75% (size_factor=0.75)")
        else:
            regime = "MIXED"
            allow_longs = True
            allow_shorts = True   # allow shorts in mixed/uncertain conditions
            size_factor = 0.7     # slightly reduced — uncertain conditions

        result = {
            "regime": regime,
            "spy_price": round(spy_price, 2),
            "ma_fast": round(ma_fast, 2),
            "ma_slow": round(ma_slow, 2),
            "allow_longs": allow_longs,
            "allow_shorts": allow_shorts,
            "size_factor": size_factor,
        }
        log.info(
            f"Market regime: {regime} | SPY=${spy_price:.2f} | "
            f"MA{MA_FAST}=${ma_fast:.2f} | MA{MA_SLOW}=${ma_slow:.2f} | "
            f"Longs={'✓' if allow_longs else '✗'} Shorts={'✓' if allow_shorts else '✗'}"
        )
        return result

    except Exception as e:
        log.warning(f"Regime check failed: {e}. Defaulting to BULL.")
        return _default_regime()


def _default_regime() -> dict:
    """Fallback if SPY data unavailable — assume bull, allow longs only."""
    return {
        "regime": "BULL",
        "spy_price": 0.0,
        "ma_fast": 0.0,
        "ma_slow": 0.0,
        "allow_longs": True,
        "allow_shorts": False,
        "size_factor": 1.0,
    }
