"""Persistent bot state — survives Railway redeploys via JSON on disk."""
import json
import os
from dataclasses import dataclass, asdict

STATE_FILE = os.environ.get("STATE_FILE", "bot_state.json")


@dataclass
class BotState:
    balance: float = 1000.0
    in_trade: bool = False
    setup_active: bool = False     # OR found, waiting for fib touch
    direction: str = ""            # "long" or "short"
    or_high: float = 0.0
    or_low: float = 0.0
    or_time: str = ""
    key_fib: float = 0.0
    entry_price: float = 0.0
    stop_price: float = 0.0
    target_price: float = 0.0
    risk_pts: float = 0.0
    dollar_risk: float = 0.0
    be_triggered: bool = False     # SL moved to breakeven
    entry_time: str = ""
    trades_today: int = 0
    daily_pnl: float = 0.0
    last_session_date: str = ""
    total_trades: int = 0
    total_wins: int = 0


def load(starting_balance: float = 1000.0) -> BotState:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                data = json.load(f)
            s = BotState()
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
            return s
        except Exception:
            pass
    return BotState(balance=starting_balance)


def save(s: BotState):
    with open(STATE_FILE, "w") as f:
        json.dump(asdict(s), f, indent=2)
