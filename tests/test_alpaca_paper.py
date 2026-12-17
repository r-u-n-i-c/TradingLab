"""Use the installed SDK with HTTP transport mocked before any network I/O."""
import io
import json
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from requests import ConnectionError, Response, Timeout

from src import alpaca_paper as paper


def reply(data, code=200):
    response = Response()
    response.status_code = code
    response._content = json.dumps(data).encode()
    return response


class PaperTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, ALPACA_PAPER_KEY_ID="test-id",
                         ALPACA_PAPER_SECRET_KEY="mock-secret",
                         APCA_API_BASE_URL="https://api.alpaca.markets")
        env.start()
        self.addCleanup(env.stop)
        transport = patch("requests.Session.send")
        self.send = transport.start()
        self.addCleanup(transport.stop)
        self.broker = paper.AlpacaPaperBroker()
        self.addCleanup(self.broker.close)
        self.account = dict(status="ACTIVE", cash="100.50", equity="123.00",
                            buying_power="210.00", trading_blocked=False, account_blocked=False)

    def responses(self, positions, orders):
        self.send.side_effect = [reply(self.account), reply(positions), reply(orders)]

    def test_paper_only_gets_and_partial_fill(self):
        self.responses([dict(symbol="TEST", qty="1")],
                       [dict(symbol="TEST", qty="2", filled_qty="1", side="buy",
                             status="partially_filled")])
        result = self.broker.snapshot()
        calls = self.send.call_args_list
        self.assertEqual(len(calls), 3)
        for item, resource in zip(calls, ["account", "positions", "orders"]):
            request = item.args[0]
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.split("?")[0], "https://paper-api.alpaca.markets/v2/" + resource)
            self.assertEqual(request.headers["APCA-API-KEY-ID"], "test-id")
            self.assertEqual(request.headers["APCA-API-SECRET-KEY"], "mock-secret")
            self.assertFalse(item.kwargs["allow_redirects"])
            self.assertEqual(item.kwargs["timeout"], (5, 10))
        self.assertEqual(parse_qs(urlsplit(request.url).query), {"status": ["open"], "limit": ["500"]})
        for value in ("Buying power 210.00", "TEST 1", "WAIT", "filled 1 units"):
            self.assertIn(value, result)
        self.assertNotIn("mock-secret", result)
        self.assertFalse(hasattr(self.broker, "submit"))

    def test_transport_rejects_live_and_writes(self):
        with paper.PaperSession() as session:
            for method, url in [("GET", "https://api.alpaca.markets/v2/account"),
                                ("POST", paper.PAPER + "orders"), ("DELETE", paper.PAPER + "orders")]:
                with self.assertRaises(paper.PaperError):
                    session.request(method, url)
        self.send.assert_not_called()

    def test_no_credentials_or_placeholders(self):
        for value in ("", "YOUR_PAPER_SECRET_KEY", "bad\nheader"):
            with patch.dict(os.environ, ALPACA_PAPER_SECRET_KEY=value), self.assertRaises(paper.PaperError):
                paper.AlpacaPaperBroker()
        self.send.assert_not_called()

    def test_lookup_same_client_id(self):
        self.send.return_value = reply(dict(client_order_id="stable-1", status="new", side="buy", qty="1"))
        self.assertEqual(self.broker.lookup("stable-1"), ("BUY", 1))
        self.assertEqual(self.send.call_args.args[0].url,
                         paper.PAPER + "orders:by_client_order_id?client_order_id=stable-1")

    def test_unresolved_lookup(self):
        for key, status in [("different", "new"), ("stable-1", "canceled")]:
            self.send.return_value = reply(dict(client_order_id=key, status=status, side="buy", qty="1"))
            with self.assertRaises(paper.PaperError):
                self.broker.lookup("stable-1")

    def test_redirect_auth_and_rate_errors(self):
        for status in (301, 401, 403, 429, 500):
            self.send.return_value = reply({"message": "mock-secret"}, status)
            with self.assertRaisesRegex(paper.PaperError, str(status)) as err:
                self.broker.snapshot()
            self.assertNotIn("mock-secret", str(err.exception))
        self.assertEqual(self.send.call_count, 5)

    def test_cli_sanitizes_connection_errors(self):
        for exc, message in [(Timeout, "timed out"), (ConnectionError, "Cannot reach")]:
            self.send.side_effect = exc("mock-secret")
            stderr = io.StringIO()
            with patch("sys.argv", ["alpaca_paper.py"]), redirect_stderr(stderr), self.assertRaises(SystemExit):
                paper.main()
            self.assertIn(message, stderr.getvalue())
            self.assertNotIn("mock-secret", stderr.getvalue())

    def test_restricted_account(self):
        self.account["trading_blocked"] = True
        self.responses([], [])
        self.assertIn("PAUSE", self.broker.snapshot())

    def test_invalid_or_incomplete_snapshot(self):
        for orders in (None, [None], [{}] * 500):
            self.responses([], orders)
            with self.assertRaises(paper.PaperError):
                self.broker.snapshot()

    def test_empty_account(self):
        self.responses([], [])
        self.assertIn("Positions 0\nOpen orders 0", self.broker.snapshot())
