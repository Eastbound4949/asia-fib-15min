"""
bot.py — XAUUSD Asia Session Opening Range Fibonacci Breakout
=============================================================
Paper-trading bot. Railway worker. Runs every 2 min during Asia session.

Strategy (3 timeframes):
  15-min : 10:00 AM Sydney → OR candle → fib level calculated
  2-min  : watch for FVG (Fair Value Gap) when price reaches fib zone
  Entry  : FVG at fib level confirmed → enter at fib price
  SL: beyond OR extreme + ATR buffer | TP: 2.0R | BE: move SL at 1R

  Bullish OR (low first) → SHORT | Bearish OR (high first) → LONG

Data: yfinance GC=F 15-min (OR) + 2-min (FVG entry)
Deploy: Railway worker — set env vars for Telegram + params
"""

import csv
import logging
import os
import sys
from datetime import datetime, date
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler

# ── Config bootstrap ──────────────────────────────────────────────────────────
if not os.path.exists("config.py"):
    import shutil
    if os.path.exists("config.example.py"):
        shutil.copy("config.example.py", "config.py")
    else:
        sys.exit("Missing config.py and config.example.py")

import config
import notifier
import signal_server
import state as st
from data_feed import fetch_15m, fetch_2m, compute_atr, get_or_bar, get_latest_bar
from strategy import build_setup, fib_touched, check_sl_hit, check_tp_hit, check_breakeven, detect_fvg_entry

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

TZ = ZoneInfo(config.TIMEZONE)
bot_state: st.BotState = None


# ── Helpers ───────────────────────────────────────────────────────────────────
def _notify(text: str):
    notifier.send(config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID, text)


def _log_trade(outcome, direction, entry, exit_price, pnl_r, dollar_pnl, balance):
    file_exists = os.path.isfile(config.LOG_FILE)
    with open(config.LOG_FILE, "a", newline="") as f:
        w = csv.writer(f)
        if not file_exists:
            w.writerow(["timestamp", "ticker", "direction", "entry", "stop",
                        "target", "exit_price", "outcome", "pnl_r",
                        "dollar_pnl", "balance"])
        w.writerow([
            datetime.now(TZ).isoformat(),
            config.TICKER,
            direction,
            round(entry, 2),
            round(bot_state.stop_price, 2),
            round(bot_state.target_price, 2),
            round(exit_price, 2),
            outcome,
            round(pnl_r, 3),
            round(dollar_pnl, 2),
            round(balance, 2),
        ])


def _close_trade(outcome: str, exit_price: float):
    global bot_state
    risk = bot_state.dollar_risk
    entry = bot_state.entry_price
    rp = bot_state.risk_pts

    if outcome == "win":
        pnl_r = config.RR_TARGET
    else:
        raw = (entry - exit_price) if bot_state.direction == "short" else (exit_price - entry)
        pnl_r = raw / rp if rp > 0 else 0.0

    dollar_pnl = pnl_r * risk
    bot_state.balance += dollar_pnl
    bot_state.balance = max(bot_state.balance, 0.0)
    bot_state.daily_pnl += dollar_pnl
    bot_state.total_trades += 1
    if pnl_r > 0:
        bot_state.total_wins += 1

    log.info(
        f"TRADE CLOSED | {outcome.upper()} | {bot_state.direction.upper()} | "
        f"entry={entry:.2f} exit={exit_price:.2f} | "
        f"P/L={pnl_r:+.2f}R = ${dollar_pnl:+.2f} | balance=${bot_state.balance:,.2f}"
    )
    _notify(notifier.fmt_exit(
        bot_state.direction, outcome, entry, exit_price,
        pnl_r, dollar_pnl, bot_state.balance
    ))
    _log_trade(outcome, bot_state.direction, entry, exit_price,
               pnl_r, dollar_pnl, bot_state.balance)

    # Reset trade state
    bot_state.in_trade = False
    bot_state.setup_active = False
    bot_state.direction = ""
    bot_state.entry_price = 0.0
    bot_state.stop_price = 0.0
    bot_state.target_price = 0.0
    bot_state.risk_pts = 0.0
    bot_state.dollar_risk = 0.0
    bot_state.be_triggered = False
    bot_state.entry_time = ""
    bot_state.or_time = ""
    st.save(bot_state)


