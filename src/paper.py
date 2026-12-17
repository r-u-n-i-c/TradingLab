"""Read-only feedback for the offline one-order demo. No broker connection."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from src.demo import propose
from src.recovery import ORDER_ID, PROJECT


def review(path):
    path = path.resolve()
    if not path.is_relative_to(PROJECT):
        raise ValueError("Use a database inside TradingLab")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        intents = db.execute("SELECT order_id, side, quantity, state FROM intent").fetchall()
        orders = db.execute("SELECT order_id, side, quantity FROM accepted").fetchall()

    expected = (ORDER_ID, "BUY", 1)
    if intents != [(*expected, "ACCEPTED")] or orders != [expected]:
        return "PAUSE: unresolved order"
    # The demo starts flat and simulates no fills. The accepted BUY is open.
    return propose([98, 100, 102, 100, 105], held=0, pending=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    try:
        print(review(parser.parse_args().database))
    except (sqlite3.Error, OSError, ValueError) as exc:
        parser.error(f"PAUSE: {exc}")
