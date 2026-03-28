"""
Portfolio tracker for paper trading.
Tracks positions, P&L, and enforces stop loss / take profit.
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
    pair: str
    entry_price: float
    size_btc: float        # amount of BTC held
    size_usd: float        # USD value at entry
    stop_loss: float       # price to exit at a loss
    take_profit: float     # price to exit at a profit
    entry_time: str


class PaperPortfolio:
    def __init__(self, starting_capital: float, stop_loss_pct: float, take_profit_pct: float):
        self.starting_capital = starting_capital
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.cash = starting_capital
        self.position: Optional[Position] = None
        self.trades = []
        self._load()

    def _load(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE) as f:
                    state = json.load(f)
                self.cash = state.get("cash", self.starting_capital)
                self.trades = state.get("trades", [])
                pos = state.get("position")
                if pos:
                    self.position = Position(**pos)
                logger.info(f"Loaded portfolio state: cash=${self.cash:.2f}")
            except Exception as e:
                logger.warning(f"Could not load state: {e}")

    def _save(self):
        state = {
            "cash": self.cash,
            "position": asdict(self.position) if self.position else None,
            "trades": self.trades,
        }
        with open(STATE_FILE, "w") as f:
            json.dump(state, f, indent=2)

    def has_position(self) -> bool:
        return self.position is not None

    def total_value(self, current_price: float) -> float:
        if self.position:
            return self.cash + (self.position.size_btc * current_price)
        return self.cash

    def pnl(self, current_price: float) -> float:
        return self.total_value(current_price) - self.starting_capital

    def enter(self, price: float, usd_amount: float, pair: str):
        """Open a long position."""
        if self.position:
            logger.warning("Already in a position, skipping entry")
            return
        if usd_amount > self.cash:
            usd_amount = self.cash
        # Simulate 0.6% taker fee (Coinbase Advanced)
        fee = usd_amount * 0.006
        usd_spent = usd_amount - fee
        btc_bought = usd_spent / price
        self.cash -= usd_amount
        self.position = Position(
            pair=pair,
            entry_price=price,
            size_btc=btc_bought,
            size_usd=usd_amount,
            stop_loss=price * (1 - self.stop_loss_pct),
            take_profit=price * (1 + self.take_profit_pct),
            entry_time=datetime.utcnow().isoformat(),
        )
        logger.info(f"[PAPER BUY] {btc_bought:.6f} BTC @ ${price:,.2f} | "
                    f"Stop: ${self.position.stop_loss:,.2f} | TP: ${self.position.take_profit:,.2f} | "
                    f"Fee: ${fee:.2f}")
        self._save()

    def exit(self, price: float, reason: str):
        """Close the current position."""
        if not self.position:
            return
        fee = self.position.size_btc * price * 0.006
        proceeds = (self.position.size_btc * price) - fee
        pnl = proceeds - self.position.size_usd
        self.cash += proceeds
        trade = {
            "pair": self.position.pair,
            "entry": self.position.entry_price,
            "exit": price,
            "size_usd": self.position.size_usd,
            "pnl": round(pnl, 4),
            "pnl_pct": round(pnl / self.position.size_usd * 100, 2),
            "reason": reason,
            "entry_time": self.position.entry_time,
            "exit_time": datetime.utcnow().isoformat(),
        }
        self.trades.append(trade)
        emoji = "✅" if pnl >= 0 else "❌"
        logger.info(f"{emoji} [PAPER SELL] @ ${price:,.2f} | P&L: ${pnl:+.2f} ({trade['pnl_pct']:+.1f}%) | {reason}")
        self.position = None
        self._save()

    def check_stops(self, current_price: float) -> Optional[str]:
        """Returns exit reason if stop loss or take profit hit, else None."""
        if not self.position:
            return None
        if current_price <= self.position.stop_loss:
            return f"Stop loss hit (${current_price:,.2f} <= ${self.position.stop_loss:,.2f})"
        if current_price >= self.position.take_profit:
            return f"Take profit hit (${current_price:,.2f} >= ${self.position.take_profit:,.2f})"
        return None

    def summary(self, current_price: float) -> str:
        total = self.total_value(current_price)
        pnl = self.pnl(current_price)
        wins = sum(1 for t in self.trades if t["pnl"] > 0)
        losses = sum(1 for t in self.trades if t["pnl"] <= 0)
        lines = [
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  💰 Cash:     ${self.cash:.2f}",
            f"  📊 Total:    ${total:.2f}",
            f"  📈 P&L:      ${pnl:+.2f}",
            f"  🔢 Trades:   {len(self.trades)} ({wins}W / {losses}L)",
        ]
        if self.position:
            pos_pnl = (current_price - self.position.entry_price) / self.position.entry_price * 100
            lines.append(f"  🟢 Position: {self.position.size_btc:.6f} BTC @ ${self.position.entry_price:,.2f} ({pos_pnl:+.1f}%)")
        lines.append(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)
