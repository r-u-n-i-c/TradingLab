"""One supervised Alpaca paper order. Repeated commands only reconcile."""
import argparse
import sqlite3
from contextlib import closing
from decimal import InvalidOperation
from datetime import datetime
from zoneinfo import ZoneInfo

from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest

from src.alpaca_paper import (PAPER, AlpacaPaperBroker, PaperError, PaperHTTPError,
                          PaperSession, field, number)
from src.recovery import PROJECT, record_intent

RUNS = PROJECT / "runs"
CLIENT_ID = "tradinglab-spy-buy-001"
ORDER = dict(symbol="SPY", side="buy", qty=1, type="market", time_in_force="day",
             extended_hours=False, client_order_id=CLIENT_ID)


def require_running():
    try:
        (RUNS / "paper.pause").lstat()
    except FileNotFoundError:
        return
    raise PaperError("Paused. Status is still available. Resume does not submit.")


class SupervisedSession(PaperSession):
    armed = False

    def request(self, method, url, **kwargs):
        if method == "GET" and url == PAPER + "clock":
            return self._send_checked(method, url, **kwargs)
        if method != "POST":
            return super().request(method, url, **kwargs)
        if not self.armed or url != PAPER + "orders" or kwargs.get("json") != ORDER:
            raise PaperError("Blocked unauthorized order request.")
        self.armed = False
        require_running()
        return self._send_checked(method, url, **kwargs)


class SupervisedBroker(AlpacaPaperBroker):
    session_class = SupervisedSession

    def find(self):
        try:
            result = self.order_by_id(CLIENT_ID)
            if not isinstance(result, dict):
                raise PaperError("Invalid broker lookup response.")
            return result
        except PaperHTTPError as exc:
            if exc.status == 404:
                return None
            raise

    def preflight(self):
        account = self._client.get_account()
        if (field(account, "status") != "ACTIVE" or account.get("trading_blocked") is not False
                or account.get("account_blocked") is not False
                or account.get("trade_suspended_by_user") is True
                or number(account, "buying_power") <= 0):
            raise PaperError("Account restricted or no buying power.")
        # Read orders first so a fill between reads cannot make a buy disappear.
        orders = self._client.get_orders(filter=GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500))
        check_limits(ORDER["symbol"], ORDER["qty"], self._client.get_all_positions(), orders)

    def market_hours(self):
        clock = self._client.get_clock()
        if isinstance(clock, dict) and clock.get("is_open") is True:
            return "Regular session open"
        if not isinstance(clock, dict) or clock.get("is_open") is not False:
            raise PaperError("Market clock unavailable.")
        opening = datetime.fromisoformat(field(clock, "next_open"))
        if opening.tzinfo is None:
            raise PaperError("Missing market time zone.")
        pacific = opening.astimezone(ZoneInfo("America/Los_Angeles"))
        return f"Closed | Next regular open {pacific:%Y-%m-%d %H:%M %Z}"

    def send_once(self):
        request = MarketOrderRequest(**ORDER)
        self._client._session.armed = True
        try:
            return self._client.submit_order(order_data=request)
        finally:
            self._client._session.armed = False


def check_limits(symbol, qty, positions, orders):
    if symbol != "SPY" or type(qty) is not int or qty != 1:
        raise PaperError("Only one whole SPY share is permitted.")
    if not isinstance(positions, list) or not isinstance(orders, list) or len(orders) >= 500:
        raise PaperError("Incomplete broker data.")
    # A full one-share BUY leaves zero room for existing or reserved SPY.
    for position in positions:
        if field(position, "symbol") == symbol and number(position, "qty") != 0:
            raise PaperError("Existing SPY position. One-share limit blocks this order.")
    for order in orders:
        if not isinstance(order, dict) or order.get("legs") or field(order, "symbol") == symbol:
            raise PaperError("Open SPY or complex order. Cannot reserve another share.")


def validate_order(order):
    if (not isinstance(order, dict) or any(order.get(k) != ORDER[k] for k in
            ("client_order_id", "symbol", "side", "type", "time_in_force"))
            or number(order, "qty") != 1 or order.get("extended_hours") is not False):
        raise PaperError("Missing or conflicting order. Check Alpaca. Do not resubmit.")
    status = field(order, "status")
    broker_id = field(order, "id")
    filled = number(order, "filled_qty")
    if not 0 <= filled <= 1:
        raise PaperError("Invalid filled quantity.")
    return broker_id, status, filled


