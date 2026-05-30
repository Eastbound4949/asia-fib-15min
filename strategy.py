"""
Asia Session Opening Range Fibonacci Breakout — strategy logic.

Rules:
  1. Opening range: first 15-min bar at 10:00 AM Sydney
  2. Bullish OR candle (close > open) -> low formed first -> SHORT at fib from bottom
     Bearish OR candle (close < open) -> high formed first -> LONG at fib from top
  3. Key fib level: FIB_RATIO from origin extreme (default 0.79 OTE)
  4. Entry: first post-OR bar that touches the fib level
  5. SL: beyond opposite OR extreme + ATR buffer
  6. TP: RR_TARGET x risk
  7. Breakeven: SL moves to entry at 1R profit
  8. Session close: force-exit at OR + SESSION_HOURS
"""
from dataclasses import dataclass
from typing import Optional
import pandas as pd


@dataclass
class Setup:
    direction: str      # "long" or "short"
    key_fib: float
    sl: float
    tp: float
    risk_pts: float
    or_high: float
    or_low: float
    or_time: str


def build_setup(or_bar: pd.Series, or_time: str, atr_val: float,
                fib_ratio: float, sl_atr_buf: float, rr: float) -> Optional[Setup]:
    """Derive setup from OR candle. Returns None if risk_pts <= 0."""
    or_high = float(or_bar["high"])
    or_low  = float(or_bar["low"])
    or_open = float(or_bar["open"])
    or_close = float(or_bar["close"])
    rng = or_high - or_low

    if rng < atr_val * 0.05 or rng <= 0:
        return None

    if or_close > or_open:
        direction = "short"
        key_fib   = or_low + fib_ratio * rng
        sl        = or_high + sl_atr_buf * atr_val
        risk_pts  = sl - key_fib
    else:
        direction = "long"
        key_fib   = or_high - fib_ratio * rng
        sl        = or_low - sl_atr_buf * atr_val
        risk_pts  = key_fib - sl

    if risk_pts <= 0:
        return None

    tp = (key_fib - rr * risk_pts) if direction == "short" else (key_fib + rr * risk_pts)

    return Setup(
        direction=direction,
        key_fib=round(key_fib, 4),
        sl=round(sl, 4),
        tp=round(tp, 4),
        risk_pts=round(risk_pts, 4),
        or_high=or_high,
        or_low=or_low,
        or_time=str(or_time),
    )


def fib_touched(setup: Setup, bar: pd.Series) -> bool:
    """True if bar touches or crosses the fib level."""
    if setup.direction == "short":
        return float(bar["low"]) <= setup.key_fib
    return float(bar["high"]) >= setup.key_fib


def check_sl_hit(direction: str, sl: float, bar: pd.Series) -> bool:
    if direction == "short":
        return float(bar["high"]) >= sl
    return float(bar["low"]) <= sl


def check_tp_hit(direction: str, tp: float, bar: pd.Series) -> bool:
    if direction == "short":
        return float(bar["low"]) <= tp
    return float(bar["high"]) >= tp


def check_breakeven(direction: str, entry: float, risk_pts: float, bar: pd.Series) -> bool:
    """Return True if 1R profit reached (time to move SL to entry)."""
    if direction == "short":
        return float(bar["low"]) <= entry - risk_pts
    return float(bar["high"]) >= entry + risk_pts
