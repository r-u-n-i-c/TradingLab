import unittest
from unittest.mock import Mock, patch

from src import paper_monitor as monitor
from src.paper_order import ORDER


class MonitorTests(unittest.TestCase):
    pending = dict(ORDER, id="mock", qty="1", status="accepted", filled_qty="0")
    full = dict(pending, status="filled", filled_qty="1", filled_avg_price="500.25",
                filled_at="2026-12-17T14:30:01Z")

    @patch("src.paper_monitor.time.sleep")
    @patch("builtins.print")
    def test_changes(self, output, sleep):
        broker = Mock()
        partial = dict(self.pending, status="partially_filled", filled_qty="0.5",
                       filled_avg_price="500")
        broker.order_by_id.side_effect = [self.pending, self.pending, partial, self.full]
        monitor.watch(broker, "mock")
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(output.call_count, 3)
        self.assertIn("0.5/1", output.call_args_list[1].args[1])
        self.assertIn("$500.25 | filled at 2026-12-17 06:30:01 PST", output.call_args.args[1])

    def test_conflicts(self):
        for changes in [dict(id="other"), dict(symbol="ABC"), dict(filled_qty="0"),
                        dict(filled_at=None), dict(filled_avg_price="-1")]:
            with self.assertRaises(monitor.PaperError):
                monitor.describe(dict(self.full, **changes), "mock")

    def test_terminal(self):
        for status in ("rejected", "expired", "canceled", "replaced"):
            self.assertTrue(monitor.describe(dict(self.pending, status=status), "mock")[1])
