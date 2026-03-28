"""
Alpaca Markets API wrapper.
Supports paper and live trading.
Uses alpaca-py SDK.
"""

import logging
from datetime import datetime, timedelta, timezone
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

logger = logging.getLogger(__name__)


def _parse_timeframe(tf_str: str) -> TimeFrame:
    mapping = {
        "1Min":  TimeFrame(1,  TimeFrameUnit.Minute),
        "5Min":  TimeFrame(5,  TimeFrameUnit.Minute),
        "15Min": TimeFrame(15, TimeFrameUnit.Minute),
        "30Min": TimeFrame(30, TimeFrameUnit.Minute),
        "1Hour": TimeFrame(1,  TimeFrameUnit.Hour),
        "4Hour": TimeFrame(4,  TimeFrameUnit.Hour),
        "1Day":  TimeFrame(1,  TimeFrameUnit.Day),
    }
    return mapping.get(tf_str, TimeFrame(1, TimeFrameUnit.Hour))


class AlpacaClient:
    def __init__(self, api_key: str, api_secret: str, paper: bool = True):
        self.paper = paper
        self.trading = TradingClient(api_key, api_secret, paper=paper)
        # Data client works for both paper and live
        self.data = StockHistoricalDataClient(api_key, api_secret)

    def get_candles(self, symbol: str, timeframe: str = "1Hour", limit: int = 100) -> list:
        """Fetch OHLCV bars. Returns list of dicts sorted ascending."""
        tf = _parse_timeframe(timeframe)
        end = datetime.now(timezone.utc)
        # Go back far enough — add buffer for weekends/holidays
        days_back = max(14, (limit // 7) + 7)
        start = end - timedelta(days=days_back)

        req = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=tf,
            start=start,
            end=end,
            limit=limit,
        )
        bars = self.data.get_stock_bars(req)
        result = []
        for bar in bars[symbol]:
            result.append({
                "start":  int(bar.timestamp.timestamp()),
                "open":   float(bar.open),
                "high":   float(bar.high),
                "low":    float(bar.low),
                "close":  float(bar.close),
                "volume": float(bar.volume),
            })
        result.sort(key=lambda x: x["start"])
        return result[-limit:]

    def get_price(self, symbol: str) -> float:
        """Get latest trade price."""
        from alpaca.data.requests import StockLatestTradeRequest
        req = StockLatestTradeRequest(symbol_or_symbols=symbol)
        trade = self.data.get_stock_latest_trade(req)
        return float(trade[symbol].price)

    def get_account(self) -> dict:
        """Get account info."""
        acct = self.trading.get_account()
        return {
            "cash": float(acct.cash),
            "portfolio_value": float(acct.portfolio_value),
            "buying_power": float(acct.buying_power),
        }

    def get_position(self, symbol: str) -> dict | None:
        """Get open position for symbol, or None."""
        try:
            pos = self.trading.get_open_position(symbol)
            return {
                "symbol": symbol,
                "qty": float(pos.qty),
                "avg_entry": float(pos.avg_entry_price),
                "market_value": float(pos.market_value),
                "unrealized_pl": float(pos.unrealized_pl),
            }
        except Exception:
            return None

    def is_market_open(self) -> bool:
        """Check if market is currently open."""
        clock = self.trading.get_clock()
        return clock.is_open

    def place_buy(self, symbol: str, notional: float) -> dict:
        """Buy $notional worth of symbol."""
        if self.paper:
            logger.info(f"[PAPER] BUY ${notional:.2f} of {symbol}")

        req = MarketOrderRequest(
            symbol=symbol,
            notional=round(notional, 2),
            side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY,
        )
        order = self.trading.submit_order(req)
        logger.info(f"BUY order submitted: {symbol} ${notional:.2f} | id: {order.id}")
        return {"id": str(order.id), "symbol": symbol, "notional": notional}

    def place_sell(self, symbol: str, qty: float = None) -> dict:
        """Sell entire position (or specific qty)."""
        if qty is None:
            # Close entire position
            self.trading.close_position(symbol)
            logger.info(f"SELL (close position): {symbol}")
            return {"symbol": symbol, "action": "close_position"}

        req = MarketOrderRequest(
            symbol=symbol,
            qty=qty,
            side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
        )
        order = self.trading.submit_order(req)
        logger.info(f"SELL order submitted: {symbol} qty={qty} | id: {order.id}")
        return {"id": str(order.id), "symbol": symbol, "qty": qty}
