"""
Main trading bot — connects to Alpaca, runs the mean-reversion strategy.
Runs on a schedule during market hours (and 24/7 for monitoring).

Enhancements:
- SPY market regime filter: BULL = longs only, BEAR = shorts only, MIXED = longs at reduced size
- Earnings avoidance: skip entry within 2 days of earnings
- News sentiment filter: skip buys on strongly negative news
- Short selling in BEAR regime: fade overbought bounces
- ATR volatility scoring: prefer stocks with 2-3% daily range
- Volume confirmation: require above-average volume on entry
- Time-based exit: DISABLED (37.5% win rate; technical signals only)
"""

import os
import time
import logging
from datetime import datetime, timedelta
import pandas as pd
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest, LimitOrderRequest, GetOrderByIdRequest
from alpaca.trading.enums import OrderSide, TimeInForce, OrderStatus
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
import schedule

from config import (
    API_KEY, SECRET_KEY, BASE_URL,
    WATCHLIST, SECTOR_MAP, MAX_POSITION_VALUE, MAX_POSITIONS, LOOKBACK_DAYS,
    MIN_STOCK_PRICE
)

from notifications import notify
from strategy import (
    compute_indicators, should_buy, should_buy_trend, should_sell,
    should_short, should_cover,
    score_opportunity, get_atr_pct
)
from news import get_news_sentiment
from market_regime import get_market_regime
from earnings import is_safe_from_earnings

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

MAX_HOLD_DAYS = 999  # DISABLED — time exits have 37.5% win rate. Let technicals exit instead.


