"""
config.example.py — copied to config.py on Railway startup.
Set real values as Railway environment variables; do NOT commit config.py.
"""
import os

# ── Telegram ──────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN",   "YOUR_TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "YOUR_TELEGRAM_CHAT_ID")

# ── Instrument ────────────────────────────────────────────────────────────────
TICKER = os.environ.get("TICKER", "GC=F")   # Gold futures (XAUUSD proxy)
NAME   = "XAUUSD Asia Session Fib Breakout"

# ── Strategy params ───────────────────────────────────────────────────────────
FIB_RATIO        = float(os.environ.get("FIB_RATIO",        "0.79"))  # OTE level (backtest-optimised)
RR_TARGET        = float(os.environ.get("RR_TARGET",        "2.0"))   # take-profit R:R
SL_ATR_BUFFER    = float(os.environ.get("SL_ATR_BUFFER",    "0.3"))   # ATR multiples beyond OR extreme
ATR_PERIOD       = int(os.environ.get("ATR_PERIOD",         "14"))
SESSION_HOURS    = int(os.environ.get("SESSION_HOURS",      "5"))     # max hours after OR to stay in trade

# ── Session timing (Australia/Sydney handles DST automatically) ───────────────
OR_HOUR          = int(os.environ.get("OR_HOUR",   "10"))  # 10:00 AM Sydney
OR_MINUTE        = int(os.environ.get("OR_MINUTE", "0"))
TIMEZONE         = os.environ.get("TIMEZONE", "Australia/Sydney")

# ── Account / risk ────────────────────────────────────────────────────────────
PAPER_TRADING      = os.environ.get("PAPER_TRADING", "true").lower() == "true"
ACCOUNT_SIZE       = float(os.environ.get("ACCOUNT_SIZE",       "1000.0"))
RISK_PER_TRADE_PCT = float(os.environ.get("RISK_PER_TRADE_PCT", "1.0"))
MAX_DAILY_LOSS_PCT = float(os.environ.get("MAX_DAILY_LOSS_PCT", "3.0"))
MAX_TRADES_PER_DAY = int(os.environ.get("MAX_TRADES_PER_DAY",  "1"))

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_FILE  = os.environ.get("LOG_FILE",  "trades_log.csv")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
STATE_FILE = os.environ.get("STATE_FILE", "bot_state.json")

# ── Live execution relay (MT5 EA polls this) ──────────────────────────────────
# MT5's hosted VPS is EA-only (no Python/Flask there). When enabled, every
# paper "TRADE ENTERED" queues a signal via signal_server.push_signal();
# AsiaFibSignalRelay_EA.mq5 polls GET /signal (WebRequest) and executes it.
# Paper balance tracking continues unchanged for comparison.
LIVE_TRADING_ENABLED = os.environ.get("LIVE_TRADING_ENABLED", "false").lower() == "true"
SIGNAL_SECRET        = os.environ.get("SIGNAL_SECRET", "")
SIGNAL_PORT          = int(os.environ.get("PORT", os.environ.get("SIGNAL_PORT", "8080")))
BRIDGE_SYMBOL        = os.environ.get("BRIDGE_SYMBOL", "GOLD")      # broker symbol (Admirals: GOLD)
BRIDGE_CONTRACT_SIZE = float(os.environ.get("BRIDGE_CONTRACT_SIZE", "100"))  # 1 lot = 100oz
BRIDGE_LOT_STEP      = float(os.environ.get("BRIDGE_LOT_STEP",      "0.01"))
BRIDGE_MIN_LOT       = float(os.environ.get("BRIDGE_MIN_LOT",       "0.01"))
