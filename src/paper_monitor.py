"""Watch the saved SPY paper order until completion or Ctrl-C. Read only."""
import argparse
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from decimal import InvalidOperation
from zoneinfo import ZoneInfo

from src.alpaca_paper import AlpacaPaperBroker, PaperError, field, number
from src.paper_order import CLIENT_ID, RUNS, validate_order

FINAL = {"filled", "canceled", "expired", "rejected", "replaced"}
PACIFIC = ZoneInfo("America/Los_Angeles")


def saved_id(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT client_id, broker_id FROM tracking").fetchall()
    if len(rows) != 1 or rows[0][0] != CLIENT_ID or not rows[0][1]:
        raise PaperError("Expected one confirmed paper order. Check status.")
    return rows[0][1]


def describe(order, expected):
    broker_id, status, filled = validate_order(order)
    if broker_id != expected:
        raise PaperError("Broker ID differs from the saved order.")
    if (status == "filled") != (filled == 1):
        raise PaperError("Inconsistent fill status.")
    line = f"PAPER {CLIENT_ID} | SPY BUY 1 | {status} | filled {filled}/1"
    if filled:
        price = number(order, "filled_avg_price")
        if price <= 0:
            raise PaperError("Invalid average fill price.")
        line += f" | average ${price}"
    if status == "filled":
        stamp = datetime.fromisoformat(field(order, "filled_at"))
        if stamp.tzinfo is None:
            raise PaperError("Missing fill time zone.")
        line += stamp.astimezone(PACIFIC).strftime(" | filled at %Y-%m-%d %H:%M:%S %Z")
    return line, status in FINAL


def watch(broker, expected, once=False):
    previous = None
    while True:
        line, done = describe(broker.order_by_id(CLIENT_ID), expected)
        if line != previous:
            print(datetime.now(PACIFIC).strftime("%Y-%m-%d %H:%M:%S %Z"), line, flush=True)
            previous = line
        if once or done:
            return
        time.sleep(30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="check once and exit")
    args = parser.parse_args()
    try:
        expected = saved_id(RUNS / "spy-paper.sqlite")
        with closing(AlpacaPaperBroker()) as broker:
            watch(broker, expected, args.once)
    except KeyboardInterrupt:
        print("Monitor stopped. Order unchanged by monitor.")
    except PaperError as exc:
        parser.exit(1, f"STOP | {exc}\n")
    except (sqlite3.Error, OSError, ValueError, TypeError, InvalidOperation, OverflowError):
        parser.exit(1, "STOP | Check saved tracking and paper order data. Do not resubmit.\n")


if __name__ == "__main__":
    main()