def save_result(db, order):
    broker_id, status, filled = validate_order(order)
    with db:
        updated = db.execute("""UPDATE tracking SET broker_id=?, status=?, filled=?
            WHERE client_id=? AND (broker_id IS NULL OR broker_id=?)""",
            (broker_id, status, str(filled), CLIENT_ID, broker_id))
        if updated.rowcount != 1:
            raise PaperError("Conflicting broker order ID.")
        # ACCEPTED here means a matching broker record exists. Display actual status separately.
        db.execute("UPDATE intent SET state='ACCEPTED' WHERE order_id=?", (CLIENT_ID,))
    return f"PAPER {CLIENT_ID} | SPY BUY 1 | Alpaca status {status} | filled {filled}/1"


def reconcile(db, broker):
    try:
        return save_result(db, broker.find())
    except Exception:
        with db:
            db.execute("UPDATE intent SET state='UNKNOWN' WHERE order_id=?", (CLIENT_ID,))
        raise


def execute(db, broker, action):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS tracking (
            client_id TEXT PRIMARY KEY, symbol TEXT, kind TEXT, tif TEXT,
            broker_id TEXT, status TEXT, filled TEXT)""")
        saved = db.execute("SELECT client_id,symbol,kind,tif FROM tracking").fetchall()
        if saved and saved != [(CLIENT_ID, "SPY", "market", "day")]:
            raise PaperError("Unexpected local tracking data.")
        if saved:
            intent = db.execute("SELECT order_id,side,quantity FROM intent").fetchall()
            if intent != [(CLIENT_ID, "BUY", 1)]:
                raise PaperError("Conflicting local intent. Do not resubmit.")
        else:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='intent'").fetchone():
                raise PaperError("Incomplete local tracking. Do not resubmit.")
            existing = broker.find()
            if existing is None:
                if action == "status":
                    return "No order found for " + CLIENT_ID
                require_running()
                broker.preflight()
                if action == "preview":
                    return (f"PAPER preview | BUY 1 SPY | MARKET DAY | regular hours | {CLIENT_ID}\n"
                            + broker.market_hours())
                if action != "submit":
                    raise PaperError("Manual submission required.")
                require_running()
            if not record_intent(db, CLIENT_ID, "PENDING"):
                raise PaperError("Existing intent. Do not resubmit.")
            db.execute("INSERT INTO tracking(client_id,symbol,kind,tif) VALUES (?, 'SPY','market','day')",
                       (CLIENT_ID,))
    # Both rows are durable before the one permitted POST. Restarts only read.
    if saved:
        return reconcile(db, broker)
    if existing is not None:
        return save_result(db, existing)
    try:
        return save_result(db, broker.send_once())
    except (PaperError, ValueError, InvalidOperation, TypeError):
        with db:
            db.execute("UPDATE intent SET state='UNKNOWN' WHERE order_id=?", (CLIENT_ID,))
        return reconcile(db, broker)


def command(action):
    RUNS.mkdir(exist_ok=True)
    pause = RUNS / "paper.pause"
    if action == "pause":
        pause.touch()
        return "Paused new submissions. Existing orders are unchanged."
    if action == "resume":
        pause.unlink(missing_ok=True)
        return "Resumed. No order sent."
    with closing(SupervisedBroker()) as broker, closing(sqlite3.connect(RUNS / "spy-paper.sqlite")) as db:
        return execute(db, broker, action)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("preview", "status", "pause", "resume", "submit"))
    parser.add_argument("--confirm", choices=["BUY-1-SPY"])
    args = parser.parse_args(argv)
    if args.action == "submit" and not args.confirm:
        parser.error("Manual submission requires --confirm BUY-1-SPY")
    try:
        print(command(args.action))
    except PaperError as exc:
        parser.exit(1, f"STOP | {exc} Check status before taking further action.\n")
    except (OSError, sqlite3.Error, ValueError, InvalidOperation, TypeError):
        parser.exit(1, "STOP | Storage or broker data error. Check status. Do not resubmit.\n")


if __name__ == "__main__":
    main()