def _send_live_signal(setup, dollar_risk: float):
    """Queue an entry signal for the MT5 EA to pick up via /signal poll.

    Best-effort: paper balance/state tracking already happened in
    _enter_trade — this just hands the EA what it needs to mirror the trade.
    """
    if not config.LIVE_TRADING_ENABLED:
        return

    sl_points = setup.risk_pts
    tp_points = setup.risk_pts * config.RR_TARGET
    raw_lots = dollar_risk / (sl_points * config.BRIDGE_CONTRACT_SIZE)
    lots = max(config.BRIDGE_MIN_LOT,
               round(raw_lots / config.BRIDGE_LOT_STEP) * config.BRIDGE_LOT_STEP)

    payload = {
        "symbol": config.BRIDGE_SYMBOL,
        "direction": "sell" if setup.direction == "short" else "buy",
        "volume": round(lots, 2),
        "sl_points": round(sl_points, 2),
        "tp_points": round(tp_points, 2),
        "client_tag": f"asiafib-{setup.or_time}",
    }
    signal_server.push_signal(payload)
    _notify(
        f"*LIVE SIGNAL QUEUED*\n{payload['direction'].upper()} "
        f"{payload['volume']} lots {payload['symbol']} | "
        f"SL {payload['sl_points']}pts / TP {payload['tp_points']}pts\n"
        f"Waiting for EA poll..."
    )


def _enter_trade(setup, current_price: float):
    global bot_state
    dollar_risk = bot_state.balance * (config.RISK_PER_TRADE_PCT / 100)

    bot_state.in_trade = True
    bot_state.direction = setup.direction
    bot_state.entry_price = current_price
    bot_state.stop_price = setup.sl
    bot_state.target_price = setup.tp
    bot_state.risk_pts = setup.risk_pts
    bot_state.dollar_risk = dollar_risk
    bot_state.be_triggered = False
    bot_state.entry_time = datetime.now(TZ).isoformat()
    bot_state.trades_today += 1
    st.save(bot_state)

    log.info(
        f"TRADE ENTERED | {setup.direction.upper()} | "
        f"entry={current_price:.2f} sl={setup.sl:.2f} tp={setup.tp:.2f} | "
        f"risk=${dollar_risk:.2f}"
    )
    _notify(notifier.fmt_entry(
        setup.direction, current_price, setup.sl, setup.tp,
        setup.risk_pts, dollar_risk, bot_state.balance, config.RR_TARGET
    ))
    _send_live_signal(setup, dollar_risk)


def _session_reset():
    global bot_state
    today_str = str(date.today())
    if bot_state.last_session_date == today_str:
        return
    if bot_state.trades_today > 0:
        _notify(notifier.fmt_daily_summary(
            bot_state.last_session_date, bot_state.trades_today,
            bot_state.daily_pnl, bot_state.balance
        ))
    bot_state.trades_today = 0
    bot_state.daily_pnl = 0.0
    bot_state.setup_active = False
    bot_state.last_session_date = today_str
    st.save(bot_state)
    log.info(f"New session: {today_str} | balance=${bot_state.balance:,.2f}")


def _is_session_expired(or_time_str: str) -> bool:
    """True if SESSION_HOURS have elapsed since OR bar."""
    if not or_time_str:
        return False
    try:
        from datetime import timezone
        or_dt = datetime.fromisoformat(or_time_str)
        if or_dt.tzinfo is None:
            or_dt = or_dt.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(TZ) - or_dt.astimezone(TZ)).total_seconds() / 3600
        return elapsed >= config.SESSION_HOURS
    except Exception:
        return False


