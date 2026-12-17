# Working agreement
Project notes live in docs/ and Python modules in src/. Run commands from the repository root. Read Current State.md first, then Decisions.md and System Map.md. Follow the active experiment when relevant. Inspect the current code before relying on a note. Distinguish proposed defaults from Erik’s decisions.

Keep the project offline or paper-only. Keep credentials outside the vault. Never infer authorization to use real money. Preserve prior experiment records. For a new hypothesis copy the experiment template and record assumptions before running it.

Codex develops and verifies the software and maintains Obsidian notes for goals, decisions, explanations, experiment results and progress. Follow the milestone order in 00 Start Here.md. The Python bot owns strategy execution, scheduling, risk checks, submission, persistent order state and restart recovery. All order submissions must pass through those controls. Alpaca paper trading supplies simulated execution and account state.

Treat Alpaca MCP as planned until installation and verification are documented. At milestone 2 consult current official documentation and verify the actual enabled tools. Keep MCP trading actions disabled. Use MCP only for AI market data and read-only account, position and order inspection. Distinguish mocked tests, offline runs and authenticated paper observations in the notes. Real-money trading requires Erik’s separate explicit authorization.

Include relevant project note updates in every development task. Record Erik’s confirmed choices in Decisions.md and label proposals separately. Update System Map.md when the design changes. Append verified outcomes to the relevant experiment note without overwriting earlier runs. Identify who confirmed each result and keep expected or untested behavior separate from observations.

At the end of each work session update Current State.md in place. Record the exact check performed, the observed result, any unresolved issue and exactly one clear next task. If file access is read-only, provide replacement text for that note. Explain the change in plain language and connect it to the system diagram.
