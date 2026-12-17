import sqlite3
import subprocess
import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path

from src.paper import review
from src.recovery import ORDER_ID, PROJECT, local_process


class LocalRecoveryTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=PROJECT)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "orders.sqlite"

    def records(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            return (db.execute("SELECT * FROM intent").fetchall(),
                    db.execute("SELECT * FROM accepted").fetchall())

    def test_lost_reply_then_new_process(self):
        first = local_process(self.path, initialize=True)
        self.assertIn("Confirmation lost", first)
        order = (ORDER_ID, "BUY", 1)
        self.assertEqual(self.records(), ([(*order, "UNKNOWN")], [order]))
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TRIGGER reject_duplicate BEFORE INSERT ON accepted
                          BEGIN SELECT RAISE(ABORT, 'second submission'); END""")
        second = local_process(self.path)
        self.assertNotEqual(first.split()[1], second.split()[1])
        self.assertIn(f"Checking {ORDER_ID} from UNKNOWN", second)
        self.assertIn("Found original BUY 1", second)
        self.assertEqual(self.records(), ([(*order, "ACCEPTED")], [order]))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_paper_review_waits_for_fill_without_writing(self):
        local_process(self.path, initialize=True)
        self.assertEqual(review(self.path), "PAUSE: unresolved order")
        local_process(self.path)
        before = self.path.read_bytes()
        self.assertEqual(review(self.path), "WAIT: reconcile pending order")
        self.assertEqual(self.path.read_bytes(), before)

    def test_conflicting_broker_record_blocks_paper_action(self):
        local_process(self.path, initialize=True)
        local_process(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE accepted SET side='SELL'")
        self.assertEqual(review(self.path), "PAUSE: unresolved order")
        local_process(self.path)
        self.assertEqual(self.records(), ([(ORDER_ID, "BUY", 1, "UNKNOWN")],
                                         [(ORDER_ID, "SELL", 1)]))

    def test_restart_never_creates_missing_database(self):
        with self.assertRaises(subprocess.CalledProcessError):
            local_process(self.path)
        self.assertFalse(self.path.exists())
