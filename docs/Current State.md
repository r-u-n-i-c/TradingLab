# Current State
**Milestone 1 of 5** • Supervised Alpaca paper order • **In progress** • Owner Erik

## Next task
After the December 17 regular open (06:30 PST), compare `.venv/bin/python -m src.paper_order status` with Alpaca paper Orders for a single matching order and its filled quantity. Do not resubmit.

## Test folder cleanup · 2026-12-16
Codex moved all six test modules into `tests/` and updated both imports used by the supervised restart test. From the project root, `.venv/bin/python -m unittest discover` passed all 84 offline tests and `.venv/bin/python -m unittest tests.test_paper_order` passed all 16 supervised tests with mocked HTTP. The risk and recovery paths in [[System Map]] are unchanged. No broker calls were made. The pending fill and dashboard check remain unresolved.

## Source and notes move · 2026-12-16
Codex ran `.venv/bin/python -m unittest discover` and all 85 offline tests passed, including the existing pause filename check. `.venv/bin/python -m src.demo` proposed BUY 1 and `.venv/bin/python -m src.recovery` recovered one synthetic order without duplication. Codex checked README links, Obsidian note targets and read the existing broker ID from root `runs/spy-paper.sqlite` with the monitor helper. The risk and feedback steps in [[System Map]] retain their original storage. No authenticated checks ran during this move. The fill and dashboard comparison remain open. Earlier command records retain historical paths.

## Session update · 2026-12-16
Codex ran `.venv/bin/python -m unittest discover` with 84 offline tests passing. `.venv/bin/python -m pip check --no-cache-dir` reported no broken requirements. At 22:45:28 PST an authenticated `.venv/bin/python paper_monitor.py --once` matched the saved SPY order and returned accepted, 0/1. No new order was sent. The monitor reads the broker feedback shown in [[System Map]]. A fill and dashboard comparison are still outstanding.

Codex verified private visibility for [TradingLab](https://github.com/r-u-n-i-c/TradingLab). Git excludes local order state, credentials, virtual environment and Obsidian settings. Keep the original working folder for recovery.

## GitHub visibility check · 2026-12-16
Codex queried the authenticated GitHub user, repository metadata, main commit and root contents. Git account r-u-n-i-c could read private TradingLab, including README.md and System Map.md. Remote main matched local commit cfd088b at the time of the check. Browser access remains unconfirmed. This check did not touch the trading loop.

## What works
- **Authenticated read-only account check.** Erik confirmed that account status, balances, positions and open orders matched the Alpaca paper dashboard.
- **Local restart recovery.** Two Python processes used the same SQLite file and stable ID. The second found the one accepted synthetic BUY after a lost confirmation.
- **Supervised workflow tested with mocked HTTP.** The Python bot checks paper mode, pause, the SPY-only restriction and the one-share cap including open buys. It commits intent and a stable ID before submission and looks up an existing order after a timeout or restart.

## What remains unverified
The fill and independent dashboard comparison remain unverified. The bot completed submission and restart reconciliation.

Alpaca MCP is planned for milestone 2. Installation and the enabled tool set are unverified. Trading actions must be disabled. Completed-price baseline decisions, scheduled paper execution, comparison with buy-and-hold and separate AI-assisted experiments follow in [[00 Start Here#Milestones in order]].

## Recorded evidence
Codex previously ran `.venv/bin/python -m unittest test_paper_order test_alpaca_paper test_local_recovery`. All 30 passed (16 supervised, 10 read-only, 4 local recovery). The first two suites intercepted HTTP. The confirmation check rejected missing, abbreviated and incorrect flags before broker access. `.venv/bin/python -m pip check --no-cache-dir` reported no broken requirements. The separate 44-test storage and recovery suite concerns offline behavior.

## Learning progress
- Erik completed the conceptual buy, hold and sell exercises.
- Erik confirmed that the initial terminal run of `python3 demo.py` proposed `BUY 1`.
- Other terminal checks remain unverified, including holding one unit, selling, waiting on a pending order and pausing for missing data.

## Earlier credential check · 2026-12-16
Codex ran `.venv/bin/python -m unittest test_paper_keys test_paper_order test_alpaca_paper test_local_recovery`. All 37 passed. Dependency checks passed. After a sandbox restriction, an approved macOS Keychain check saved a uniquely named dummy item, read it in a second Python process and verified removal. Both broker commands in [[System Map]] use the same credential loader. Erik’s actual paper keys were neither read nor stored during this change. Authentication using his saved pair and the supervised preview remain unverified. No order was sent.

## First supervised buy · 2026-12-16
Codex ran `.venv/bin/python -m unittest test_paper_order` (16 mocked tests passed). Sandbox Keychain access failed initially. With approved access, `.venv/bin/python paper_order.py preview` passed authenticated checks and reported a closed market. Codex ran `.venv/bin/python paper_order.py submit --confirm BUY-1-SPY` once. Alpaca paper accepted the regular-hours market DAY order `tradinglab-spy-buy-001`, filled 0/1. A fresh `.venv/bin/python paper_order.py status` matched the same broker ID and returned accepted, 0/1. SQLite tracking had one row before and after restart. The restart used lookup only. No fill or independent dashboard count verified.

## Open choices
The research priority remains open. SQLite is confirmed for this demo. [[001 Baseline]] remains proposed and unrun.

[[00 Start Here]] · [[System Map]]

## Pending order check · 2026-12-16
Codex used the authenticated read-only Python adapter to look up the client ID, list open orders (limit 500) and read positions. Exactly one open SPY order matched the SQLite broker ID, accepted with 0/1 filled. No SPY position appeared. Running `check_limits("SPY", 1, positions, orders)` locally on those responses blocked another share because of the open order. No submission was attempted. This verifies the open-order input to the risk check in [[System Map]]. Fill and dashboard comparison remain pending.

## Monitor verification · 2026-12-16
Codex ran `.venv/bin/python -m unittest test_paper_monitor test_paper_keys test_paper_order test_alpaca_paper test_local_recovery`. All 40 passed offline, including mocked polling, duplicate suppression, fill reporting and conflicting data. Authenticated `.venv/bin/python paper_monitor.py --once` matched the saved order at 22:42:53 PST, accepted 0/1. No watcher remains running. Actual fill, continuous authenticated polling and dashboard comparison remain unverified. See [[Alpaca Paper Trading#Watch the first order]].
