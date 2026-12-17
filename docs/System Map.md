# System Map
Python modules live in `src/`, offline checks in `tests/` and notes in `docs/`. The SQLite and pause paths still resolve from the repository root.

## Agreed architecture
The Python bot owns the trading loop. Alpaca simulates execution and reports what happened. The goal is to move from current holdings toward a strategy target while accounting for outstanding orders. The diagram includes planned components. See [[Current State]] for verified progress.

```mermaid
flowchart TD
    D["Completed market prices (planned)"] --> S
    subgraph Bot["Python bot"]
        T["Scheduler (planned)"] --> S["Run strategy (baseline planned)"]
        S --> P["Compare target with positions and open orders"]
        P -->|Gap| R{"Risk checks pass and pause is off?"}
        P -->|At target| N["Record no action"]
        M["Manual supervised request"] --> R
        R -->|No| H["Stop and report reason"]
        R -->|Yes| I["Save intent and stable client ID in SQLite"]
        I --> O["Submit through Python controls"]
        X["Timeout or restart"] --> F["Look up order and reconcile state"]
        F -->|Uncertain| H
        F -->|Confirmed| P
        F --> L["Record status and filled quantity"]
    end
    O --> B["Alpaca paper execution and account state"]
    B --> F
    B --> W["Python read-only order monitor"]
    I -->|Saved IDs| W
    B -.->|Read account, positions and order status| A["Alpaca MCP (planned, read-only)"]
    D -.-> A
    A -.-> AI["AI inspection"]
    C["Codex develops and verifies Python"] --> V["Obsidian goals, decisions, explanations, results and progress"]
```

Dashed arrows show planned AI inspection. MCP trading actions must be disabled. Only Python submits orders. Codex maintains the software and records evidence in Obsidian. Real funds require Erik’s separate explicit authorization.

## Trace one decision
The invented closing prices are 98, 100, 102, 100 and 105. The mean is 101. The latest close is higher, so the toy strategy requests one unit. Zero held means a gap of one. One held means a gap of zero. An outstanding buy requires waiting for confirmation. A missing price means pause. A valid cash target means sell an existing unit. Those are different actions.

## Alpaca paper connection
Both Python broker commands use `paper_keys.py` for a complete environment pair or the saved macOS Keychain item. The active [[Alpaca Paper Trading]] integration starts at the broker feedback step in the diagram. `alpaca_paper.py` uses the official alpaca-py TradingClient in paper mode to read status, buying power, restrictions, balances, positions and open orders. Its optional lookup uses the client order ID and keeps the fake broker’s side and quantity return format for active orders. It displays a snapshot for comparison with the paper dashboard. It cannot send orders. The strategy and synthetic database remain disconnected from Alpaca. Closed fills and ledger reconciliation remain future work.

## First supervised order
The separate `paper_order.py` command connects the risk, order and feedback steps. It checks the stable client ID, paper account, open orders and positions. The full one-share request requires zero existing SPY exposure. It blocks complex orders and any open SPY order, including partial or dollar-based buys. This covers the requested position cap at the time of the check. Other trading clients can change exposure between the reads and submission.

SQLite in `runs/spy-paper.sqlite` stores the intent and client ID before the one permitted paper request. The shared `record_intent` helper also supports the offline demo. PENDING covers an interrupted submission. UNKNOWN means the outcome needs confirmation. A matching broker record is tracked separately by broker ID, actual status and filled quantity. Check the actual status to distinguish filled, open, rejected and canceled orders. On restart an existing intent always takes the lookup path. The local pause flag prevents new submissions and leaves status available.

The monitor in `paper_monitor.py` reads SQLite without writing and matches both IDs through the GET-only Alpaca adapter. It reports changes to the terminal. The status command still owns restart reconciliation.

## Offline recovery demo
Run `python3 -m src.recovery` for a fresh two-process demonstration. Both processes use one SQLite file in a temporary subfolder of TradingLab’s `runs/`. The earlier persistent example used `runs/restart-check.sqlite`.

1. The bot records PENDING in `intent`. The fake broker commits BUY 1 to `accepted` under `synthetic-close-001-buy`. Confirmation is lost and the bot saves UNKNOWN.
2. A fresh Python process opens the same file, looks up the ID and verifies side and quantity. A match records ACCEPTED without another submission. A missing or conflicting record keeps the bot paused.
3. `paper.py` reads both tables in one read-only transaction. In this synthetic scenario holdings start at zero and there are no fills. An accepted BUY remains open, so the strategy waits. An unresolved order pauses the simulation.

The older backup and migration tools are separate from this process restart test.

### Earlier backup prototype (inactive)
For a persistent simulation, `python3 -m src.recovery --database orders.sqlite --initialize` creates a new file exclusively and starts the synthetic BUY. Use `python3 -m src.recovery --database orders.sqlite` for restarts. This opens an existing file only and stops if either required table is missing. Never use initialization to recover a lost file. It starts a separate simulation. These older options are outside the active local workflow.

