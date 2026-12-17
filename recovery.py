"""Offline recovery demo for one fixed synthetic BUY decision."""
import argparse
import hashlib
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parent
ORDER_ID = "synthetic-close-001-buy"


def storage_dirs(path):
    roots = []
    for name in ("RECOVERY", "SECONDARY", "BROKER"):
        default = Path.home() / f".tradinglab-{name.lower()}"
        root = Path(os.environ.get(f"TRADINGLAB_{name}_DIR", default)).expanduser().resolve()
        if root.is_relative_to(path.resolve().parent) or root.is_relative_to(Path(__file__).resolve().parent):
            raise ValueError("Keep recovery storage outside the project and working folder")
        if any(root.is_relative_to(other) or other.is_relative_to(root) for other in roots):
            raise ValueError("Backup and broker directories must be separate")
        roots.append(root)
    key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()
    return tuple(root / key for root in roots)


def broker_path(path):
    return storage_dirs(path)[2] / "broker.sqlite"


def check_volume(directory):
    # Never create a local substitute under a missing macOS mount point.
    if directory.parts[:2] == ("/", "Volumes"):
        mount = Path(*directory.parts[:3])
        if len(directory.parts) < 3 or not mount.is_mount():
            raise OSError(f"Storage volume unavailable: {mount}")


def check_filesystems(directories):
    if directories[0].stat().st_dev == directories[1].stat().st_dev:
        print("Storage warning: both backups share one filesystem.", file=sys.stderr)


def connect_bot(path, initialize=False):
    directories = storage_dirs(path)
    check_volume(path.resolve())
    check_volume(directories[2])
    if initialize:
        for directory in directories[:2]:
            check_volume(directory)
        if path.exists() or any(d.exists() for d in directories) or any(path.parent.glob(path.name + ".*.sqlite")):
            raise ValueError("Refusing to initialize over existing files")
        for directory in directories:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        path.touch(exist_ok=False)
        broker_path(path).touch(exist_ok=False)
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)
    try:
        db.execute("ATTACH DATABASE ? AS broker",
                   (broker_path(path).as_uri() + "?mode=rw",))
        return db
    except Exception:
        db.close()
        raise


class FakeBroker:
    def __init__(self, db, *, local=False):
        self.db = db
        self.table = "main.accepted" if local else "broker.accepted"
        db.execute(f"""CREATE TABLE IF NOT EXISTS {self.table} (
            order_id TEXT PRIMARY KEY, side TEXT, quantity INTEGER
        )""")

    def submit(self, order_id, side, quantity):
        with self.db:
            self.db.execute(f"INSERT INTO {self.table} VALUES (?, ?, ?)",
                            (order_id, side, quantity))
        # Lose the reply only after the acceptance is committed to disk.
        print("Broker saved and accepted", order_id)
        raise TimeoutError("Confirmation lost")

    def lookup(self, order_id):
        return self.db.execute(
            f"SELECT side, quantity FROM {self.table} WHERE order_id = ?", (order_id,)
        ).fetchone()


def record_intent(db, order_id, initial_state):
    """Claim the one-unit BUY once. Caller commits before broker submission."""
    db.execute("""CREATE TABLE IF NOT EXISTS intent (
        order_id TEXT PRIMARY KEY, side TEXT, quantity INTEGER,
        state TEXT NOT NULL CHECK(state IN ('PENDING', 'UNKNOWN', 'ACCEPTED'))
    )""")
    return db.execute("""INSERT OR IGNORE INTO intent
        VALUES (?, 'BUY', 1, ?)""", (order_id, initial_state)).rowcount == 1


