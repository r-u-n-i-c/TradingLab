"""Read-only Alpaca paper account snapshot via alpaca-py."""
import argparse
from decimal import Decimal, InvalidOperation

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest
from requests import Session, RequestException, Timeout

from src.paper_keys import CredentialError, load_pair

PAPER = "https://paper-api.alpaca.markets/v2/"
READS = {PAPER + name for name in ("account", "positions", "orders", "orders:by_client_order_id")}


class PaperError(Exception):
    pass


class PaperHTTPError(PaperError):
    def __init__(self, status, hint):
        self.status = status
        super().__init__(f"Alpaca paper HTTP {status}. {hint}")


class PaperSession(Session):
    """Limit the SDK transport to the four approved reads."""
    def request(self, method, url, **kwargs):
        if method != "GET" or url not in READS:
            raise PaperError("Blocked request outside the paper read-only interface.")
        return self._send_checked(method, url, **kwargs)

    def _send_checked(self, method, url, **kwargs):
        kwargs.update(timeout=(5, 10), allow_redirects=False)
        try:
            response = super().request(method, url, **kwargs)
        except Timeout:
            raise PaperError("Alpaca paper request timed out. Check order status.") from None
        except RequestException:
            raise PaperError("Cannot reach Alpaca paper. Check network and TLS settings.") from None
        if response.status_code != 200:
            hint = {401: "Check paper credentials.", 403: "Check paper account permissions.",
                    429: "Rate limited. Try later."}.get(response.status_code, "Read failed.")
            raise PaperHTTPError(response.status_code, hint)
        return response


class AlpacaPaperBroker:
    session_class = PaperSession

    def __init__(self):
        try:
            key, secret = load_pair()
        except CredentialError as exc:
            raise PaperError(str(exc)) from None
        self._client = TradingClient(api_key=key, secret_key=secret, paper=True, raw_data=True)
        # alpaca-py 0.45.0 has no public session/timeout constructor argument.
        self._client._session.close()
        self._client._session = self.session_class()

    def close(self):
        self._client._session.close()

    def snapshot(self):
        account = self._client.get_account()
        positions = self._client.get_all_positions()
        orders = self._client.get_orders(filter=GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500))
        return format_snapshot(account, positions, orders)

    def order_by_id(self, order_id):
        return self._client.get_order_by_client_id(order_id)

    def lookup(self, order_id):
        """Match FakeBroker.lookup for verified, active quantity orders only."""
        order = self.order_by_id(order_id)
        if (field(order, "client_order_id") != order_id
                or field(order, "status") not in {"accepted", "new", "partially_filled"}
                or field(order, "side") not in {"buy", "sell"}):
            raise PaperError("Order unresolved. Do not resubmit.")
        return order["side"].upper(), number(order, "qty")


def field(row, name):
    value = row.get(name) if isinstance(row, dict) else None
    if not isinstance(value, str) or not value or not value.isprintable():
        raise PaperError(f"Invalid or missing {name}.")
    return value


def number(row, name):
    value = Decimal(field(row, name))
    if not value.is_finite():
        raise PaperError(f"Invalid {name}.")
    return value


def format_snapshot(account, positions, orders):
    if not isinstance(positions, list) or not isinstance(orders, list):
        raise PaperError("Invalid positions or orders response.")
    if len(orders) >= 500:
        raise PaperError("Order limit reached. Cannot confirm a complete snapshot.")
    status = field(account, "status")
    flags = [account.get(k) for k in ("trading_blocked", "account_blocked")]
    if any(type(flag) is not bool for flag in flags):
        raise PaperError("Missing account restrictions.")
    lines = ["Alpaca PAPER | read only", f"Status {status} | Buying power {number(account, 'buying_power')} | Cash {number(account, 'cash')} "
             f"| Equity {number(account, 'equity')}", f"Positions {len(positions)}"]
    for position in positions:
        lines.append(f"  {field(position, 'symbol')} {number(position, 'qty')}")
    lines.append(f"Open orders {len(orders)}")
    for order in orders:
        if not isinstance(order, dict):
            raise PaperError("Invalid open order.")
        qty = number(order, "qty") if order.get("qty") is not None else number(order, "notional")
        unit = "units" if order.get("qty") is not None else "notional"
        lines.append(f"  {field(order, 'symbol')} {field(order, 'side')} {qty} {unit} "
                     f"| {field(order, 'status')} | filled {number(order, 'filled_qty')} units")
    if status != "ACTIVE" or any(flags):
        lines.append("PAUSE | Account inactive or restricted")
    elif orders:
        lines.append("WAIT | Open orders require reconciliation")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        broker = AlpacaPaperBroker()
        try:
            report = broker.snapshot()
        finally:
            broker.close()
    except PaperError as exc:
        parser.exit(1, f"PAUSE | {exc}\n")
    except (ValueError, InvalidOperation, TypeError, RequestException):
        parser.exit(1, "PAUSE | Invalid Alpaca response. No complete snapshot.\n")
    print(report)


if __name__ == "__main__":
    main()
