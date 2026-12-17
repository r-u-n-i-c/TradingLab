"""Exercise the actual SDK with all HTTP traffic intercepted."""
import json
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from requests import Timeout

from src import paper_order as po
from tests.test_alpaca_paper import reply


class SupervisedTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=po.PROJECT)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for mock in (patch.object(po, "RUNS", self.folder),
                     patch.dict(os.environ, ALPACA_PAPER_KEY_ID="mock", ALPACA_PAPER_SECRET_KEY="mock"),
                     patch("requests.Session.send")):
            self.http = mock.start()
            self.addCleanup(mock.stop)
        self.account = dict(status="ACTIVE", buying_power="10000", trading_blocked=False, account_blocked=False)
        self.order = dict(po.ORDER, id="mock-order", qty="1", filled_qty="0", status="new")
        self.db = self.folder / "spy-paper.sqlite"
        self.calls = []
        self.orders = []
        self.positions = []
        self.remote = None
        self.http.side_effect = self.route

    def route(self, request, **kwargs):
        self.assertTrue(request.url.startswith(po.PAPER))
        self.assertFalse(kwargs["allow_redirects"])
        self.calls.append(request.method)
        route = request.url[len(po.PAPER):].split("?")[0]
        if request.method == "POST":
            self.assertEqual(route, "orders")
            self.assertEqual(json.loads(request.body), po.ORDER)
            with closing(sqlite3.connect(self.db)) as db:
                self.assertEqual(db.execute("SELECT * FROM intent").fetchall(),
                                 [(po.CLIENT_ID, "BUY", 1, "PENDING")])
                self.assertEqual(db.execute("SELECT symbol FROM tracking").fetchone(), ("SPY",))
            self.remote = self.order
            return reply(self.order)
        self.assertEqual(request.method, "GET")
        if route == "clock":
            return reply(dict(is_open=False, next_open="2026-12-17T09:30:00-05:00"))
        if route == "orders:by_client_order_id":
            self.assertIn("client_order_id=" + po.CLIENT_ID, request.url)
            return reply(self.remote) if self.remote else reply({}, 404)
        return reply({"account": self.account, "orders": self.orders, "positions": self.positions}[route])

    def test_preview_and_status_read_only(self):
        self.assertIn("Next regular open 2026-12-17 06:30 PST", po.command("preview"))
        self.assertIn("No order", po.command("status"))
        self.assertNotIn("POST", self.calls)

    def test_exact_limits(self):
        for symbol, qty in [("QQQ", 1), ("SPY", 2), ("SPY", 0), ("SPY", -1), ("SPY", 0.5)]:
            with self.assertRaises(po.PaperError):
                po.check_limits(symbol, qty, [], [])

    def test_position_and_open_buy_cap(self):
        for qty in ["1", "0.01", "-1"]:
            self.positions = [dict(symbol="SPY", qty=qty)]
            with self.assertRaises(po.PaperError):
                po.command("submit")
        self.positions = []
        for order in [dict(qty="1"), dict(qty="1", filled_qty="0.6"), dict(notional="10")]:
            self.orders = [dict(order, symbol="SPY", side="buy")]
            with self.assertRaises(po.PaperError):
                po.command("submit")
        self.assertNotIn("POST", self.calls)

    def test_incomplete_and_blocked(self):
        self.orders = [{}] * 500
        with self.assertRaises(po.PaperError):
            po.command("submit")
        self.orders = []
        self.account["trading_blocked"] = True
        with self.assertRaises(po.PaperError):
            po.command("submit")
        self.assertNotIn("POST", self.calls)

    def test_existing_root_pause_survives_source_move(self):
        self.assertEqual(po.PROJECT, Path(__file__).resolve().parents[1])
        (self.folder / "paper.pause").touch()
        with self.assertRaises(po.PaperError):
            po.command("submit")
        self.assertNotIn("POST", self.calls)

    def test_pause_resume_and_status(self):
        po.command("pause")
        with self.assertRaises(po.PaperError):
            po.command("submit")
        po.command("status")
        po.command("resume")
        self.assertNotIn("POST", self.calls)
        po.command("submit")
        po.command("pause")
        self.assertIn("new", po.command("status"))
        self.assertEqual(self.calls.count("POST"), 1)

    def test_pause_at_transport(self):
        with po.SupervisedSession() as session:
            session.armed = True
            po.command("pause")
            with self.assertRaises(po.PaperError):
                session.request("POST", po.PAPER + "orders", json=po.ORDER)
        self.http.assert_not_called()

    def test_wrong_host_and_payload_rejected(self):
        with po.SupervisedSession() as session:
            for host, body in [("https://api.alpaca.markets/v2/", po.ORDER),
                               (po.PAPER, dict(po.ORDER, qty=2)), (po.PAPER, dict(po.ORDER, symbol="QQQ"))]:
                session.armed = True
                with self.assertRaises(po.PaperError):
                    session.request("POST", host + "orders", json=body)
        self.http.assert_not_called()

    def test_timeout_after_acceptance_and_restart(self):
        def lose_reply(request, **kwargs):
            response = self.route(request, **kwargs)
            if request.method == "POST":
                raise Timeout()
            return response
        self.http.side_effect = lose_reply
        self.assertIn("new", po.command("submit"))
        self.remote = dict(self.order, status="filled", filled_qty="1")
        self.assertIn("filled 1/1", po.command("submit"))
        self.assertEqual(self.calls.count("POST"), 1)

    def test_unresolved_timeout_never_retries(self):
        def timeout(request, **kwargs):
            if request.method == "POST":
                self.calls.append("POST")
                raise Timeout()
            return self.route(request, **kwargs)
        self.http.side_effect = timeout
        for _ in range(2):
            with self.assertRaises(po.PaperError):
                po.command("submit")
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT state FROM intent").fetchone(), ("UNKNOWN",))
        self.assertEqual(self.calls.count("POST"), 1)

    def test_existing_remote_order_without_local_history(self):
        self.remote = self.order
        self.assertIn("new", po.command("submit"))
        self.assertNotIn("POST", self.calls)

    def test_failed_lookup_never_submits(self):
        self.http.side_effect = Timeout()
        with self.assertRaises(po.PaperError):
            po.command("submit")
        self.assertEqual(self.http.call_count, 1)

    def test_crash_after_acceptance(self):
        def crash(request, **kwargs):
            result = self.route(request, **kwargs)
            if request.method == "POST":
                raise SystemExit()
            return result
        self.http.side_effect = crash
        with self.assertRaises(SystemExit):
            po.command("submit")
        self.assertIn("new", po.command("submit"))
        self.assertEqual(self.calls.count("POST"), 1)

    def test_changed_broker_id_blocks_recovery(self):
        po.command("submit")
        self.remote = dict(self.order, id="different")
        with self.assertRaises(po.PaperError):
            po.command("submit")
        self.assertEqual(self.calls.count("POST"), 1)

    def test_status_includes_partial_fill_and_no_retry_after_cancellation(self):
        po.command("submit")
        self.remote = dict(self.order, status="partially_filled", filled_qty="0.3")
        self.assertIn("filled 0.3/1", po.command("status"))
        self.remote = dict(self.remote, status="canceled")
        self.assertIn("canceled", po.command("submit"))
        self.assertEqual(self.calls.count("POST"), 1)

    def test_second_process_only_looks_up_saved_order(self):
        import subprocess
        import sys
        po.command("submit")
        script = """
import json, sys
from pathlib import Path
from unittest.mock import patch
from tests.test_alpaca_paper import reply
from src import paper_order as po
po.RUNS = Path(sys.argv[1])
with patch('requests.Session.send', return_value=reply(json.loads(sys.argv[2]))) as send:
    print(po.command('submit'))
    send.assert_called_once()
    request = send.call_args.args[0]
    assert request.method == 'GET' and 'orders:by_client_order_id' in request.url
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.folder), json.dumps(self.order)],
                                capture_output=True, text=True, timeout=20, check=True)
        self.assertIn("Alpaca status new", result.stdout)

    def test_cli_requires_exact_confirmation_before_broker_access(self):
        with patch.object(po, "command") as command, patch("sys.stderr"):
            for args in ([], ["submit"], ["submit", "--confirm", "BUY-2-SPY"],
                         ["submit", "--conf", "BUY-1-SPY"]):
                with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                    po.main(args)
                self.assertEqual(error.exception.code, 2)
            command.assert_not_called()
        self.http.assert_not_called()
        self.assertFalse(self.db.exists())
