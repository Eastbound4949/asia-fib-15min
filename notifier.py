"""Telegram notifications for the Asia Session Fib Bot."""
import logging
import requests

log = logging.getLogger(__name__)


def send(token: str, chat_id: str, text: str) -> bool:
    if not token or token.startswith("YOUR_"):
        log.warning("Telegram not configured — skipping notification")
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        r = requests.post(url, json={"chat_id": chat_id, "text": text,
                                     "parse_mode": "Markdown"}, timeout=10)
        r.raise_for_status()
        return True
    except Exception as e:
        log.error(f"Telegram send failed: {e}")
        return False


def fmt_startup(ticker, account, paper):
    mode = "PAPER TRADING" if paper else "LIVE TRADING"
    return (
        f"*XAUUSD ASIA SESSION BOT STARTED*\n"
        f"Ticker:   `{ticker}`\n"
        f"Mode:     `{mode}`\n"
        f"Account:  `${account:,.2f}`\n"
        f"Strategy: Asia Session 15-min OR Fib Breakout\n"
        f"Session:  10:00 AM Sydney | Fib 0.79 | RR 2.0:1 | Risk 1%"
    )


def fmt_setup(direction, or_high, or_low, key_fib, sl, tp, rr, or_time):
    arrow = "SHORT" if direction == "short" else "LONG"
    emoji = "SELL" if direction == "short" else "BUY"
    rng = or_high - or_low
    return (
        f"*XAUUSD — OR SETUP ({emoji})*\n"
        f"OR Time:    `{or_time}`\n"
        f"OR Range:   `{or_low:.2f}` - `{or_high:.2f}` ({rng:.2f} pts)\n"
        f"Direction:  `{arrow}`\n"
        f"*Fib Level: `{key_fib:.2f}` (entry trigger)*\n"
        f"Stop:       `{sl:.2f}`\n"
        f"Target:     `{tp:.2f}` (RR {rr}:1)\n"
        f"_Waiting for price to touch fib level..._"
    )


def fmt_entry(direction, entry, sl, tp, risk_pts, dollar_risk, account, rr):
    arrow = "SHORT" if direction == "short" else "LONG"
    emoji = "SHORT" if direction == "short" else "LONG"
    return (
        f"*XAUUSD — ENTRY ({emoji})*\n"
        f"Direction:  `{arrow}`\n"
        f"Entry:      `{entry:.2f}`\n"
        f"Stop:       `{sl:.2f}`  ({risk_pts:.2f} pts)\n"
        f"Target:     `{tp:.2f}`  (RR {rr}:1)\n"
        f"$ Risk:     `${dollar_risk:.2f}`  ({dollar_risk/account*100:.1f}% of account)\n"
        f"Account:    `${account:,.2f}`\n"
        f"Mode:       `PAPER`"
    )


def fmt_breakeven(entry):
    return (
        f"*XAUUSD — BREAKEVEN*\n"
        f"SL moved to entry: `{entry:.2f}`\n"
        f"_Trade now risk-free_"
    )


def fmt_exit(direction, outcome, entry, exit_price, pnl_r, dollar_pnl, balance):
    emoji = "WINNER" if pnl_r > 0 else ("BREAKEVEN" if pnl_r == 0.0 else ("TIMEOUT" if "session" in outcome.lower() or "day" in outcome.lower() else "LOSS"))
    icon  = "+" if pnl_r >= 0 else "-"
    return (
        f"*XAUUSD — TRADE CLOSED [{emoji}]*\n"
        f"Direction:  `{direction.upper()}`\n"
        f"Entry:      `{entry:.2f}`\n"
        f"Exit:       `{exit_price:.2f}`\n"
        f"Outcome:    `{outcome.upper()}`\n"
        f"P/L:        `{pnl_r:+.2f}R  =  ${dollar_pnl:+.2f}`\n"
        f"Balance:    `${balance:,.2f}`"
    )


def fmt_daily_summary(date_str, trades, daily_pnl, balance):
    emoji = "UP" if daily_pnl >= 0 else "DOWN"
    return (
        f"*XAUUSD ASIA BOT — Daily Summary [{emoji}]* ({date_str})\n"
        f"Trades:   `{trades}`\n"
        f"Daily P/L: `${daily_pnl:+.2f}`\n"
        f"Balance:  `${balance:,.2f}`"
    )


def fmt_no_trade(reason):
    return f"*XAUUSD ASIA BOT — No trade today*\n_{reason}_"