# ── Main tick ─────────────────────────────────────────────────────────────────
def tick():
    """Called every 2 minutes by scheduler during Asia session."""
    global bot_state

    now = datetime.now(TZ)
    _session_reset()

    # Outside Asia session window? Skip. (10 AM to 10 AM + SESSION_HOURS)
    session_start_h = config.OR_HOUR
    session_end_h   = config.OR_HOUR + config.SESSION_HOURS
    in_window = session_start_h <= now.hour < session_end_h and now.weekday() < 5
    if not in_window:
        log.debug(f"Outside session ({now.strftime('%H:%M %Z')}) — skipping")
        return

    # Daily limits
    if bot_state.trades_today >= config.MAX_TRADES_PER_DAY and not bot_state.in_trade:
        log.info("Max trades/day reached")
        return
    daily_loss_pct = abs(bot_state.daily_pnl / bot_state.balance * 100) if bot_state.daily_pnl < 0 else 0
    if daily_loss_pct >= config.MAX_DAILY_LOSS_PCT and not bot_state.in_trade:
        log.info(f"Daily loss limit: {daily_loss_pct:.1f}% — halted")
        return

    # Fetch data
    try:
        df = fetch_15m(config.TICKER, days=7)
    except Exception as e:
        log.error(f"Data fetch failed: {e}")
        return

    df["atr"] = compute_atr(df, config.ATR_PERIOD)
    latest = get_latest_bar(df)
    if latest is None:
        log.warning("No bars fetched")
        return

    # ── Manage active trade ───────────────────────────────────────────────────
    if bot_state.in_trade:
        direction = bot_state.direction
        entry     = bot_state.entry_price
        sl        = bot_state.stop_price
        tp        = bot_state.target_price
        rp        = bot_state.risk_pts

        # Session expiry
        if _is_session_expired(bot_state.or_time):
            log.info("Session expired — force closing trade")
            _close_trade("session_end", float(latest["close"]))
            return

        # SL hit
        if check_sl_hit(direction, sl, latest):
            _close_trade("loss", sl)
            return

        # TP hit
        if check_tp_hit(direction, tp, latest):
            _close_trade("win", tp)
            return

        # Breakeven trigger
        if not bot_state.be_triggered and check_breakeven(direction, entry, rp, latest):
            bot_state.stop_price = entry
            bot_state.be_triggered = True
            st.save(bot_state)
            log.info(f"BREAKEVEN triggered — SL moved to {entry:.2f}")
            _notify(notifier.fmt_breakeven(entry))

        log.info(
            f"IN TRADE | {direction.upper()} | "
            f"price={latest['close']:.2f} entry={entry:.2f} "
            f"sl={bot_state.stop_price:.2f} tp={tp:.2f} | "
            f"{'BE' if bot_state.be_triggered else 'OPEN'}"
        )
        return

    # ── Look for setup if no active setup ────────────────────────────────────
    if not bot_state.setup_active:
        # Only look for OR bar at/after session open time
        if now.hour < config.OR_HOUR:
            return

        or_bar, or_ts = get_or_bar(df, TZ, config.OR_HOUR, config.OR_MINUTE)
        if or_bar is None:
            log.debug(f"OR bar ({config.OR_HOUR}:{config.OR_MINUTE:02d} Sydney) not yet available")
            return

        import pandas as _pd
        raw_atr = df.loc[or_ts, "atr"] if or_ts in df.index else float("nan")
        atr_val = float(raw_atr) if not _pd.isna(raw_atr) else float(df["atr"].dropna().iloc[-1])

        setup = build_setup(or_bar, str(or_ts), atr_val,
                            config.FIB_RATIO, config.SL_ATR_BUFFER, config.RR_TARGET)
        if setup is None:
            log.info("OR bar invalid (doji / flat) — no setup today")
            _notify(notifier.fmt_no_trade("OR bar too flat — no setup today"))
            bot_state.trades_today = config.MAX_TRADES_PER_DAY  # prevent re-check
            st.save(bot_state)
            return

        # Store setup in state
        bot_state.setup_active = True
        bot_state.direction    = setup.direction
        bot_state.or_high      = setup.or_high
        bot_state.or_low       = setup.or_low
        bot_state.or_time      = str(or_ts)
        bot_state.key_fib      = setup.key_fib
        bot_state.stop_price   = setup.sl
        bot_state.target_price = setup.tp
        bot_state.risk_pts     = setup.risk_pts
        st.save(bot_state)

        log.info(
            f"SETUP | {setup.direction.upper()} | "
            f"OR {setup.or_low:.2f}-{setup.or_high:.2f} | "
            f"fib={setup.key_fib:.2f} sl={setup.sl:.2f} tp={setup.tp:.2f}"
        )
        _notify(notifier.fmt_setup(
            setup.direction, setup.or_high, setup.or_low,
            setup.key_fib, setup.sl, setup.tp,
            config.RR_TARGET, str(or_ts)
        ))
        return

    # ── Pending setup: watch for 2-min FVG at fib zone ───────────────────────
    if bot_state.setup_active and not bot_state.in_trade:
        # Expire setup if session window passed
        if _is_session_expired(bot_state.or_time):
            log.info("Session expired — fib zone never triggered")
            _notify(notifier.fmt_no_trade("Price never formed FVG at fib level — session expired"))
            bot_state.setup_active = False
            bot_state.trades_today = config.MAX_TRADES_PER_DAY
            st.save(bot_state)
            return

        # Reconstruct setup for FVG check
        from strategy import Setup as _Setup
        pending = _Setup(
            direction=bot_state.direction,
            key_fib=bot_state.key_fib,
            sl=bot_state.stop_price,
            tp=bot_state.target_price,
            risk_pts=bot_state.risk_pts,
            or_high=bot_state.or_high,
            or_low=bot_state.or_low,
            or_time=bot_state.or_time,
        )

        # Fetch 2-min data for FVG detection; fall back to 15-min fib touch
        triggered = False
        try:
            df_2m = fetch_2m(config.TICKER, days=3)
            if not df_2m.empty:
                triggered = detect_fvg_entry(df_2m, pending)
                if triggered:
                    log.info(
                        f"2-MIN FVG CONFIRMED | {pending.direction.upper()} | "
                        f"fib={pending.key_fib:.2f}"
                    )
            if not triggered:
                # Fallback: 15-min fib touch if 2-min data unavailable/no FVG yet
                triggered = fib_touched(pending, latest)
                if triggered:
                    log.info(
                        f"FIB TOUCH (15-min fallback) | {pending.direction.upper()} | "
                        f"fib={pending.key_fib:.2f}"
                    )
        except Exception as e:
            log.warning(f"2-min fetch failed ({e}) — using 15-min fib touch")
            triggered = fib_touched(pending, latest)

        if triggered:
            _enter_trade(pending, pending.key_fib)
        else:
            log.info(
                f"WATCHING | {pending.direction.upper()} | "
                f"fib={pending.key_fib:.2f} | "
                f"current={latest['close']:.2f} | "
                f"{'low=' + str(round(float(latest['low']),2)) if pending.direction=='short' else 'high=' + str(round(float(latest['high']),2))}"
            )


