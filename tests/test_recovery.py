import multiprocessing
import os
import sqlite3
import subprocess
import sys

from src import recovery
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from src.recovery import broker_path, connect_bot, snapshot_path, FakeBroker, ORDER_ID, run_bot, start_bot


def crash_after_acceptance(path):
    # Only the child process exits. Stop before run_bot can handle the timeout.
    original_submit = FakeBroker.submit

    def submit_and_stop(*args):
        try:
            original_submit(*args)
        except TimeoutError:
            os._exit(73)

    FakeBroker.submit = submit_and_stop
    with closing(connect_bot(path, initialize=True)) as db:
        run_bot(db, initialize=True)


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "working" / "orders.sqlite"
        self.path.parent.mkdir()
        env = patch.dict(os.environ, {
            f"TRADINGLAB_{name}_DIR": str(Path(folder.name) / name)
            for name in ("RECOVERY", "SECONDARY", "BROKER")
        })
        env.start()
        self.addCleanup(env.stop)

    def guard_restart(self):
        # Fail even if a duplicate insert would be ignored by a unique key.
        with closing(connect_bot(self.path)) as db:
            db.execute("""CREATE TRIGGER broker.forbid_resubmission BEFORE INSERT ON accepted
                BEGIN SELECT RAISE(ABORT, 'unexpected resubmission'); END""")

    def check_records(self, state, orders):
        with closing(connect_bot(self.path)) as db:
            self.assertEqual(db.execute("SELECT * FROM intent").fetchall(),
                             [(ORDER_ID, "BUY", 1, state)])
            self.assertEqual(db.execute("SELECT * FROM accepted").fetchall(), orders)

    def test_timeout_and_restart(self):
        start_bot(self.path, initialize=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_repeated_restarts_after_acceptance(self):
        orders = [(ORDER_ID, "BUY", 1)]
        start_bot(self.path, initialize=True)
        self.check_records("UNKNOWN", orders)
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", orders)

        for restart in range(1, 4):
            with self.subTest(restart=restart):
                start_bot(self.path)
                self.check_records("ACCEPTED", orders)

    def test_crash_after_acceptance(self):
        child = multiprocessing.get_context("spawn").Process(
            target=crash_after_acceptance, args=(self.path,)
        )
        child.start()
        child.join(10)
        if child.is_alive():
            child.kill()
            child.join()
            self.fail("Bot did not exit at the simulated crash")
        self.assertEqual(child.exitcode, 73)
        self.check_records("PENDING", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_quantity_mismatch_blocks_resubmission(self):
        start_bot(self.path, initialize=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("UPDATE accepted SET quantity = 2 WHERE order_id = ?", (ORDER_ID,))
        start_bot(self.path)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 2)])

    def test_side_mismatch_then_correction_without_resubmission(self):
        start_bot(self.path, initialize=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("UPDATE accepted SET side = 'SELL' WHERE order_id = ?", (ORDER_ID,))
        start_bot(self.path)
        self.check_records("UNKNOWN", [(ORDER_ID, "SELL", 1)])

        # Correct the existing broker record while the bot is stopped.
        with closing(connect_bot(self.path)) as db, db:
            db.execute("UPDATE accepted SET side = 'BUY' WHERE order_id = ?", (ORDER_ID,))
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_record_disappears_after_acceptance(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

        with closing(connect_bot(self.path)) as db, db:
            db.execute("DELETE FROM accepted WHERE order_id = ?", (ORDER_ID,))
        self.check_records("ACCEPTED", [])
        start_bot(self.path)
        self.check_records("UNKNOWN", [])

    def test_missing_broker_record_blocks_resubmission(self):
        start_bot(self.path, initialize=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("DELETE FROM accepted")
        start_bot(self.path)
        self.check_records("UNKNOWN", [])

    def test_missing_record_returns(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        # Hide the record under another ID, then restore it without inserting.
        for key, state in [("other", "UNKNOWN"), (ORDER_ID, "ACCEPTED")]:
            with closing(connect_bot(self.path)) as db, db:
                db.execute("UPDATE accepted SET order_id = ?", (key,))
            start_bot(self.path)
            self.check_records(state, [(key, "BUY", 1)])

    def test_lookup_timeout_then_recovery(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        with closing(connect_bot(self.path)) as db, patch.object(
            FakeBroker, "lookup", side_effect=TimeoutError
        ):
            run_bot(db)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_interruption_before_broker_write(self):
        with closing(connect_bot(self.path, initialize=True)) as db, patch.object(
            FakeBroker, "submit", side_effect=SystemExit
        ), self.assertRaises(SystemExit):
            run_bot(db, initialize=True)
        self.check_records("PENDING", [])
        self.guard_restart()
        start_bot(self.path)
        self.check_records("UNKNOWN", [])

    def test_missing_local_intent(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("DELETE FROM intent")
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_both_records_missing(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("DELETE FROM intent")
            db.execute("DELETE FROM accepted")
        start_bot(self.path)
        self.check_records("UNKNOWN", [])

    def test_matching_but_corrupted_records(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        with closing(connect_bot(self.path)) as db, db:
            db.execute("UPDATE intent SET quantity = 9")
            db.execute("UPDATE accepted SET quantity = 9")
        start_bot(self.path)
        with closing(connect_bot(self.path)) as db:
            self.assertEqual(db.execute("SELECT quantity, state FROM intent").fetchall(),
                             [(9, "UNKNOWN")])

    def test_concurrent_launches(self):
        def launch(path):
            try:
                return start_bot(path, initialize=True)
            except subprocess.CalledProcessError as exc:
                self.assertIn("Refusing to initialize", exc.stderr)
                return ""

        with ThreadPoolExecutor(max_workers=6) as pool:
            logs = list(pool.map(launch, [self.path] * 6))
            self.assertEqual(sum("Bot submitting" in log for log in logs), 1)
            self.guard_restart()
            list(pool.map(start_bot, [self.path] * 6))
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_locked_database_stops_before_submission(self):
        with closing(sqlite3.connect(self.path)) as holder, closing(
            sqlite3.connect(self.path, timeout=0)
        ) as db, patch.object(FakeBroker, "submit") as submit:
            holder.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                run_bot(db)
            submit.assert_not_called()

    def test_unreadable_database_preserved(self):
        self.path.write_bytes(b"invalid SQLite file")
        with closing(sqlite3.connect(self.path)) as db, patch.object(
            FakeBroker, "submit"
        ) as submit:
            with self.assertRaises(sqlite3.DatabaseError):
                run_bot(db)
            submit.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"invalid SQLite file")

    def assert_stopped(self, *, initialize=False):
        with self.assertRaises(subprocess.CalledProcessError) as error:
            start_bot(self.path, initialize=initialize)
        self.assertEqual(error.exception.returncode, 2)
        self.assertNotIn("Bot submitting", error.exception.stdout)

    def test_database_lost_after_acceptance(self):
        start_bot(self.path, initialize=True)
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.path.unlink()
        self.assert_stopped()
        self.assertFalse(self.path.exists())

    def test_empty_file(self):
        self.path.touch()
        self.assert_stopped()
        self.assertEqual(self.path.read_bytes(), b"")

    def test_incomplete_schema(self):
        start_bot(self.path, initialize=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TABLE intent")
        before = self.path.read_bytes()
        self.assert_stopped()
        self.assertEqual(self.path.read_bytes(), before)

    def test_reinitialization_refused(self):
        start_bot(self.path, initialize=True)
        self.assert_stopped(initialize=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])

    def test_restore_after_acceptance(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        self.path.unlink()
        self.assert_stopped(initialize=True)
        start_bot(self.path, restore=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_restore_after_lost_confirmation(self):
        start_bot(self.path, initialize=True)
        self.path.unlink()
        start_bot(self.path, restore=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_restore_refuses_existing_database(self):
        start_bot(self.path, initialize=True)
        before = self.path.read_bytes()
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertEqual(self.path.read_bytes(), before)

    def test_restore_refuses_missing_backup(self):
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertFalse(self.path.exists())

    def test_damaged_backup_preserved(self):
        start_bot(self.path, initialize=True)
        backup = snapshot_path(self.path, "UNKNOWN")
        backup.write_bytes(b"damaged")
        snapshot_path(self.path, "UNKNOWN", secondary=True).unlink()
        self.path.unlink()
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertFalse(self.path.exists())
        self.assertEqual(backup.read_bytes(), b"damaged")

    def test_restore_refuses_wrong_order(self):
        start_bot(self.path, initialize=True)
        backup = snapshot_path(self.path, "UNKNOWN")
        with closing(sqlite3.connect(backup)) as db, db:
            db.execute("UPDATE intent SET quantity=2")
        snapshot_path(self.path, "UNKNOWN", secondary=True).unlink()
        self.path.unlink()
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertFalse(self.path.exists())

    def test_restore_refuses_leftover_journal(self):
        start_bot(self.path, initialize=True)
        self.path.unlink()
        journal = Path(str(self.path) + "-journal")
        journal.write_bytes(b"unresolved")
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertFalse(self.path.exists())
        self.assertEqual(journal.read_bytes(), b"unresolved")

    def test_restart_does_not_overwrite_damaged_backup(self):
        start_bot(self.path, initialize=True)
        start_bot(self.path)
        backup = snapshot_path(self.path, "ACCEPTED")
        backup.write_bytes(b"damaged")
        self.guard_restart()
        self.assert_stopped()
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.assertEqual(backup.read_bytes(), b"damaged")

    def test_crash_then_loss_of_working_folder(self):
        child = multiprocessing.get_context("spawn").Process(
            target=crash_after_acceptance, args=(self.path,)
        )
        child.start()
        child.join(10)
        if child.is_alive():
            child.kill()
            child.join()
            self.fail("Crash simulation timed out")
        self.assertEqual(child.exitcode, 73)
        self.assertTrue(snapshot_path(self.path, "PENDING").is_file())
        self.assertFalse(snapshot_path(self.path, "UNKNOWN").exists())
        snapshot_path(self.path, "PENDING").unlink()
        self.assertTrue(snapshot_path(self.path, "PENDING", secondary=True).is_file())
        self.guard_restart()
        self.path.unlink()
        self.path.parent.rmdir()
        start_bot(self.path, restore=True)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_stale_confirmation_cannot_override_broker(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.path.unlink()
        with closing(sqlite3.connect(broker_path(self.path))) as db, db:
            db.execute("UPDATE accepted SET side='SELL'")
        start_bot(self.path, restore=True)
        start_bot(self.path)
        self.check_records("UNKNOWN", [(ORDER_ID, "SELL", 1)])
        with closing(sqlite3.connect(broker_path(self.path))) as db, db:
            db.execute("UPDATE accepted SET side='BUY'")
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_backup_write_failure_prevents_submission(self):
        with closing(connect_bot(self.path, initialize=True)) as db, patch(
            "src.recovery.os.link", side_effect=OSError("storage unavailable")
        ), patch.object(FakeBroker, "submit") as submit:
            with self.assertRaisesRegex(OSError, "storage unavailable"):
                run_bot(db, initialize=True)
            submit.assert_not_called()
        self.check_records("PENDING", [])

    def test_missing_broker_is_not_recreated(self):
        start_bot(self.path, initialize=True)
        broker_path(self.path).unlink()
        self.assert_stopped()
        self.assertFalse(broker_path(self.path).exists())

    def test_reject_backup_inside_working_folder(self):
        with patch.dict(os.environ, TRADINGLAB_RECOVERY_DIR=str(self.path.parent / "copies")):
            self.assert_stopped(initialize=True)
        self.assertFalse(self.path.exists())

    def test_primary_and_working_folder_loss(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        start_bot(self.path)
        primary = snapshot_path(self.path, "ACCEPTED")
        secondary = snapshot_path(self.path, "ACCEPTED", secondary=True)
        self.assertFalse(primary.samefile(secondary))
        primary.parent.parent.rename(primary.parent.parent.with_name("offline"))
        self.path.unlink()
        self.path.parent.rmdir()
        self.assert_stopped(initialize=True)
        log = start_bot(self.path, restore=True)
        self.assertIn("Using secondary backup", log)
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.assertTrue(primary.is_file())
        self.assertFalse(primary.samefile(secondary))

    def test_damaged_primary_uses_verified_secondary(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        primary = snapshot_path(self.path, "UNKNOWN")
        primary.write_bytes(b"damaged")
        self.path.unlink()
        self.assertIn("Using secondary backup", start_bot(self.path, restore=True))
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.assertEqual(primary.read_bytes(), b"damaged")

    def test_both_copies_invalid(self):
        start_bot(self.path, initialize=True)
        self.path.unlink()
        for secondary in (False, True):
            snapshot_path(self.path, "UNKNOWN", secondary=secondary).write_bytes(b"damaged")
        with self.assertRaises(subprocess.CalledProcessError):
            start_bot(self.path, restore=True)
        self.assertFalse(self.path.exists())

    def test_secondary_write_failure_blocks_submission(self):
        with closing(connect_bot(self.path, initialize=True)) as db, patch.object(
            FakeBroker, "submit"
        ) as submit:
            secondary = snapshot_path(self.path, "PENDING", secondary=True)
            secondary.write_bytes(b"damaged")
            with self.assertRaises(sqlite3.DatabaseError):
                run_bot(db, initialize=True)
            submit.assert_not_called()
        self.check_records("PENDING", [])

    def test_nested_storage_refused(self):
        nested = Path(os.environ["TRADINGLAB_RECOVERY_DIR"]) / "nested"
        with patch.dict(os.environ, TRADINGLAB_SECONDARY_DIR=str(nested)):
            self.assert_stopped(initialize=True)
        self.assertFalse(self.path.exists())

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, recovery.__file__, "--database", str(self.path), *args],
            capture_output=True, text=True, timeout=15
        )

    def test_unavailable_primary_restart_and_repair(self):
        start_bot(self.path, initialize=True)
        self.guard_restart()
        self.path.unlink()
        root = Path(os.environ["TRADINGLAB_RECOVERY_DIR"])
        offline = root.with_name("unavailable")
        root.rename(offline)
        root.write_bytes(b"blocked")
        restored = self.cli("--restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertIn("Using secondary", restored.stdout)
        result = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DEGRADED: primary", result.stderr)
        self.assertTrue(snapshot_path(self.path, "ACCEPTED", secondary=True).exists())
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        root.unlink()
        offline.rename(root)
        start_bot(self.path)
        self.assertTrue(snapshot_path(self.path, "ACCEPTED").exists())

    def test_absent_mount_never_created(self):
        with patch.object(Path, "is_mount", return_value=False):
            with self.assertRaisesRegex(OSError, "volume unavailable"):
                recovery.check_volume(Path("/Volumes/Offline/backup"))

    def test_same_filesystem_warning(self):
        result = self.cli("--initialize")
        self.assertEqual(result.returncode, 0)
        self.assertIn("share one filesystem", result.stderr)

    def make_legacy(self, combined, quantity=1):
        source = self.path.with_name("old.sqlite")
        with closing(sqlite3.connect(source)) as db, db:
            db.execute("CREATE TABLE intent(order_id, side, quantity, state)")
            db.execute("INSERT INTO intent VALUES (?, 'BUY', 1, 'ACCEPTED')", (ORDER_ID,))
        ledger = source if combined else recovery.storage_dirs(source)[0] / "broker.sqlite"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(ledger)) as db, db:
            db.execute("CREATE TABLE accepted(order_id, side, quantity)")
            db.execute("INSERT INTO accepted VALUES (?, 'BUY', ?)", (ORDER_ID, quantity))
        return source, ledger

    def verify_migration(self, combined):
        source, ledger = self.make_legacy(combined)
        originals = [source.read_bytes(), ledger.read_bytes()]
        result = self.cli("--migrate-from", str(source))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Bot submitting", result.stdout)
        self.assertEqual(originals, [source.read_bytes(), ledger.read_bytes()])
        self.check_records("UNKNOWN", [(ORDER_ID, "BUY", 1)])
        self.guard_restart()
        start_bot(self.path)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])
        self.assertNotEqual(self.cli("--migrate-from", str(source)).returncode, 0)
        self.check_records("ACCEPTED", [(ORDER_ID, "BUY", 1)])

    def test_combined_legacy_database(self):
        self.verify_migration(True)

    def test_separate_legacy_broker(self):
        self.verify_migration(False)

    def test_conflicting_legacy_order_refused(self):
        source, _ = self.make_legacy(False, quantity=2)
        self.assertNotEqual(self.cli("--migrate-from", str(source)).returncode, 0)
        self.assertFalse(self.path.exists())
