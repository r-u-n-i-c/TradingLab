# Alpaca Paper Trading

The active connection is `alpaca_paper.py`. It uses the official alpaca-py SDK to read the paper account. The older `paper.py` reads local synthetic data only. Both are read-only. Only the separate supervised command below can submit a paper order.

## Mac setup
Open Terminal using zsh. The project environment was tested with Python 3.14.10. Run the following once. If .venv already exists, the first setup line after cd leaves it intact.

```zsh
cd /Users/rune/Downloads/TradingLab
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

### Save paper credentials once on macOS
Select the paper account in the [Alpaca dashboard](https://app.alpaca.markets/). In the TradingLab terminal run the following commands. Enter the paper key ID and secret only at the two hidden prompts. Keep both out of files, command arguments, Git, Obsidian, chat and logs.

```zsh
unset ALPACA_PAPER_KEY_ID ALPACA_PAPER_SECRET_KEY
.venv/bin/python -m src.paper_keys setup
```

The setup command saves both values in one macOS Keychain item under service `TradingLab.Alpaca.Paper` and account `paper-api`. It checks the saved values without contacting Alpaca. Running setup again replaces the saved pair. macOS may ask you to allow access. Use a trusted Python environment because [other scripts using the same Python executable may also have access](https://keyring.readthedocs.io/en/latest/#security-considerations).

In a new terminal in TradingLab, use `.venv/bin/python -m src.paper_keys check` to verify local access without displaying keys. Run `.venv/bin/python -m src.alpaca_paper` to check Alpaca authentication. Both the account and supervised commands automatically read the saved pair.

Use `.venv/bin/python -m src.paper_keys remove` to delete only this local item. This does not revoke broker credentials or clear environment variables. For a locked Keychain, check macOS permissions and retry.

### Optional environment variables
A complete pair of ALPACA_PAPER_KEY_ID and ALPACA_PAPER_SECRET_KEY overrides Keychain. If only one is set or a value is invalid, the command stops. Unset both to return to Keychain. The program does not read a .env file. Leave .env.example unchanged.

## Compare with the dashboard
Check status, buying power, cash, equity, position quantities and open orders against the same paper account. Review partially filled quantities separately. The three requests are sequential so values can change between reads. Record only the outcome and unresolved discrepancies in [[Current State]]. The command prints the snapshot locally and saves no account data.

## First supervised paper order
**Milestone 1 is in progress.** All submissions go through the supervised Python bot. The SDK workflow has passed mocked tests. Authenticated preview, submission and restart lookup succeeded. The order was accepted with 0/1 filled at last check. Use status only for this decision. The planned read-only MCP integration comes afterward and will have trading actions disabled.

For verification, compare the paper dashboard with the Python status command in a fresh process. Check the same client order ID, broker order, status and filled quantity, and confirm that there is only one order for the decision. Record the outcome without credentials or account details. A local ACCEPTED state alone does not establish a fill.

Erik confirmed the read-only account matched the dashboard. These commands use the same Keychain item or environment pair. Run from TradingLab. Do not change accounts or place concurrent SPY orders.

**Proposed order** — buy one SPY share at market, DAY, regular hours only. Client order ID `tradinglab-spy-buy-001`. Market orders have no price ceiling. A closed-market submission can queue for the next regular session and fill at a different price. Preview uses Alpaca’s clock and displays the next opening in Pacific time. Wait until the regular session to submit if you want to supervise the fill.

1. Check the proposal without submitting. The preview blocks restricted accounts, nonpositive buying power, any SPY holding, any open SPY order, complex orders and incomplete lists. Alpaca still decides whether funds are sufficient.
   ```zsh
   .venv/bin/python -m src.paper_order preview
   ```
2. Only if the preview is correct and you intend to submit, run this once. The command repeats the account and exposure checks.
   ```zsh
   .venv/bin/python -m src.paper_order submit --confirm BUY-1-SPY
   ```
3. Check the order even after a timeout or restart. Compare status and filled quantity with Orders in the Alpaca paper dashboard. Use `.venv/bin/python -m src.alpaca_paper` to check positions. An order can disappear from open orders after filling or cancellation.
   ```zsh
   .venv/bin/python -m src.paper_order status
   ```

Use `.venv/bin/python -m src.paper_order pause` to block new submissions across restarts. Use `.venv/bin/python -m src.paper_order resume` to clear the flag. Neither sends nor cancels anything. Pause cannot recall a request already sent. Manage any outstanding paper order in Alpaca.

An existing intent forces lookup only. The program never automatically resubmits, even after cancellation, rejection or an inconclusive lookup. Keep `runs/spy-paper.sqlite` and the client ID intact. If status is unknown or conflicts with the dashboard, pause and investigate. The local tracking database stores order metadata, never API credentials. This command does not sell a filled position.

[Alpaca timing and order types](https://docs.alpaca.markets/us/docs/orders-at-alpaca) · [Client ID lookup](https://docs.alpaca.markets/us/reference/getorderbyclientorderid)

## Read-only adapter safeguards
The client is constructed with paper=True. Its HTTP session permits only GET requests on the exact paper host and four approved routes. Redirects are disabled. Connection and read timeouts are five and ten seconds. The adapter uses the SDK's internal session attribute because this version has no public timeout parameter. Recheck the transport tests before changing the pinned SDK version.

| SDK call | Purpose |
|---|---|
| get_account | Read restrictions, status and balances including buying power |
| get_all_positions | Read held symbols and quantities |
| get_orders | Request open orders with a limit of 500 |
| get_order_by_client_id | Optional lookup by stable client ID, separate from the three snapshot reads |

The adapter reuses the fake broker's lookup method for active quantity orders. It checks the returned client ID and returns side and quantity. An error, missing order or unsupported status must pause reconciliation. A closed or filled order requires further review. Absence from open orders does not authorize a retry. The separate supervised adapter inherits the read methods and additionally allows a clock read and one narrowly validated paper order request.

## Troubleshooting
- Missing keys — run the Keychain setup above. Placeholders are rejected.
- HTTP 401 or 403 — verify the paper account and keys. Never switch to live keys.
- HTTP 429 — wait before trying again.
- Timeout or connection failure — check network access and retry the read later. TLS verification stays enabled.
- Invalid data or 500 open orders — no complete report is shown. Review the dashboard.
- WAIT means an order is open. PAUSE means review the error or account restrictions.

## Checks
Run `.venv/bin/python -m unittest discover` for the complete offline suite in `tests/`. The original 37 checks are included. Ten tests exercise the installed SDK with mocked HTTP transport. Four exercise local SQLite recovery. Sixteen supervised order tests passed, including a check that exact CLI confirmation is required before broker access. Seven additional credential tests passed, for 37 total. A separate macOS test verified cross-process access and cleanup with a dummy Keychain item. No actual paper submission was attempted by the tests. Erik subsequently confirmed the authenticated read-only report appeared in VS Code. Erik confirmed that the account summary, positions and open orders matched the paper dashboard. The earlier unauthenticated HTTP 401 was a reachability check only.

## Official references
[TradingClient](https://alpaca.markets/sdks/python/api_reference/trading/trading-client.html) · [Account](https://alpaca.markets/sdks/python/api_reference/trading/account.html) · [Positions](https://alpaca.markets/sdks/python/api_reference/trading/positions.html) · [Orders](https://alpaca.markets/sdks/python/api_reference/trading/orders.html) · [Order limits](https://docs.alpaca.markets/us/reference/getallorders-1) · [Paper trading](https://docs.alpaca.markets/us/docs/paper-trading)

[[Decisions]] · [[System Map]] · [[Current State]]

## First supervised buy · 2026-12-16
Codex ran `.venv/bin/python -m unittest test_paper_order` (16 mocked tests passed). Sandbox Keychain access failed initially. With approved access, `.venv/bin/python paper_order.py preview` passed authenticated checks and reported a closed market. Codex ran `.venv/bin/python paper_order.py submit --confirm BUY-1-SPY` once. Alpaca paper accepted the regular-hours market DAY order `tradinglab-spy-buy-001`, filled 0/1. A fresh `.venv/bin/python paper_order.py status` matched the same broker ID and returned accepted, 0/1. SQLite tracking had one row before and after restart. The restart used lookup only. No fill or independent dashboard count verified.

## Pending order check · 2026-12-16
Codex used the authenticated read-only Python adapter to look up the client ID, list open orders (limit 500) and read positions. Exactly one open SPY order matched the SQLite broker ID, accepted with 0/1 filled. No SPY position appeared. Running `check_limits("SPY", 1, positions, orders)` locally on those responses blocked another share because of the open order. No submission was attempted. This verifies the open-order input to the risk check in [[System Map]]. Fill and dashboard comparison remain pending.

## Watch the first order
From TradingLab run `.venv/bin/python -m src.paper_monitor` in a foreground terminal. Keep the Mac awake and connected. It prints the first check and changes every 30 seconds at most. It shows average price for fills and the final fill time in Pacific time when filled. It exits on filled, canceled, expired, rejected, replaced or a read error. Ctrl-C stops watching only. Add `--once` for one check. No background alerts or SQLite updates. Use the status command above to reconcile.

Codex verified an authenticated single check on December 16 at 22:42:53 PST, accepted 0/1. Repeated polling and fill display were tested with mocks only.

## Closing the laptop · 2026-12-16
Codex checked again with `.venv/bin/python paper_monitor.py --once` at 22:45:28 PST. Alpaca still reported accepted, 0/1. No overnight fill has been observed. The local monitor can stop while Alpaca retains the order. After waking the Mac, use status in the original working folder and compare the result with the paper dashboard. GitHub excludes the SQLite database and pause flag.