# ── Startup ───────────────────────────────────────────────────────────────────
def main():
    global bot_state

    log.info("=" * 60)
    log.info("  XAUUSD ASIA SESSION FIB BREAKOUT BOT")
    log.info(f"  Ticker:   {config.TICKER}")
    log.info(f"  Fib:      {config.FIB_RATIO} | RR: {config.RR_TARGET}:1 | Risk: {config.RISK_PER_TRADE_PCT}%")
    log.info(f"  Session:  {config.OR_HOUR}:00 Sydney | Window: {config.SESSION_HOURS}h")
    log.info(f"  Mode:     {'PAPER TRADING' if config.PAPER_TRADING else 'LIVE TRADING'}")
    log.info("=" * 60)

    bot_state = st.load(config.ACCOUNT_SIZE)
    log.info(f"State loaded | balance=${bot_state.balance:,.2f} | in_trade={bot_state.in_trade}")

    _notify(notifier.fmt_startup(config.TICKER, bot_state.balance, config.PAPER_TRADING))

    if config.LIVE_TRADING_ENABLED:
        signal_server.start_in_background()

    scheduler = BlockingScheduler(timezone=config.TIMEZONE)
    session_start = config.OR_HOUR
    session_end   = config.OR_HOUR + config.SESSION_HOURS
    scheduler.add_job(
        tick,
        trigger="cron",
        minute="*/2",
        hour=f"{session_start}-{session_end}",
        day_of_week="mon-fri",
        id="tick",
    )

    log.info(
        f"Scheduler started — every 2 min, "
        f"{session_start:02d}:00–{session_end:02d}:00 Sydney (Mon-Fri)"
    )
    tick()  # run immediately on startup

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Bot stopped.")
        st.save(bot_state)


if __name__ == "__main__":
    main()
