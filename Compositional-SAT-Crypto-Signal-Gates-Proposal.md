# Compositional SAT/MaxSAT Signal-Gate Discovery for Crypto Execution

**One-page research proposal · November 30, 2026 · Draft, not a validated trading method**

## Problem and thesis

Crypto order books are nonstationary, uneven in depth, and costly to trade. A visually compelling pressure pattern can fail after spread, fees, slippage, latency, and unfilled orders. We propose a system that discovers **readable Boolean buy/sell gates** from causal microstructure data, tests them with realistic replay, and exports frozen rules to a deterministic runtime. A mixture-of-experts (MoE) may suggest candidate feature switches and interactions; it never emits live orders. SAT-family methods may encode or select candidate rules under explicit constraints. Neither MoE nor SAT guarantees predictive edge or profitability.

## Gate representation

For each decision time \(t\), construct \(x_t\) only from data received by \(t\): signed trade flow, book imbalance and replenishment, spread in bps and ticks, quote age, available depth, volatility, and lagged quote response. Each switch is a threshold predicate, for example `BUY_FLOW_10S > pair_robust_q90` or `BOOK_FRESH = true`. Entry and exit formulas are separate:

```text
BUY  = VALID_BOOK AND SPREAD_OK AND (BUY_FLOW_PERSISTENT OR BID_REPLENISHING)
SELL = SELL_FLOW_PERSISTENT OR BID_DEPTH_BREAK OR RISK_INVALIDATION
```

2-SAT and 3-SAT describe formula/constraint classes, not increasingly powerful trading signals. We will compare bounded two-literal and three-literal rule grammars. Safety checks such as fresh data, valid sequence, risk limits, and exchange minimum size remain deterministic hard preconditions. MaxSAT or pseudo-Boolean optimization is appropriate for choosing a compact, diverse set of candidate gates subject to cost, breadth, turnover, and exposure constraints. If selecting one already-scored gate, sorting scores is simpler than SAT.

For a bounded library, let \(z_m\in\{0,1\}\) select training candidate \(g_m\), and \(e_m\) mark predeclared eligibility (trade-count, drawdown, breadth, and positive-net-evidence limits). A prototype selection objective is \(\max \sum_m w_m z_m\), with \(z_m\le e_m\), \(\sum_m z_m\le K\), per-pair exposure-concentration caps or a minimum breadth constraint for universal-gate tests, and conflict clauses \((\neg z_i\lor\neg z_j)\) for redundant, competing training triggers. Set \(w_m=\max(0,\operatorname{LCB}_\alpha(\hat\mu_{net,m}))\), where \(\hat\mu_{net,m}\) is the **block-level post-cost training net return** across purged training blocks. Estimate uncertainty across blocks, not correlated individual trades. If no gates are eligible or the coverage constraints cannot be satisfied, return no library. Trigger overlap is only a proxy; feature-family similarity alone should not automatically ban two gates. The chosen library still needs joint portfolio replay under deterministic capital-contention priority because gate returns are not additive when positions overlap or share capital. See Section 6.1 of the full protocol.

## Proposed pipeline

1. **Data and features:** preserve event/receive timestamps, sequence integrity, raw trades, and book updates; derive versioned normalized features and feed-health flags. The current Kraken recorder emits two-second aggregates; that supports sampled pressure analysis but cannot fully separate every order addition, cancellation, and execution.
2. **Candidate harvesting:** enumerate a bounded interpretable grammar and compare it with optional MoE proposals, targeting \(10^4\)–\(10^6\) candidates only as a measured compute goal. Proposals must compile against an approved feature schema, be deduplicated, and use training data only.
3. **Causal scoring:** create a signal at \(t\); simulate submission after stated latency; fill at a subsequent executable quote or book walk. Compute net P&L after venue fees, spread, impact, and fill uncertainty. Record unfilled, partial, and censored outcomes explicitly.
4. **Hierarchical optimization:** shortlist individual gates, calibrate by feature family or training-only liquidity regime, then compose a small set under global constraints. Joint replay processes events chronologically, prioritizes risk-reducing exits, and breaks simultaneous-entry ties using a frozen training-only gate rank followed by canonical venue/pair/gate IDs. Reserve capital for accepted orders/positions and record rejected contenders. Re-evaluate the combination as a joint portfolio because per-gate P&L is not additive under shared capital or overlapping trades.
5. **Validation and export:** run nested chronological walk-forward folds with purging for feature/holding horizons, pair- and venue-held-out tests, and a locked final period. Freeze the final gate before prospective paper monitoring. Export formula, thresholds, feature and code hashes, venue execution profile, and evidence.

## Evaluation and falsification

Compare no-trade, simple baseline, depth-only, flow-only, combined gates, grammar-only search, and MoE-assisted search under equal data and compute budgets. Use ablations and time-shuffled controls. Report net return, trade count, win rate, drawdown, tail loss, fees/spread/impact, turnover, fill and censor rates, pair/venue breadth, latency, and data coverage. Require minimum sample breadth and stable parameter neighborhoods; estimate selection risk for the full trial library (for example PBO/CSCV or block-bootstrap family-wise inference). A positive training score alone is never evidence of a winner.

The proposal is falsified if added order-book features fail to improve held-out net outcomes, selected gates collapse under subsequent-quote fills or cost stress, results depend on one pair/event, neighboring thresholds fail, or forward paper results are negative. Platform portability is a measured outcome: shared normalized signal semantics may transfer, but each venue’s fees, ticks, depth, queue behavior, and execution model must be retested. User fee/risk customization changes the evaluation profile and does not inherit another profile’s performance claim.

## Starting evidence and references

The current Kraken SAT tuner searches 464 preset depth/spread gates; it does not yet use executed-flow sequences or event-level cancel/replenishment data. Local pilot work found no improvement from adding flow to price/spread in one later window and found that graph-shaped recovery rules did not persist on a subsequent window. These are exploratory results, not confirmatory evidence; see [the full research protocol](Boolean-Signal-Gate-Discovery-Research-Draft.md) and [the pilot evidence appendix](pilot-evidence.md).

- Cont, Kukanov & Stoikov, [*The Price Impact of Order Book Events*](https://arxiv.org/abs/1011.6402).
- Silantyev, [*Order flow analysis of cryptocurrency markets*](https://doi.org/10.1007/s42521-019-00007-w).
- Shi et al., [*DynamicSAT*](https://doi.org/10.4230/LIPIcs.CP.2025.34) (SAT-solver configuration, not trading-rule discovery).
- Ansótegui et al., [*MaxSAT by Improved Instance-Specific Algorithm Configuration*](https://doi.org/10.1016/j.artint.2015.12.006).
- Bailey et al., [*The Probability of Backtest Overfitting*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253).
