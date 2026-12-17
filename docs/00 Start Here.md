# Trading Lab
**Goal** • Build an automated trading system with an AI development partner. Evaluate it in paper trading before considering real funds. Only Erik can authorize real-money trading through a separate explicit decision.

**Where we are** • Milestone 1 is in progress. Erik confirmed that the Python account snapshot matched Alpaca’s paper dashboard. The supervised order and recovery workflow has passed mocked tests. Alpaca accepted the paper order and a fresh process matched it. Fill and dashboard verification remain open. See [[Current State]] for the next task.

## Who does what
- The **Python bot** owns strategy execution, scheduling, risk checks, order submission, saved order state and restart recovery. All orders must pass through its execution controls. Scheduling is planned.
- **Alpaca Paper Trading** simulates execution and supplies account, position and order records.
- **Alpaca MCP** is planned for AI access to market data and read-only account inspection, including positions and order status. Trading tools must be disabled. Installation and permissions are unverified.
- **Codex** develops and verifies the software and maintains the relevant notes with Erik.
- **Obsidian** holds goals, decisions, explanations, experiment results and current progress.

## Milestones in order
1. **Verify one supervised Alpaca paper order.** Use the Python bot to track the order and confirm that a fresh process finds the same order without submitting a duplicate.
2. **Add read-only Alpaca MCP.** Consult current official documentation, install and configure the integration, then inspect the enabled tools. Verify that the AI can read market data, account state, positions and order status and that no trading actions are enabled.
3. **Record baseline proposals.** Feed completed market prices to the Python baseline strategy and log its proposed decisions without submitting them.
4. **Schedule paper execution.** Have the Python bot run the strategy through its risk and execution controls. Compare results with buy-and-hold over the same period.
5. **Evaluate AI-assisted strategies.** Keep the baseline intact and run each hypothesis as a separate, reproducible experiment.

The research question is whether AI-assisted decisions improve results after costs. The answer is still open.

## Your first five minutes
1. In the left file list, open this note. Click a sentence to edit it. If you see a book or pencil icon, the pencil switches to editing.
2. Review your reason for building the project below. Obsidian saves edits automatically.
3. Follow [[System Map]]. In editing mode use **Cmd-click** on Mac or **Ctrl-click** on Windows. Use the back arrow to return here.
4. Open [[Current State]]. This is the one note to revisit every time you work.

**My reason for building this is** for clout.

## What lives where
- [[Current State]] holds the next task, what actually works and what is blocked.
- [[System Map]] explains how market observations become orders and how fills change the next decision.
- [[Alpaca Paper Trading]] explains the verified account connection and supervised Python commands.
- [[Decisions]] distinguishes Erik’s choices from working assumptions.
- [[001 Baseline]] defines the first comparison. Duplicate [[Experiment Template]] for future ideas.
- [[AGENTS]] gives an AI collaborator the project rules.

## Working with an AI
Open this same TradingLab folder in your coding assistant and grant it access. Ask “Read AGENTS.md and Current State.md, then do the next task and update the notes with what you verified.” A standalone chat needs access to current files. Attach Current State.md and the relevant note if the chat cannot see the folder. Save any returned updates locally.

Keep notes and code together in a private Git repository when ready. Commit at a working milestone. Keep account keys outside this folder. The offline exercise needs only Python 3.