def get_bars(symbol: str, days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """Fetch historical hourly bars for a symbol."""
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

    return df.reset_index()


def get_account():
    return trade_client.get_account()


def get_positions() -> dict:
    """Return current open positions as {symbol: position}."""
    positions = trade_client.get_all_positions()
    return {p.symbol: p for p in positions}


def get_open_buy_orders() -> set:
    """Return set of symbols with open/pending buy orders."""
    try:
        orders = trade_client.get_orders()
        return {o.symbol for o in orders if o.order_side == OrderSide.BUY and o.status in ('pending_new', 'accepted', 'new')}
    except Exception as e:
        log.error(f"Error fetching open orders: {e}")
        return set()


def get_buying_power() -> float:
    return float(get_account().cash)


def wait_for_fill(order_id: str, timeout: int = 30) -> bool:
    """Poll order status every 5s up to timeout seconds. Cancel if unfilled. Returns True if filled."""
    for _ in range(timeout // 5):
        time.sleep(5)
        try:
            o = trade_client.get_order_by_id(order_id)
            if o.status == OrderStatus.FILLED:
                return True
            if o.status in (OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED):
                log.warning(f"Order {order_id} ended with status: {o.status}")
                return False
        except Exception as e:
            log.warning(f"Fill check error for {order_id}: {e}")
    # Timeout — cancel the order
    try:
        trade_client.cancel_order_by_id(order_id)
        log.warning(f"Order {order_id} not filled in {timeout}s — cancelled")
    except Exception as e:
        log.warning(f"Cancel failed for {order_id}: {e}")
    return False


def place_buy(symbol: str, price: float, size_factor: float = 1.0):
    """Place a limit buy order (price + 0.2% to ensure fill). Confirms fill within 30s."""
    buying_power = get_buying_power()
    amount = min(MAX_POSITION_VALUE * size_factor, buying_power * 0.95)

    if amount < 1:
        log.warning(f"Not enough buying power for {symbol}: ${buying_power:.2f}")
        return

    qty = round(amount / price, 4)
    if qty <= 0:
        return

    limit_price = round(price * 1.002, 2)  # 0.2% above — ensures fill on liquid stocks
    order = LimitOrderRequest(
        symbol=symbol,
        qty=qty,
        side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY,
        limit_price=limit_price,
    )
    result = trade_client.submit_order(order)
    log.info(f"📈 BUY {qty} {symbol} @ limit ${limit_price:.2f} | Order: {result.id}")
    if not wait_for_fill(result.id):
        log.warning(f"BUY {symbol} did not fill — skipping")
        notify(f"BUY {symbol} UNFILLED — cancelled after 30s")
        return None
    notify(f"BUY {symbol} | {qty} @ ~${price:.2f} | Size: ${qty*price:.2f}")
    return result


def place_sell(symbol: str, qty: float, reason: str, price: float = None):
    """Close a long position with a limit order (0.2% below market)."""
    if price is None:
        # Fall back to market order if no price provided
        order = MarketOrderRequest(
            symbol=symbol, qty=abs(float(qty)),
            side=OrderSide.SELL, time_in_force=TimeInForce.DAY,
        )
    else:
        limit_price = round(price * 0.998, 2)
        order = LimitOrderRequest(
            symbol=symbol, qty=abs(float(qty)),
            side=OrderSide.SELL, time_in_force=TimeInForce.DAY,
            limit_price=limit_price,
        )
    result = trade_client.submit_order(order)
    log.info(f"📉 SELL {qty} {symbol} | {reason} | Order: {result.id}")
    if price and not wait_for_fill(result.id):
        log.warning(f"SELL {symbol} did not fill")
        notify(f"SELL {symbol} UNFILLED — cancelled after 30s")
        return None
    notify(f"SELL {symbol} | {reason}")
    return result


def place_short(symbol: str, price: float, size_factor: float = 1.0):
    """Place a limit short sell order (0.2% below market). Confirms fill within 30s."""
    buying_power = get_buying_power()
    amount = min(MAX_POSITION_VALUE * size_factor, buying_power * 0.95)

    if amount < 1:
        log.warning(f"Not enough buying power to short {symbol}: ${buying_power:.2f}")
        return

    qty = round(amount / price, 4)
    if qty <= 0:
        return

    limit_price = round(price * 0.998, 2)  # 0.2% below — ensures fill on liquid stocks
    order = LimitOrderRequest(
        symbol=symbol,
        qty=qty,
        side=OrderSide.SELL,
        time_in_force=TimeInForce.DAY,
        limit_price=limit_price,
    )
    result = trade_client.submit_order(order)
    log.info(f"🔻 SHORT {qty} {symbol} @ limit ${limit_price:.2f} | Order: {result.id}")
    if not wait_for_fill(result.id):
        log.warning(f"SHORT {symbol} did not fill — skipping")
        notify(f"SHORT {symbol} UNFILLED — cancelled after 30s")
        return None
    notify(f"SHORT {symbol} | {qty} @ ~${price:.2f}")
    return result


def place_cover(symbol: str, qty: float, reason: str, price: float = None):
    """Cover (close) a short position with a limit order (0.2% above market)."""
    if price is None:
        order = MarketOrderRequest(
            symbol=symbol, qty=abs(float(qty)),
            side=OrderSide.BUY, time_in_force=TimeInForce.DAY,
        )
    else:
        limit_price = round(price * 1.002, 2)
        order = LimitOrderRequest(
            symbol=symbol, qty=abs(float(qty)),
            side=OrderSide.BUY, time_in_force=TimeInForce.DAY,
            limit_price=limit_price,
        )
    result = trade_client.submit_order(order)
    log.info(f"🔺 COVER {qty} {symbol} | {reason} | Order: {result.id}")
    if price and not wait_for_fill(result.id):
        log.warning(f"COVER {symbol} did not fill")
        notify(f"COVER {symbol} UNFILLED — cancelled after 30s")
        return None
    notify(f"COVER {symbol} | {reason}")
    return result


def is_short_position(pos) -> bool:
    """Check if a position is short (negative qty)."""
    return float(pos.qty) < 0


def is_market_open() -> bool:
    return trade_client.get_clock().is_open


def run_strategy():
    """Main strategy loop — scan watchlist, manage positions."""
    log.info("--- Running strategy scan ---")

    if not is_market_open():
        log.info("Market closed. Skipping scan.")
        return

    # --- Market regime check (once per scan) ---
    regime = get_market_regime(API_KEY, SECRET_KEY)

    positions = get_positions()
    num_positions = len(positions)

    # --- Gap protection: exit immediately if price gapped >4% from entry ---
    for symbol, pos in list(positions.items()):
        try:
            entry_price = float(pos.avg_entry_price)
            current_price = float(pos.current_price)
            gap_pct = abs(current_price - entry_price) / entry_price
            if gap_pct > 0.04:
                reason = f"GAP PROTECTION ({gap_pct:.1%} from entry)"
                log.warning(f"Gap exit {symbol}: {gap_pct:.1%} detected")
                if is_short_position(pos):
                    place_cover(symbol, abs(float(pos.qty)), reason)
                else:
                    place_sell(symbol, float(pos.qty), reason)
                positions.pop(symbol)
                num_positions -= 1
        except Exception as e:
            log.error(f"Gap check error {symbol}: {e}")

    # --- Manage existing positions ---
    for symbol, pos in positions.items():
        try:
            df = get_bars(symbol)
            df = compute_indicators(df)
            entry_price = float(pos.avg_entry_price)
            qty = float(pos.qty)
            is_short = is_short_position(pos)

            # Time-based exit: DISABLED (37.5% win rate) — wait for technical signals
            # Keep this section for future if needed:
            # try:
            #     days_held = (datetime.now() - datetime.fromisoformat(str(pos.created_at).replace("Z", ""))).days
            #     if days_held >= MAX_HOLD_DAYS:
            #         reason = f"TIME EXIT ({days_held}d held)"
            #         if is_short:
            #             place_cover(symbol, abs(qty), reason)
            #         else:
            #             place_sell(symbol, qty, reason)
            #         num_positions -= 1
            #         continue
            # except Exception:
            #     pass

            # Strategy exits
            if is_short:
                cover, reason = should_cover(df, entry_price)
                if cover:
                    place_cover(symbol, abs(qty), reason)
                    num_positions -= 1
            else:
                sell, reason = should_sell(df, entry_price)
                if sell:
                    place_sell(symbol, qty, reason)
                    num_positions -= 1

        except Exception as e:
            log.error(f"Error managing {symbol}: {e}")

    # --- Scan for new entries ---
    if num_positions >= MAX_POSITIONS:
        log.info(f"At max positions ({MAX_POSITIONS}). No new entries.")
        return

    long_opps = []   # (score, symbol, price, df, sentiment, sector, signal)
    short_opps = []  # (score, symbol, price, df, sector)
    scanned = 0
    signals = 0
    blocked = 0

    # Track sectors already held to enforce diversification (max 2 per sector)
    MAX_PER_SECTOR = 2
    from collections import Counter
    held_sector_counts = Counter(SECTOR_MAP.get(sym, sym) for sym in positions)
    held_sectors = {s for s, count in held_sector_counts.items() if count >= MAX_PER_SECTOR}

    open_buy_orders = get_open_buy_orders()  # Get symbols with pending buy orders

    for symbol in WATCHLIST:
        if symbol in positions or symbol in open_buy_orders:
            continue
        try:
            df = get_bars(symbol)
            df = compute_indicators(df)
            price = df.iloc[-1]["close"]
            atr_pct = get_atr_pct(df)

            # Min price filter — skip cheap/illiquid stocks to reduce live slippage
            if price < MIN_STOCK_PRICE:
                log.info(f"  SKIPPED {symbol} — price ${price:.2f} below MIN_STOCK_PRICE (${MIN_STOCK_PRICE})")
                continue

            scanned += 1

            # --- Long opportunities (mean-reversion only) ---
            long_signal = None
            if regime["allow_longs"]:
                if should_buy(df):
                    long_signal = "mean-reversion"
                # Trend-follow signal disabled — underperforming (16% win rate vs 43% MR)

            if long_signal:
                signals += 1
                # Sector diversification — skip if we already hold same sector
                sector = SECTOR_MAP.get(symbol, symbol)
                if sector in held_sectors:
                    log.info(f"  SKIPPED {symbol} (long/{long_signal}) — already hold {sector} sector")
                    blocked += 1
                    continue

                # Earnings filter
                earn = is_safe_from_earnings(symbol)
                if not earn["safe"]:
                    log.info(f"  SKIPPED {symbol} (long/{long_signal}) — {earn['reason']}")
                    blocked += 1
                    continue

                # News sentiment filter
                sentiment = get_news_sentiment(symbol, API_KEY, SECRET_KEY)
                if not sentiment["ok_to_buy"]:
                    log.info(f"  SKIPPED {symbol} (long/{long_signal}) — bearish news ({sentiment['score']:.2f})")
                    blocked += 1
                    continue

                score = score_opportunity(df)
                long_opps.append((score, symbol, price, df, sentiment, sector, long_signal))
                log.info(
                    f"  LONG signal [{long_signal}]: {symbol} | Score: {score} | "
                    f"RSI: {df.iloc[-1]['rsi']:.1f} | ATR%: {atr_pct:.2f}% | "
                    f"News: {sentiment['verdict']} | Earnings: {earn['days_away']}d away"
                )

            # --- Short opportunities ---
            elif regime["allow_shorts"] and should_short(df):
                signals += 1
                # Sector diversification
                sector = SECTOR_MAP.get(symbol, symbol)
                if sector in held_sectors:
                    log.info(f"  SKIPPED {symbol} (short) — already hold {sector} sector")
                    blocked += 1
                    continue

                # Earnings filter (avoid shorts near earnings too — gap risk)
                earn = is_safe_from_earnings(symbol)
                if not earn["safe"]:
                    log.info(f"  SKIPPED {symbol} (short) — {earn['reason']}")
                    blocked += 1
                    continue

                score = score_opportunity(df)
                short_opps.append((score, symbol, price, df, sector))
                log.info(
                    f"  SHORT signal: {symbol} | Score: {score} | "
                    f"RSI: {df.iloc[-1]['rsi']:.1f} | ATR%: {atr_pct:.2f}%"
                )

        except Exception as e:
            log.error(f"Error scanning {symbol}: {e}")

    slots = MAX_POSITIONS - num_positions
    open_buy_orders = get_open_buy_orders()  # Recheck before placing new orders

    # Fill slots — longs first, then shorts, enforcing sector uniqueness
    long_opps.sort(reverse=True)
    short_opps.sort(reverse=True)

    entries = 0
    taken_sector_counts = Counter(held_sector_counts)
    taken_sectors = {s for s, count in taken_sector_counts.items() if count >= MAX_PER_SECTOR}

    for score, symbol, price, df, sentiment, sector, signal in long_opps:
        if entries >= slots:
            break
        if sector in taken_sectors:
            continue
        if symbol in open_buy_orders:  # Skip if order already pending
            continue
        log.info(f"Entering LONG [{signal}]: {symbol} (score={score}, news={sentiment['verdict']}, size={regime['size_factor']:.0%})")
        place_buy(symbol, price, size_factor=regime["size_factor"])
        taken_sector_counts[sector] += 1
        if taken_sector_counts[sector] >= MAX_PER_SECTOR:
            taken_sectors.add(sector)
        entries += 1

    for score, symbol, price, df, sector in short_opps:
        if entries >= slots:
            break
        if sector in taken_sectors:
            continue
        if symbol in open_buy_orders:  # Skip shorts if buy order pending (weird conflict)
            continue
        log.info(f"Entering SHORT: {symbol} (score={score}, regime={regime['regime']})")
        place_short(symbol, price, size_factor=regime["size_factor"])
        taken_sector_counts[sector] += 1
        if taken_sector_counts[sector] >= MAX_PER_SECTOR:
            taken_sectors.add(sector)
        entries += 1

    log.info(
        f"SCAN SUMMARY: {scanned} scanned | {signals} signals | "
        f"{blocked} blocked (regime/earnings/news/sector) | {entries} entered"
    )


def run_status():
    """Log account and position status. Send end-of-day summary to Telegram at market close only."""
    try:
        account = get_account()
        positions = get_positions()
        regime = get_market_regime(API_KEY, SECRET_KEY)

        pnl_today = float(account.equity) - float(account.last_equity)
        portfolio = float(account.portfolio_value)

        log.info(
            f"Account | Cash: ${float(account.cash):.2f} | "
            f"Portfolio: ${portfolio:.2f} | "
            f"P&L today: ${pnl_today:.2f} | "
            f"Regime: {regime['regime']} (SPY ${regime['spy_price']})"
        )

        lines = ["Daily Status",
                 f"Portfolio: ${portfolio:,.2f}",
                 f"P&L today: ${pnl_today:+.2f}",
                 f"Regime: {regime['regime']} (SPY ${regime['spy_price']})"]

        for symbol, pos in positions.items():
            pnl = float(pos.unrealized_pl)
            pnl_pct = float(pos.unrealized_plpc) * 100
            direction = "SHORT" if is_short_position(pos) else "LONG"
            sign = "+" if pnl >= 0 else ""
            log.info(f"  [{direction}] {symbol}: {pos.qty} shares | P&L: ${pnl:.2f} ({pnl_pct:.1f}%)")
            lines.append(f"[{direction}] {symbol}: ${sign}{pnl:.2f} ({sign}{pnl_pct:.1f}%)")

        if not positions:
            lines.append("No open positions")

        # Only notify Telegram once per day at market close (3:45-4:15 PM ET)
        from zoneinfo import ZoneInfo
        now_et = datetime.now(ZoneInfo("America/New_York"))
        dow = now_et.isoweekday()  # 1=Mon, 7=Sun
        hour, minute = now_et.hour, now_et.minute
        is_close_window = (
            dow <= 5 and
            ((hour == 15 and minute >= 45) or (hour == 16 and minute <= 15))
        )
        if is_close_window:
            notify("\n".join(lines))

    except Exception as e:
        log.error(f"run_status error: {e}")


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