def run_bot(db, *, initialize=False, local=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        if initialize and tables:
            raise ValueError("Database already initialized")
        if not initialize:
            if local:
                valid = {"intent", "accepted"} <= tables
            else:
                valid = "intent" in tables and "accepted" not in tables and db.execute(
                    "SELECT 1 FROM broker.sqlite_master WHERE type='table' AND name='accepted'"
                ).fetchone()
            if not valid:
                raise ValueError("Missing recovery tables. Restore the original database.")
        broker = FakeBroker(db, local=local)
        record_intent(db, ORDER_ID, "PENDING" if initialize else "UNKNOWN")

        if not initialize:
            side, quantity, previous = db.execute(
                "SELECT side, quantity, state FROM intent WHERE order_id = ?", (ORDER_ID,)
            ).fetchone()
            print("Bot restarted. Checking", ORDER_ID, "from", previous)
            try:
                record = broker.lookup(ORDER_ID)
            except TimeoutError:
                print("Broker lookup timed out.")
                record = None
            if record == (side, quantity) == ("BUY", 1):
                print("Found original BUY 1. No second submission.")
                state = "ACCEPTED"
            else:
                print("Order unverified. Pausing without submitting.")
                state = "UNKNOWN"
            db.execute("UPDATE intent SET state = ? WHERE order_id = ?", (state, ORDER_ID))
            return

    # The intent is committed before the broker can receive the order.
    if not local:
        path = Path(db.execute("PRAGMA database_list").fetchone()[2])
        save_snapshot(db, path, before_submit=True)
    print("Bot submitting BUY 1", ORDER_ID)
    try:
        broker.submit(ORDER_ID, "BUY", 1)
    except TimeoutError:
        print("Confirmation lost. Stopping for reconciliation.")
        state = "UNKNOWN"
    else:
        state = "ACCEPTED"
    with db:
        # A concurrent restart may already have reconciled this order.
        db.execute("""UPDATE intent SET state = ?
                      WHERE order_id = ? AND state = 'PENDING'""", (state, ORDER_ID))


def snapshot_path(path, state, *, secondary=False):
    return storage_dirs(path)[1 if secondary else 0] / f"{state.lower()}.sqlite"


def snapshot_state(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    expected = (ORDER_ID, "BUY", 1)
    intents = db.execute("SELECT order_id, side, quantity, state FROM intent").fetchall()
    if len(intents) != 1 or intents[0][:3] != expected:
        return None
    return intents[0][3]


def save_snapshot(db, path, *, before_submit=False):
    directories = storage_dirs(path)[:2]
    errors = []
    for label, directory in zip(("primary", "secondary"), directories):
        try:
            check_volume(directory)
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            save_copy(db, directory, before_submit)
        except (OSError, sqlite3.Error, ValueError) as exc:
            print(f"DEGRADED: {label} backup failed at {directory}: {exc}", file=sys.stderr)
            errors.append(exc)
    if errors:
        # Preserve the successful copy but return a failure to the caller.
        raise errors[0]
    check_filesystems(directories)


def save_copy(db, directory, before_submit):
    # Stage each independent SQLite copy on its own destination filesystem.
    with TemporaryDirectory(dir=directory) as folder:
        temp = Path(folder) / "copy.sqlite"
        with closing(sqlite3.connect(temp)) as copy:
            db.backup(copy)
            state = snapshot_state(copy)
        if before_submit and state != "PENDING":
            raise ValueError("No verified pending intent. Submission blocked.")
        if state not in ("PENDING", "UNKNOWN", "ACCEPTED"):
            print("Backup skipped. Order records do not match the demo.")
            return
        target = directory / f"{state.lower()}.sqlite"
        try:
            os.link(temp, target)
        except FileExistsError:
            with closing(sqlite3.connect(target.absolute().as_uri() + "?mode=ro", uri=True)) as old:
                if snapshot_state(old) != state:
                    raise ValueError(f"Existing backup failed verification: {target}")


def restore_snapshot(path):
    # Publish only a complete, checked copy. Never replace an existing file.
    if path.exists() or any(Path(str(path) + suffix).exists()
                            for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("Restore requires an absent database and no SQLite sidecars")
    check_volume(path.resolve())
    check_volume(broker_path(path))
    if not broker_path(path).is_file():
        raise ValueError("Missing independent broker database")
    path.parent.mkdir(parents=True, exist_ok=True)
    for state in ("ACCEPTED", "UNKNOWN", "PENDING"):
        errors = []
        for secondary in (False, True):
            source = snapshot_path(path, state, secondary=secondary)
            try:
                check_volume(source)
                source.stat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                print(f"DEGRADED: backup storage unavailable: {exc}", file=sys.stderr)
                continue
            try:
                restore_copy(path, source, state)
            except (sqlite3.Error, ValueError, OSError) as exc:
                errors.append(f"{source}: {exc}")
                continue
            if secondary:
                print("Using secondary backup. Check primary storage.")
            print("Restored", source, "without submitting. Restart to reconcile.")
            return
        if errors:
            raise ValueError("No valid copy for this state. " + " | ".join(errors))
    raise ValueError("Missing backups")


def restore_copy(path, source, state):
    with TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / "restore.sqlite"
        uri = source.absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as backup, closing(sqlite3.connect(temp)) as copy:
            backup.backup(copy)
            if snapshot_state(copy) != state:
                raise ValueError("Backup does not match the expected demo order and state")
            # A historical confirmation cannot establish the current order state.
            with copy:
                copy.execute("UPDATE intent SET state='UNKNOWN'")
        os.link(temp, path)


def migrate_legacy(source, destination):
    """Copy one stopped demo into a new location without running submission."""
    if source.resolve() == destination.resolve():
        raise ValueError("Choose a new database path for migration")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as old:
        if snapshot_state(old) not in ("PENDING", "UNKNOWN", "ACCEPTED"):
            raise ValueError("Unexpected legacy intent")
        combined = old.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='accepted'"
        ).fetchone()
        if combined:
            orders = old.execute("SELECT order_id, side, quantity FROM accepted").fetchall()
        else:
            legacy = storage_dirs(source)[0] / "broker.sqlite"
            with closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as ledger:
                if ledger.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Invalid legacy broker")
                orders = ledger.execute("SELECT order_id, side, quantity FROM accepted").fetchall()
    if orders not in ([], [(ORDER_ID, "BUY", 1)]):
        raise ValueError("Unexpected legacy broker records. Review before migration.")
    with closing(connect_bot(destination, initialize=True)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            FakeBroker(db)
            db.executemany("INSERT INTO broker.accepted VALUES (?, ?, ?)", orders)
            db.execute("""CREATE TABLE intent (
                order_id TEXT PRIMARY KEY, side TEXT, quantity INTEGER,
                state TEXT NOT NULL CHECK(state IN ('PENDING', 'UNKNOWN', 'ACCEPTED'))
            )""")
            db.execute("INSERT INTO intent VALUES (?, 'BUY', 1, 'UNKNOWN')", (ORDER_ID,))
        save_snapshot(db, destination)
    print("Copied legacy demo without submitting. Restart the new database to reconcile.")


def start_bot(path, *, initialize=False, restore=False):
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--database", str(path)]
        + (["--initialize"] if initialize else []) + (["--restore"] if restore else []),
        check=True, capture_output=True, text=True
    ).stdout


def local_process(path, *, initialize=False):
    command = [sys.executable, str(PROJECT / "recovery.py"), "--local", str(path)]
    if initialize:
        command.append("--initialize")
    return subprocess.run(command, check=True, capture_output=True, text=True, timeout=15).stdout


def local_session(path, initialize):
    path = path.resolve()
    if not path.is_relative_to(PROJECT):
        raise ValueError("Local demo requires a database inside TradingLab")
    if initialize:
        path.touch(exist_ok=False)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
        print("Process", os.getpid(), "| Database", path.relative_to(PROJECT))
        run_bot(db, initialize=initialize, local=True)
        count = db.execute("SELECT COUNT(*) FROM accepted").fetchone()[0]
        state = db.execute("SELECT state FROM intent WHERE order_id=?", (ORDER_ID,)).fetchone()[0]
        print("Accepted orders:", count, "| Bot state:", state)


def demonstrate():
    runs = PROJECT / "runs"
    runs.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=runs) as folder:
        path = Path(folder) / "orders.sqlite"
        for first in (True, False):
            print(local_process(path, initialize=first), end="")
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                orders = db.execute("SELECT * FROM accepted").fetchall()
                expected = "UNKNOWN" if first else "ACCEPTED"
                if orders != [(ORDER_ID, "BUY", 1)] or snapshot_state(db) != expected:
                    raise RuntimeError("Recovery failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    files = parser.add_mutually_exclusive_group()
    files.add_argument("--local", type=Path, help="One process using a single project SQLite file")
    files.add_argument("--database", type=Path, help="Run one bot process against this file")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--restore", action="store_true", help="Restore a missing demo database only")
    action.add_argument("--initialize", action="store_true",
                        help="Create a new simulation at an unused --database path")
    action.add_argument("--migrate-from", type=Path, help="Copy a stopped legacy demo into a new database")
    args = parser.parse_args()
    if args.local:
        if args.restore or args.migrate_from:
            parser.error("Local process recovery only supports --initialize or restart")
        try:
            local_session(args.local, args.initialize)
        except (OSError, sqlite3.Error, ValueError) as exc:
            parser.error(str(exc))
    elif args.database:
        try:
            if args.migrate_from:
                migrate_legacy(args.migrate_from, args.database)
                sys.exit(0)
            if args.restore:
                restore_snapshot(args.database)
                sys.exit(0)
            with closing(connect_bot(args.database, args.initialize)) as connection:
                run_bot(connection, initialize=args.initialize)
                save_snapshot(connection, args.database)
        except FileExistsError:
            parser.error("Refusing to initialize an existing file.")
        except (OSError, sqlite3.Error, ValueError) as exc:
            parser.error(f"Stopped at {args.database}: {exc}")
    elif args.initialize or args.restore or args.migrate_from:
        parser.error("This action requires --database")
    else:
        demonstrate()
