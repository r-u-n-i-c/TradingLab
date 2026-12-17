# Decisions
## Confirmed direction
Erik’s goal is an automated trading system developed with an AI partner and evaluated in paper trading before considering real funds. Real-money trading requires Erik’s separate explicit authorization.

## Agreed architecture
| Owner | Responsibility |
|---|---|
| Python bot | Run strategies and schedules, check risk, submit all orders, persist intent and broker state, and reconcile after restart. |
| Alpaca paper trading | Simulate execution and supply account state, positions, fills and order status. |
| Alpaca MCP (planned) | Give the AI market data and read-only account, position and order inspection. Initially disable all trading actions, including placing, replacing and canceling orders. |
| Codex | Develop and verify software, explain results and maintain relevant Obsidian notes. |
| Obsidian | Preserve goals, decisions, explanations, experiment records and current progress. |

Only the Python bot may submit orders. The planned MCP connection cannot bypass those controls. This is the agreed design. See [[Current State]] for implementation evidence and [[00 Start Here#Milestones in order]] for the agreed sequence.

## Requirements agreed with Erik · 2026-12-16
- Stay offline or use paper trading until Erik explicitly authorizes real money.
- Enforce important requirements in code and verify them with automated checks.
- Track order states explicitly. A pending order is awaiting completion. After a timeout, the outcome may be unknown. Check broker records before retrying and block new orders while the outcome is uncertain.
- Before connecting autonomous execution to the paper broker, verify that the system recovers from a timeout and restart without duplicating an order.
- Verify lost-confirmation recovery with two Python processes using the same SQLite file inside TradingLab and the same stable order ID. Keep implementation and tests offline in the project folder. External storage and disk management are outside this milestone.

- Erik selected [[Alpaca Paper Trading]] for the paper phase. Integrate directly with Alpaca and keep the synthetic recovery demo separate. Real funds remain unauthorized.

- Use the official alpaca-py SDK for read-only paper access. Erik approved macOS Keychain for persistent paper credentials. Retain environment variable support. Keep credentials out of the vault, Git, chat and logs.

## First supervised paper order
Erik authorized implementation and manual review of one Alpaca paper order. Only SPY is allowed. The order and the total SPY position including outstanding buys are each capped at one share. Submission requires an explicit manual command. A timeout or restart requires lookup by the persisted client ID before any further action.

The proposed test is BUY 1 SPY, market, DAY, regular hours only. These order details and the conservative block on all open SPY orders are implementation choices. No approval for unattended trading or real funds is implied. See [[Alpaca Paper Trading]].

## Choose one research priority
Check one box before comparing strategies. Edit the suggested limits before seeing results.
- [ ] Return first — improve net return over buy-and-hold without a larger maximum drawdown.
- [ ] Downside first — reduce the worst peak-to-trough decline. I would give up at most ___ percentage points of annual return for that.
- [ ] Learning first — demonstrate a reproducible comparison and reliable recovery. Keep profitability as an open question.

## Proposed defaults
| Choice | Starting point | Reason |
|---|---|---|
| Market | One US equity ETF, SPY as an example | One price series and a natural benchmark |
| Frequency | Last trading session of each week after close | Fits a weekly review schedule |
| Tooling | Python, local SQLite, Git, Obsidian | One folder for human and AI collaborators |
| Model | Fixed rule first, then a model that can veto exposure | Measure the added value of the model |
| Limits | No borrowing or shorting. No paid services initially | Keep assumptions easy to inspect |

For a future recurring trial, proposed settings include simulated balance, maximum position, monthly budget, review day and alert channel. Choose a machine that will be awake at the scheduled time. A missed decision should be logged and flagged.

## Decision history
Append a dated line when a choice changes. Include the reason, affected experiment and first run using the change. Preserve previous entries.

2026-12-16 — Erik confirmed Alpaca to use its paper environment directly. The first integration reads the account without trading. No research experiment was run.

2026-12-16 — Erik chose Python as the sole order submission path so supervised and scheduled orders share the same controls. Verify the supervised paper workflow first. Read-only MCP follows in milestone 2. This supersedes the earlier MCP-first evaluation plan. No experiment or order was run for this decision.

[[Current State]] · [[001 Baseline]]

2026-12-16 — Erik approved building automatic read-only order monitoring. Foreground polling every 30 seconds and Pacific display time are implementation defaults. No scheduled trading was authorized.

2026-12-16 — Erik requested GitHub publication of the code and documentation. Codex chose private visibility as the default. Local credentials and runtime state stay outside Git.

2026-12-16 — Erik approved organizing Python code in `src/` and Obsidian notes in `docs/`. Codex chose module commands from the root and retained the existing runtime paths.
