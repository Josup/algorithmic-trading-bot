"""
Portfolio tracker for Alpaca paper/live trading.
Tracks positions, P&L, stop loss / take profit.
For paper mode, mirrors Alpaca's own paper account.
"""

import json
import os
import logging
from dataclasses import dataclass, asdict
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)
STATE_FILE = "portfolio_state.json"


@dataclass
class Position:
    symbol: str
    entry_price: float
    qty: float
    cost_basis: float      # USD spent
    stop_loss: float
    take_profit: float
    entry_time: str


class Portfolio:
    def __init__(self, starting_capital: float, stop_loss_pct: float, take_profit_pct: float):
        self.starting_capital = starting_capital
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.cash = starting_capital
        self.positions: dict[str, Position] = {}
        self.trades = []
        self._load()

    def _load(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE) as f:
                    state = json.load(f)
                self.cash = state.get("cash", self.starting_capital)
                self.trades = state.get("trades", [])
                for sym, pos in state.get("positions", {}).items():
                    self.positions[sym] = Position(**pos)
                logger.info(f"Loaded portfolio: cash=${self.cash:.2f}, "
                            f"positions={list(self.positions.keys())}")
            except Exception as e:
                logger.warning(f"Could not load state: {e}")

    def _save(self):
        state = {
            "cash": self.cash,
            "positions": {k: asdict(v) for k, v in self.positions.items()},
            "trades": self.trades,
        }
        with open(STATE_FILE, "w") as f:
            json.dump(state, f, indent=2)

    def has_position(self, symbol: str) -> bool:
        return symbol in self.positions

    def any_position(self) -> bool:
        return len(self.positions) > 0

    def total_value(self, prices: dict) -> float:
        val = self.cash
        for sym, pos in self.positions.items():
            val += pos.qty * prices.get(sym, pos.entry_price)
        return val

    def enter(self, symbol: str, price: float, usd_amount: float):
        if symbol in self.positions:
            logger.warning(f"Already in {symbol}, skipping")
            return
        if usd_amount > self.cash:
            usd_amount = self.cash
        # Alpaca charges no commission on stocks
        qty = usd_amount / price
        self.cash -= usd_amount
        self.positions[symbol] = Position(
            symbol=symbol,
            entry_price=price,
            qty=qty,
            cost_basis=usd_amount,
            stop_loss=price * (1 - self.stop_loss_pct),
            take_profit=price * (1 + self.take_profit_pct),
            entry_time=datetime.utcnow().isoformat(),
        )
        pos = self.positions[symbol]
        logger.info(f"[BUY] {symbol} {qty:.4f} shares @ ${price:.2f} | "
                    f"Stop: ${pos.stop_loss:.2f} | TP: ${pos.take_profit:.2f}")
        self._save()

    def exit(self, symbol: str, price: float, reason: str):
        pos = self.positions.get(symbol)
        if not pos:
            return
        proceeds = pos.qty * price
        pnl = proceeds - pos.cost_basis
        self.cash += proceeds
        trade = {
            "symbol": symbol,
            "entry": pos.entry_price,
            "exit": price,
            "qty": pos.qty,
            "cost_basis": pos.cost_basis,
            "pnl": round(pnl, 4),
            "pnl_pct": round(pnl / pos.cost_basis * 100, 2),
            "reason": reason,
            "entry_time": pos.entry_time,
            "exit_time": datetime.utcnow().isoformat(),
        }
        self.trades.append(trade)
        emoji = "✅" if pnl >= 0 else "❌"
        logger.info(f"{emoji} [SELL] {symbol} @ ${price:.2f} | "
                    f"P&L: ${pnl:+.2f} ({trade['pnl_pct']:+.1f}%) | {reason}")
        del self.positions[symbol]
        self._save()

    def check_stops(self, symbol: str, price: float) -> Optional[str]:
        pos = self.positions.get(symbol)
        if not pos:
            return None
        if price <= pos.stop_loss:
            return f"Stop loss (${price:.2f} ≤ ${pos.stop_loss:.2f})"
        if price >= pos.take_profit:
            return f"Take profit (${price:.2f} ≥ ${pos.take_profit:.2f})"
        return None

    def summary(self, prices: dict) -> str:
        total = self.total_value(prices)
        pnl = total - self.starting_capital
        wins   = sum(1 for t in self.trades if t["pnl"] > 0)
        losses = sum(1 for t in self.trades if t["pnl"] <= 0)
        lines = [
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  💰 Cash:      ${self.cash:.2f}",
            f"  📊 Total:     ${total:.2f}",
            f"  📈 P&L:       ${pnl:+.2f}",
            f"  🔢 Trades:    {len(self.trades)} ({wins}W / {losses}L)",
        ]
        for sym, pos in self.positions.items():
            price = prices.get(sym, pos.entry_price)
            pos_pnl = (price - pos.entry_price) / pos.entry_price * 100
            lines.append(f"  🟢 {sym}: {pos.qty:.4f} @ ${pos.entry_price:.2f} ({pos_pnl:+.1f}%)")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)
