# TradingLab

TradingLab is a Python learning project for offline experiments and supervised Alpaca paper trading. Real-money trading is outside the project’s authorization.

## First paper order

On December 16, 2026, Alpaca accepted a simulated purchase of one SPY share. A fresh Python process matched the saved broker ID. The latest [session record](Current%20State.md) tracks fill verification. This is a test of order handling. No strategy performance has been measured.

## Run offline

Tested on macOS with Python 3.14. Run from the project directory. Tests use synthetic records or mocked broker requests and require no API credentials.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover
.venv/bin/python demo.py
```

All test modules live in [tests/](tests/). To run just the supervised order checks from the project root, use `.venv/bin/python -m unittest tests.test_paper_order`. The recovery tests also cover older SQLite storage and migration commands.

## Check an existing paper order

Use the original working folder and paper account. Read the [paper guide](Alpaca%20Paper%20Trading.md) for credential setup. Keep secrets in macOS Keychain or environment variables.

```sh
.venv/bin/python paper_monitor.py --once
.venv/bin/python paper_order.py status
```

The monitor reads the saved IDs and reports broker status. Omit `--once` for foreground polling every 30 seconds while the computer is awake. Closing the laptop stops local observation during sleep. Alpaca can still process the accepted order. The status command reconciles the broker record with local SQLite state.

**GitHub does not back up the trading state.** A clone lacks the database, pause flag, credentials and virtual environment. Preserve the original `runs/` directory. Never submit again to reconstruct a missing record.

## Project notes

- [Milestones](00%20Start%20Here.md) and [decisions](Decisions.md)
- [System diagram](System%20Map.md) and [current progress](Current%20State.md)
- [Proposed baseline](Experiments/001%20Baseline.md)

Open the folder as an Obsidian vault to follow internal wiki links.