SQLite serializes the intent check and update. A missing intent row triggers reconstruction from the fixed BUY 1 decision and a broker lookup. Both records must match that decision. A lookup timeout leaves the bot in UNKNOWN. A late submission timeout cannot overwrite a confirmation saved by another process.

### Independent broker and recovery storage
New persistent simulations use three separate directories keyed by the original absolute database path. These defaults are implementation choices.

| Purpose | Default | Optional setting |
|---|---|---|
| Primary snapshots | `~/.tradinglab-recovery` | `TRADINGLAB_RECOVERY_DIR` |
| Secondary snapshots | `~/.tradinglab-secondary` | `TRADINGLAB_SECONDARY_DIR` |
| Fake broker | `~/.tradinglab-broker` | `TRADINGLAB_BROKER_DIR` |

Keep the paths consistent across runs. The directories must be separate and outside the working folder and project. Both snapshots must pass verification before submission. The defaults share one computer. A second physical drive was not tested. The program warns when backups share a filesystem. Different filesystems can still share one physical drive. Do not initialize over an old simulation.

If the working folder disappears, recover the program files first. With the bot stopped, use the original absolute database path and run `python3 -m src.recovery --database /original/path/orders.sqlite --restore`. The program recreates missing parent directories, restores the intent as UNKNOWN and leaves the broker untouched. Restart with the same command without `--restore`. The feedback loop checks the independent broker record before confirming ACCEPTED. Missing or conflicting orders stay UNKNOWN. A missing broker file stops recovery.

Restore checks ACCEPTED, UNKNOWN and PENDING in that order. Within each state it checks the primary copy first and uses the secondary if needed. If both are absent it checks the next state. If copies exist but none validate, it stops. A successful restart can recreate a missing snapshot for the reconciled state. Damaged files are preserved for review. Losing the broker still prevents confirmation.

### Storage failures and older demos
A missing macOS mount under `/Volumes` blocks writes there. Backup writes are attempted independently. If one fails, the program reports DEGRADED and exits with an error. Before submission this prevents the BUY. During restart the broker check may already have succeeded. After storage returns, restart with the same database path to recreate a missing snapshot. Do not initialize again.

For a stopped legacy simulation, `python3 -m src.recovery --database new.sqlite --migrate-from old.sqlite` copies the fixed demo into an unused destination. It reads either a combined database or the older separate broker under the original primary directory. Keep the old path and primary directory setting unchanged. The program preserves the original files, rejects conflicting orders and starts the copy in UNKNOWN. Run `python3 -m src.recovery --database new.sqlite` to check the copied fake broker. No order is submitted. These historical records cannot verify later activity outside the simulation.

## Target component contracts
These are design requirements. Some checks, including market data validation and performance evaluation, are future work.
| Component | Responsibility | Check |
|---|---|---|
| Data | Save symbol, feed, event time, availability time and decision time in UTC | Reject future, stale, missing or duplicate bars |
| Strategy | Return a target with version and input reference | Identical frozen inputs reproduce the rule |
| Risk | Enforce allowed symbol, cash limit, position cap, pause flag and paper mode | Invalid target blocks submission |
| Execution | Persist a unique decision ID before submission and match it to a broker order ID | Timeout triggers a lookup before any retry |
| Feedback | Read positions, open orders and fills on startup and after submission | Unknown state blocks new orders. Partial fills update actual position |
| Evaluation | Compare equity, costs, exposure and drawdown with benchmarks | Every result traces to a run and code version |

## Build sequence
1. **Verify one supervised Alpaca paper order.** Use the Python bot to track the order and confirm that a fresh process finds the same order without submitting a duplicate.
2. **Add read-only Alpaca MCP.** Consult current official documentation, install and configure the integration, then inspect the enabled tools. Verify that the AI can read market data, account state, positions and order status and that no trading actions are enabled.
3. **Record baseline proposals.** Feed completed market prices to the Python baseline strategy and log its proposed decisions without submitting them.
4. **Schedule paper execution.** Have the Python bot run the strategy through its risk and execution controls. Compare results with buy-and-hold over the same period.
5. **Evaluate AI-assisted strategies.** Keep the baseline intact and run each hypothesis as a separate, reproducible experiment.

The offline demo remains a reference for recovery tests. Historical evaluation should replay completed bars in time order, model next-session costs and dividends, and keep the baseline comparable. Before unattended runs, verify pause handling and missed-run alerts. Review results and operational failures with Erik.

[Alpaca paper simulation](https://docs.alpaca.markets/us/docs/paper-trading) · [Order tracking](https://docs.alpaca.markets/us/docs/working-with-orders) · [[Current State]]
