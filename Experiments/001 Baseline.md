# 001 Baseline
**Status** • Proposed, unrun. The five-price demo tests mechanics only.

**Question** • How does a weekly trend rule compare with simply holding the same ETF?

## Freeze before testing
- Select the objective in [[Decisions]]. Specify the feed, dates, starting cash, position cap, code revision and per-trade cost assumption.
- Proposed rule: after the last trading session each week, compare that close with the mean of the last 20 completed daily closes including that day. Above the mean targets the allowed allocation. Otherwise target cash. Wait for all 20 observations.
- Use the next available regular session open plus modeled trading costs for historical fills. Record actual simulated fill times in paper mode. Apply the same cash assumptions, price basis and dividend treatment to both portfolios.
- Use an earlier development period and reserve a later untouched period. Record the split before tuning. Keep every attempted version. Start a fresh forward record after changing a rule.

## Review
| Metric | Hold | Rule |
|---|---|---|
| Net return | Pending | Pending |
| Largest peak-to-trough loss | Pending | Pending |
| Average invested fraction | Pending | Pending |
| Trades and costs | Pending | Pending |
| Missed decisions or errors | Pending | Pending |

Record dates and decision count. Explain the largest divergence. Check whether lower exposure accounts for a smaller loss. Alpaca paper accounts omit dividends and some execution costs. Reconcile those separately when comparing performance.

## Follow-up
For experiment 002, freeze the rule and let AI choose only whether to skip a week when the rule wants exposure. Save input timestamps, model, prompt, response and cost. Track avoided losses and missed gains. Missing model output counts as an incident. Keep the comparison separate from the baseline.

[Paper simulation limits](https://docs.alpaca.markets/us/docs/paper-trading) · [[Experiment Template]] · [[Current State]]
