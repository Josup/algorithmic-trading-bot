"""
Earnings Calendar Filter

Avoids entering positions within EARNINGS_BUFFER_DAYS of a company's earnings.
Earnings cause massive unpredictable gaps that blow through stop losses.

Uses Alpaca's corporate actions / calendar endpoint if available,
falls back to yfinance for earnings dates.
"""

import logging
from datetime import datetime, timedelta, timezone
from functools import lru_cache

log = logging.getLogger(__name__)

EARNINGS_BUFFER_DAYS = 2  # Don't enter within 2 days of earnings


@lru_cache(maxsize=128)
def _get_next_earnings_yf(symbol: str) -> datetime | None:
    """Fetch next earnings date via yfinance. Cached per symbol."""
    try:
        import yfinance as yf
        ticker = yf.Ticker(symbol)
        cal = ticker.calendar
        if cal is None or cal.empty:
            return None
        # calendar is a DataFrame with dates as columns
        if "Earnings Date" in cal.index:
            dates = cal.loc["Earnings Date"]
            if hasattr(dates, '__iter__'):
                for d in dates:
                    if hasattr(d, 'to_pydatetime'):
                        d = d.to_pydatetime()
                    if isinstance(d, datetime) and d > datetime.now():
                        return d
            elif hasattr(dates, 'to_pydatetime'):
                return dates.to_pydatetime()
        return None
    except Exception as e:
        log.debug(f"yfinance earnings lookup failed for {symbol}: {e}")
        return None


def is_safe_from_earnings(symbol: str, buffer_days: int = EARNINGS_BUFFER_DAYS) -> dict:
    """
    Check whether it's safe to enter a position (not near earnings).

    Returns:
        {
            "safe":          bool,
            "next_earnings": str | None,   # ISO date string or None
            "days_away":     int | None,
            "reason":        str,
        }
    """
    next_earnings = _get_next_earnings_yf(symbol)

    if next_earnings is None:
        # Can't determine — don't block trading, just warn
        return {
            "safe": True,
            "next_earnings": None,
            "days_away": None,
            "reason": "earnings date unknown — proceeding",
        }

    # Normalise to naive datetime for comparison
    if next_earnings.tzinfo is not None:
        next_earnings = next_earnings.replace(tzinfo=None)

    days_away = (next_earnings - datetime.now()).days

    if days_away < 0:
        # Earnings already passed — safe
        return {
            "safe": True,
            "next_earnings": next_earnings.strftime("%Y-%m-%d"),
            "days_away": days_away,
            "reason": "earnings already passed",
        }

    if days_away <= buffer_days:
        return {
            "safe": False,
            "next_earnings": next_earnings.strftime("%Y-%m-%d"),
            "days_away": days_away,
            "reason": f"earnings in {days_away}d ({next_earnings.strftime('%Y-%m-%d')}) — too close",
        }

    return {
        "safe": True,
        "next_earnings": next_earnings.strftime("%Y-%m-%d"),
        "days_away": days_away,
        "reason": f"earnings in {days_away}d — safe to trade",
    }
