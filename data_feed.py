"""Fetch 15-min OHLCV data for XAUUSD (GC=F) via yfinance."""
import logging
import numpy as np
import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)


def fetch_15m(ticker: str, days: int = 7) -> pd.DataFrame:
    """Return last N days of 15-min bars, UTC-indexed, lowercase columns."""
    df = yf.download(ticker, period=f"{days}d", interval="15m",
                     auto_adjust=True, progress=False)
    if df.empty:
        raise ValueError(f"No data for {ticker}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close"]].dropna()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    return df


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    h, lo, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([(h - lo), (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def fetch_2m(ticker: str, days: int = 5) -> pd.DataFrame:
    """Return last N days of 2-min bars (yfinance max ~60 days), UTC-indexed."""
    df = yf.download(ticker, period=f"{days}d", interval="2m",
                     auto_adjust=True, progress=False)
    if df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close"]].dropna()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    return df


def get_or_bar(df: pd.DataFrame, sydney_tz, or_hour: int = 10, or_minute: int = 0):
    """Return the 15-min bar that opens at or_hour:or_minute Sydney local time (today)."""
    import datetime
    today = datetime.datetime.now(sydney_tz).date()
    for ts in df.index:
        local = ts.tz_convert(sydney_tz)
        if (local.date() == today
                and local.hour == or_hour
                and local.minute == or_minute):
            return df.loc[ts], ts
    return None, None


def get_latest_bar(df: pd.DataFrame):
    """Return the most recent completed bar."""
    if df.empty:
        return None
    return df.iloc[-1]
