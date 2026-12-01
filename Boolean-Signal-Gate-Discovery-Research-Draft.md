# Hierarchical MoE-Proposed, SAT-Constrained Signal Gates for Crypto Microstructure

**Working research draft and protocol · November 30, 2026**

**Status:** proposal with preliminary, non-confirmatory results from the existing Kraken research stack. It is not a validated strategy, a claim of profitability, or a deployment recommendation.

## Abstract

Crypto market microstructure produces many observable events: aggressive trades, changes to resting bid and ask depth, spread changes, quote replenishment, and price responses. This paper proposes a reproducible pipeline in which an optional mixture-of-experts (MoE) model proposes candidate predicates and interactions, a constrained Boolean grammar and SAT-family methods represent or select rules, and a deterministic replay evaluates them. A frozen runtime evaluator would apply a selected rule without asking a language model to emit orders. The method tests whether gates retain after-cost performance across time periods, pairs, and venues. Neither MoE nor SAT creates predictive information: every candidate must be scored with a causal replay and survive untouched evaluation.

The initial Kraken implementation tests a bounded grid of depth-and-spread entry gates and uses Z3 feasibility queries to select the best eligible training score. It does not search executed trade-flow sequences, quote additions and cancellations, cross-venue features, or exit-rule combinations. Existing exploratory Kraken studies found that several flow and recovery rules did not retain positive results on later windows, so the paper treats those as negative or inconclusive pilot evidence, not as proof of an edge. The proposed evaluation uses subsequent-quote fills, explicit fee and impact models, purged chronological validation, pair- and venue-level reporting, and forward paper trading. Its primary outcome is not “the best historical gate,” but whether a frozen gate family produces stable, tradable net results outside the data used to select it.

## 1. Research question

Can a constrained library of simple, human-readable Boolean entry and exit gates identify short-horizon crypto microstructure patterns whose net performance survives realistic execution costs and transfers to unseen dates, pairs, and exchanges?

The user-facing objective is a library of candidate gates that can be inspected and customized. A candidate should show:

- its exact buy and sell formula;
- which observed data caused each condition to pass or fail;
- the venue, pair, time window, and data-quality state;
- entries, exits, fills, costs, missed or censored outcomes, and net results;
- how much evidence supports the result and where it was validated.

“The optimizer found a profitable gate” is not an acceptable result unless the gate was frozen before evaluation and its test evidence is reported separately.

## 2. Terminology: gates, clauses, and SAT

### 2.1 Primitive predicates

At decision time \(t\), let \(x_t\) be a feature vector computed exclusively from observations received by \(t\). A primitive predicate converts one feature into a Boolean value. For example:

- `fresh_book(t)`: the synchronized book is valid and its age is below the configured limit;
- `spread_ok(t)`: spread in both basis points and ticks is below a threshold;
- `buy_flow(t, W)`: signed executed buy flow over window \(W\) is unusually positive relative to that pair's causal baseline;
- `bid_replenish(t, W)`: bid depth replenishes after consumption over window \(W\);
- `depth_pressure(t, W)`: normalized bid-versus-ask depth pressure and its change exceed thresholds;
- `ask_pull(t, W)`: ask liquidity has been removed faster than it has been replenished;
- `response_up(t, H)`: a lagged quote response over horizon \(H\) is positive. This is evaluated as a feature known at \(t\), not as the future label.

Features should normally use normalized quantities, such as \((B-A)/(B+A+\epsilon)\), log depth ratios, robust rolling z-scores, or pair-relative quantiles. Raw USD depth and one absolute threshold are not comparable across a large and a thin pair.

### 2.2 A gate is not the same as a SAT formula

A trading gate is a Boolean decision rule, such as:

```text
BUY = fresh_book AND spread_ok AND buy_flow AND bid_replenish
SELL = sell_flow OR bid_pressure_break OR risk_invalidation
```

A 2-SAT formula is a conjunction of clauses with at most two literals per clause; 3-SAT uses at most three. Those are representations of constraints over Boolean variables. A gate might be represented by such a formula, but calling every gate a “3-SAT equation” does not by itself define a trading strategy or its objective.

It is also important to separate **offline search** from **runtime evaluation**. The selected Boolean rule can be evaluated directly as a short deterministic program; it does not need a SAT solver on every market update. SAT's complexity concerns solving the offline constraint problem, not testing a frozen rule against one new feature vector. Rule evaluation latency still has to be benchmarked in the actual recorder-to-signal path; no sub-millisecond guarantee follows from choosing Boolean rules.

The current Kraken optimizer is a useful but narrower example: it evaluates **464** predeclared combinations of four numeric depth/spread parameters, then uses Z3 feasibility queries to select the highest precomputed training P&L among eligible candidates. In this implementation, SAT is an optimizer over candidate scores; it does not discover the features or learn a buy/sell pattern from the graph. The source reference points to the companion Sabrina Console workspace and is not included in this research-only repository.

### 2.3 What 2-SAT, 3-SAT, and MaxSAT could do here

- **2-SAT:** useful for fast feasibility and smaller rule constraints. It is polynomial-time solvable, so it is not a general mechanism for discovering market edge.
- **3-SAT:** can encode a richer bounded Boolean selection problem. It is NP-complete in general; practical performance depends on the structured encoding and solver, not the label “3-SAT.”
- **Weighted MaxSAT / pseudo-Boolean optimization:** may select a set of gates or feature clauses while satisfying operational constraints and maximizing a weighted score. This is the more natural SAT-family approach if some preferences are soft (e.g., simplicity, breadth, drawdown) and other rules are hard (e.g., no trade on stale books).
- **Continuous parameter search:** spread caps, thresholds, decay constants, and horizons are numeric. A SAT solver needs these discretized or otherwise encoded. Grid search, Bayesian optimization, or evolutionary search can propose numeric candidates; the replay evaluator must still score them causally.
- **Safety checks:** freshness, valid sequence, allowable order size, account risk limits, and exchange min-notional checks are better enforced as explicit deterministic preconditions. They do not become safer merely by being written as 2-SAT clauses. A 2-SAT layer can be studied for pairwise configuration constraints, but it should not be advertised as a speed tier for trade signals.

For millions of candidate gates, do not enumerate every arbitrary formula. Define a compact grammar, cap formula size and interaction order, deduplicate equivalent rules, cache feature predicates, and screen candidates only inside training folds. A million candidate rules tested on the same short history can produce an impressive-looking winner by chance.

### 2.4 MoE as a candidate proposer, not an execution authority

An MoE can be evaluated as a way to propose diverse predicates or feature interactions—for example, separate experts for trade flow, book replenishment, liquidity/spread state, and cross-venue context. Its proposal output should be structured data containing feature IDs, transformations, windows, thresholds or ranges, expected direction, rationale, and code/schema versions. The candidate must be compiled against an approved feature catalog; free-form model output must never become an order instruction.

The proposal step must see training data only. Each candidate gets a provenance record and is compared against candidates from a non-MoE grammar search under the same budget. Measure whether the MoE adds **new, stable, out-of-sample** candidates—not whether it generates many syntactically different gates. An MoE may help with candidate diversity; it does not guarantee useful discoveries, prevent overfitting, or guarantee runtime latency. The live rule engine should remain deterministic and versioned after selection.

### 2.5 Correct cost invariant and user customization

Costs must not be counted twice. Compute net outcomes after venue-specific fees, executable spread, and impact. A candidate passes the research friction check only if a conservative lower confidence bound on **net** return remains above zero under the declared cost stress, with minimum trade and coverage requirements. Equivalently, if the score is stated as gross edge, compare its lower bound to all-in costs; do not subtract those same costs again.

Changing a user's fee tier or maker/taker mode changes the execution and cost evaluation. It may leave the signal formula untouched, but the gate must be re-evaluated under those assumptions before its result is shown as usable for that user or venue. User risk caps are deterministic hard constraints, not evidence that the signal is profitable.

## 3. Microstructure hypothesis

The proposed economic mechanism is a sequence, not a single “green bar”:

1. **Pressure appears:** aggressive buyers consume asks, bids strengthen or replenish, or asks are pulled.
2. **Pressure persists:** the signal survives more than one noisy observation and is not solely a single burst or a stale quote.
3. **The market responds:** the next valid midpoint or microprice moves in the expected direction while the spread and executable depth remain tradable.
4. **The pressure changes:** flow weakens, the book stops replenishing, bid depth deteriorates, or sell pressure arrives. The exit logic reduces or closes inventory.

This is a hypothesis to test. Resting orders can be canceled; visible depth is not a promise to trade. Executed flow can describe a price move already under way without predicting the next move. Published work relates short-horizon price changes to order-book events, including trades, limit orders, and cancellations, and crypto-specific order-flow work reports that trade-flow and aggregate book-flow measures can behave differently. Neither result guarantees that a lagged signal will survive fees and impact. [Cont, Kukanov & Stoikov](https://arxiv.org/abs/1011.6402); [Silantyev, *Order flow analysis of cryptocurrency markets*](https://ideas.repec.org/a/spr/digfin/v1y2019i1d10.1007_s42521-019-00007-w.html).

### 3.1 Candidate feature families

| Family | Candidate causal features | Data requirement |
|---|---|---|
| Executed flow | Signed USD flow; buy/sell ratio; trade count; size concentration; acceleration; inter-arrival time; short red/green sequences | Timestamped trades with aggressor side and deduplication |
| Resting book | Imbalance by L1/L5/L10; queue-weighted OFI; microprice; depth slope; bid/ask replenishment; depletion; spread and depth persistence | Timestamped, sequence-checked L2 updates |
| Liquidity events | Adds, cancels, executions, and replacements by side and distance from mid; cancel/add rate; replenishment delay | Raw book events or sufficiently granular deltas; snapshots alone cannot uniquely identify cause |
| Tradability | Quote age; spread in bps and ticks; top-of-book notional; estimated VWAP/book walk for the ticket; minimum order size; tick/lot constraints | Synchronized quote and depth plus venue-specific rules |
| Price response | Lagged midpoint/microprice change; excursion after a signal; realized volatility; shock/recovery state | Causal prior quotes; future movements reserved for labels only |
| Cross-market context | Lead/lag flow and return, spot/perpetual basis, funding, open interest, liquidation events | Time-synchronized feeds from each venue/instrument; unavailable in the current Kraken spot gate inputs |

The current Kraken WS recorder subscribes to ticker, trade, and book feeds and emits 2-second aggregates. Those are useful for multi-resolution flow research, but 2-second book snapshots do not preserve every order add, cancellation, or replacement. The archived feature set therefore supports a **sampled proxy** for book changes, not full event-level cancellation/replenishment attribution. The recorder source reference points to the companion Sabrina Console workspace; the pilot findings are included in [the pilot evidence appendix](pilot-evidence.md).

## 4. Proposed gate grammar and switch library

Each candidate has separate entry and exit formulas. A first version should limit each side to at most four condition families and expose readable switches rather than millions of opaque free-form formulas.

### Example entry grammar

```text
BUY = VALID_BOOK
      AND SPREAD_WITHIN_CAP
      AND (BUY_FLOW_PERSISTENT OR BID_REPLENISHMENT)
      AND DEPTH_PRESSURE_POSITIVE
```

### Example exit grammar

```text
SELL = SELL_FLOW_PERSISTENT
       OR BID_DEPTH_BREAK
       OR (PRICE_GIVES_BACK AND FLOW_WEAKENS)
       OR RISK_INVALIDATION
```

The formulas above are examples for research, not selected or validated rules. A user-configurable gate profile should define:

1. **Features:** which observations are included and their units.
2. **Window scales:** e.g., event-count and elapsed-time windows; all windows close before decision time.
3. **Threshold transforms:** fixed threshold, rolling quantile, or robust z-score, with minimum sample count.
4. **Persistence / hysteresis:** how many independent observations or how much cumulative evidence is needed to turn a state on or off. Prefer state-based rearming to an arbitrary wall-clock timeout where appropriate.
5. **Spread and liquidity limits:** both entry and exit tradability constraints; exit logic must not silently inherit an entry-only cap.
6. **Position policy:** one position per pair/gate, max notional, partial exits, risk exit, and handling of open positions at data gaps.
7. **Execution assumptions:** venue, order type, fee tier, latency, queue model, and impact model.

Every UI knob must map to a named feature or rule and be drawn on the graph. If a chart panel is not used by the active gate, the graph should label it “context only.”

### Proposed profile output

```json
{
  "gate_id": "content_hash",
  "entry_formula": "fresh_book AND spread_ok AND (buy_flow_persistent OR bid_replenishment)",
  "exit_formula": "sell_flow_persistent OR bid_depth_break OR risk_invalidation",
  "feature_versions": {},
  "thresholds": {},
  "execution_profile": {"venue": "...", "mode": "...", "fee_schedule_version": "..."},
  "validation": {"train": {}, "validation": {}, "locked_test": {}, "forward_paper": {}}
}
```

## 5. Causal replay and score definition

### 5.1 Decision and fill chronology

At time \(t\), compute all features from observations with event and receive timestamps no later than \(t\). If the gate fires, submit a hypothetical order after a configured observation/latency delay. The fill uses the **next eligible quote or a book-walk estimate**, never the same quote that created the signal. Record:

```text
event_ts, recv_ts, decision_ts, order_ts, fill_ts,
venue, pair, feature_snapshot, gate_id, gate_version,
signal, block_reason, intended_size, available_depth,
fill_assumption, fill_price, fees, slippage, state, exit_reason
```

Stale books, sequence gaps, crossed/invalid quotes, duplicate events, reconnects, and missing windows suspend new signals. If a position's exit cannot be reconstructed, mark it censored; do not silently treat it as a win, loss, or flat close.

### 5.2 Net trade outcome

For each completed trade, calculate net P&L from executable entry and exit assumptions, not midpoint movement alone:

\[
\text{NetPnL} = \text{exit proceeds at executable bid/limit fill}
- \text{entry cost at executable ask/limit fill}
- \text{fees} - \text{impact} - \text{other venue costs}.
\]

For taker scenarios, walk the visible book to the requested size and stress latency/slippage. For maker scenarios, report fill probability and adverse selection separately; a passive order that was not touched or filled is not a completed profitable trade. Unknown queue priority must remain an explicit uncertainty, not a guaranteed spread capture.

### 5.3 Candidate-selection objective

Do not maximize the largest training dollar P&L alone. That favors a lucky pair, a high-turnover rule, or a single extreme event. Candidate gate scoring and portfolio gate selection are separate tasks. For a single rule, rank replayed candidates under a predeclared robust objective. For a collection of rules, use SAT-family optimization only after joint replay can account for shared capital, overlapping positions, and correlated exposure. A possible objective is to maximize a conservative portfolio score subject to hard constraints such as:

- minimum completed trades and minimum number of pairs/time blocks;
- net positive evidence across multiple validation blocks, after conservative costs;
- maximum drawdown and tail-loss limits;
- a minimum share of pairs/venues with acceptable results;
- a turnover and concentration penalty;
- penalties for excessive formula complexity or fragile threshold sensitivity.

Among candidates meeting those conditions, rank by a predeclared robust statistic such as a lower confidence bound on block-level net return or a conservative lower quantile of per-pair outcomes. Report the full distribution, not only the selected scalar score. Cost and fill stress tests should include adverse settings. For millions of related candidate gates, use multiple-testing diagnostics such as PBO/CSCV or a block-bootstrap family-wise procedure; false-discovery procedures such as Benjamini–Hochberg may be reported as an additional exploratory analysis, with their dependence assumptions stated. No single correction replaces an untouched forward test.

## 6. Search architecture: from thousands to millions of gates

1. **Build a canonical event/feature store.** Normalize venue messages into timestamped trades, quotes, and book events. Keep raw messages or lossless event deltas, sequence numbers, receive times, and feed-health records.
2. **Create a versioned predicate catalog.** A predicate includes feature definition, window, normalization, threshold, missing-data semantics, and code hash. This makes a gate reproducible across C, Python, and exchanges.
3. **Generate candidate clauses.** Construct bounded 1-, 2-, and 3-literal clauses from the approved catalog. Reject contradictory, duplicate, or semantically redundant clauses. Limit formula depth and feature count.
4. **Harvest candidates within training only.** Compare deterministic grammar enumeration with an optional MoE that proposes feature interactions and parameter ranges. Enforce a fixed compute/trial budget, schema validation, deduplication, and candidate provenance.
5. **Use staged screening.** Cache predicate bitsets and evaluate large candidate families quickly on **training data only**. Do not use the holdout to decide which atoms or thresholds to keep.
6. **Replay shortlisted gates.** Apply causal fills, execution costs, and the same open/exit state machine. Record trade-level outcomes, not only aggregate scores.
7. **Optimize constraints.** Use MaxSAT/SMT/pseudo-Boolean solving for explicit choices such as a bounded number of clauses, no mutually incompatible rules, minimum pair coverage, risk limits, or selection of a small diverse portfolio. If the task is simply “choose the single gate with the best precomputed score,” direct sorting is simpler than SAT. A selected set must be evaluated in joint portfolio replay because per-gate scores may not add under capital and position constraints.
8. **Evaluate unseen data.** Freeze the search grammar, candidate winner, and execution model before outer test windows. Keep forward paper results separate from all historical tuning results.
9. **Export the readable gate.** Include the formula, exact thresholds, data requirements, venue-specific execution profile, model/version hashes, and validation evidence.

### 6.1 Formalizing when MaxSAT is warranted over rank-sorting

Selecting one highest-scoring gate from precomputed replay results is a ranking problem: apply hard eligibility filters, then sort. MaxSAT or pseudo-Boolean optimization becomes useful when choosing a **bounded set of gates** subject to conflicts, coverage, and diversity constraints. These constraints must be specified before examining the locked test period.

Let \(z_m \in \{0,1\}\) indicate whether candidate gate \(g_m\) from the current training fold's generated set \(\mathcal G_{train}\) is selected. Let \(e_m \in \{0,1\}\) be a predeclared training-only eligibility flag (minimum completed trades and valid blocks, pair evidence, drawdown limit, and positive block-level net-return lower bound), \(u_p \in \{0,1\}\) indicate selected-library coverage of pair \(p\), and \(a_{mp}=1\) when gate \(m\) has sufficient training evidence on pair \(p\). Let \(H_{mp}\) be gate \(m\)'s training-only committed-capital-time exposure on pair \(p\) in its independent replay, and \(H_m=\sum_p H_{mp}\). A selection model can use either a per-pair concentration cap or a breadth floor, depending on the study question:

\[
\begin{aligned}
\max_{z,u}\quad & \sum_m w_m z_m \\
\text{s.t.}\quad & z_m \le e_m && \forall m, \\
& \sum_m z_m \le K, \\
& u_p \le \sum_m a_{mp}z_m && \forall p, \\
& \sum_p u_p \ge P_{min} && \text{(universal-gate breadth test; optional)}, \\
& \sum_m H_{mp}z_m \le \rho_p\sum_m H_mz_m && \forall p \text{ (per-pair concentration cap; optional)}, \\
& z_i + z_j \le 1 && \forall (i,j) \in C_{train}, \\
& \sum_{m \in F_k} z_m \le K_k && \forall \text{ declared family } F_k.
\end{aligned}
\]

Here \(u_p\) records whether the selected library covers pair \(p\); \(P_{min}\) is a preregistered breadth floor for a universal-gate claim; \(\rho_p\) is a preregistered maximum exposure share for pair \(p\); \(K\) limits library size; and \(K_k\) optionally limits how many rules come from one feature family. The exposure cap above is a **selection-stage proxy** based on independent gate replays; it is not exact when gates compete for fills or capital. The joint portfolio replay must enforce the actual per-pair and total capital caps. Invalid/stale feed data must also be blocked by a fixed runtime data-quality guard, not merely by historical eligibility. If no eligible positive-weight gate exists, return an empty library before imposing minimum coverage; if the remaining eligible gates cannot meet required coverage or risk constraints, return no admissible library rather than relaxing the constraints to force a selection.

For a proposed redundancy graph, define \(T_m\) as gate \(m\)'s training trigger events keyed by pair and timestamp, matching events within a fixed tolerance. Set \((i,j)\) in \(C_{train}\) when their trigger Jaccard similarity \(J(T_i,T_j)\) exceeds a preregistered threshold and selecting both would create redundant or competing exposure; the corresponding Boolean clause is \((\neg z_i \lor \neg z_j)\). Trigger overlap is only a proxy for portfolio conflict: compare return-stream similarity and order/position overlap too, then verify the selected set with a joint replay. Merely sharing a feature family is not sufficient reason to prohibit two gates; use an explicit family cap or a soft diversity penalty unless a conflict is demonstrated.

For each purged training block \(b\), calculate post-cost gate net return \(R^{net}_{m,b}\), normalized to a comparable unit (such as return per committed dollar per active hour). Let \(\hat\mu_{net,m}\) be the mean or preregistered robust location estimate across those **block-level** returns, and set \(w_m=\max(0,\operatorname{LCB}_{\alpha}(\hat\mu_{net,m}))\). Estimate the lower confidence bound using a block-aware procedure (for example, a moving/block bootstrap over training blocks), not by treating every correlated trade as an independent observation. This is a **screening objective**, not a portfolio-return identity: gate returns do not generally add when trades overlap, share capital, or change fills.

The joint replay must use one frozen deterministic capital-contention policy. A reproducible default is: process events by order/decision timestamp; at a timestamp tie, process risk-reducing exits first, then rank entry signals by descending training-only \(w_m\), then by canonical venue, pair, and gate ID. Reserve capital for accepted open orders/positions before considering the next entry; reject the rest with an explicit `capital_conflict` reason. Freeze the ordering and tie-breaks before validation and use the same policy in the reference replay, optimized evaluator, and forward paper ledger. The final selected library must pass this joint replay with actual per-pair and total capital limits. A pseudo-Boolean solver, MaxSAT, or an integer program can express the selection model; benchmark solver quality and runtime against a simple greedy/diversity baseline.

In the current system, the relevant measured scores are already available for each candidate and the tuner selects one gate. The model above is a proposed extension for selecting a library or portfolio, not a description of existing behavior.

### 6.2 Hierarchical search: individual rules, subsets, then composition

This is the safe version of “tune in sets and then all together”:

1. **Individual gate stage:** score each candidate on training folds and shortlist by stability, evidence count, and cost-adjusted training metrics—not one peak P&L.
2. **Subset stage:** group candidates by interpretable family (flow, book replenishment, spread/liquidity, response) or training-only liquidity/regime clusters. Calibrate within each group and retain candidate provenance.
3. **Global composition stage:** select or combine shortlisted families under shared-capital, overlapping-position, exposure, pair-breadth, turnover, and complexity constraints. Use MaxSAT/SMT/pseudo-Boolean constraints where appropriate, followed by a **joint portfolio replay**.
4. **Nested evaluation:** repeat all three stages independently inside each outer training window. Score only the frozen composition on that fold's untouched next window.

Partitioning is a compute strategy, not statistical protection by itself. If a subset is repeatedly changed after inspecting validation or holdout results, those results have become training data. The outer walk-forward process must include the complete hierarchy, including all MoE proposals and human choices.

SAT literature on DynamicSAT and instance-specific MaxSAT configuration concerns tuning or selecting **solver configurations** for SAT instances. It motivates conditional configuration methods, but it does not show that a SAT formulation predicts financial returns. [DynamicSAT](https://doi.org/10.4230/LIPIcs.CP.2025.34); [MaxSAT by improved instance-specific algorithm configuration](https://www.sciencedirect.com/science/article/pii/S0004370215001824).

## 7. Validation protocol

### 7.1 Time and asset splits

- Use chronological rolling-origin training, validation, and test windows.
- Purge/embargo at least the maximum feature lookback plus maximum label/holding horizon around split boundaries.
- Do not choose pairs using information from the future test window. Maintain a point-in-time universe including delistings, halts, renamed pairs, and listing changes when data permits.
- Use pair-held-out and venue-held-out tests to distinguish universal gates from pair-specific or venue-specific gates.
- Use forward paper monitoring after the candidate is frozen. Historical holdout results are not a substitute for prospective evidence.

Large searches create selection bias. If thousands or millions of gates are evaluated, report the number of candidates, failed and selected trials, and an estimate of backtest overfitting, such as Probability of Backtest Overfitting / combinatorially symmetric cross-validation where its assumptions fit the data. The PBO paper specifically warns that a conventional holdout can be unreliable after extensive strategy selection. [Bailey et al., *The Probability of Backtest Overfitting*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253).

Threshold plateaus are another robustness check: compare neighboring thresholds, windows, and feature variants across folds. A gate that is profitable only at one isolated value should be flagged as fragile. The plateau check must use training/validation data; it must not be used to repeatedly inspect and retune the locked test.

### 7.2 Baselines and ablations

Compare each candidate with:

- no-trade / cash baseline;
- buy-and-hold or a simple momentum/recovery baseline, with the same availability and cost assumptions;
- depth-only gate;
- trade-flow-only gate;
- spread/freshness-only gate;
- combined gate;
- unpruned finite-grid search as an overfitting diagnostic, selecting only on training and measuring its drop on validation;
- shuffled or time-shifted signal controls to reveal accidental alignment;
- the current tuner baseline and user-marked examples, with marks used for diagnosis rather than final test labels;
- a supervised, non-symbolic model using the same causal features and labels, as an interpretability/performance comparator;
- grammar-only candidate generation versus MoE-assisted proposal, under equal compute and data budgets.

A direct LLM/MoE “zero-shot trader” is not a meaningful required baseline unless it has a fully specified policy, deterministic timing, and the same execution simulator. The proposed MoE's role is candidate generation, not direct order placement.

Run feature ablations: remove one family at a time and measure the change in out-of-sample net metrics. This directly answers whether a new “switch” contributes information beyond existing features.

### 7.3 Reported metrics

Report per gate, pair, venue, and time block:

- signal counts, blocked counts and reasons, submitted orders, fills, partial fills, unfilled and censored positions;
- completed trades, win rate, average/median net return, gross return, fees, spread paid/captured, impact, and turnover;
- max drawdown, worst trade, tail quantiles, exposure time, and adverse/favorable excursion;
- coverage, quote age, book age, feature sample counts, reconnects, gaps, and stale-data suspensions;
- variation across folds, pairs, liquidity regimes, and execution-cost stresses;
- estimated uncertainty and multiple-testing adjustment.

Use robust medians, quantiles, and median absolute deviation alongside means and standard deviations. A gate with two wins on two trades should be labeled “too little evidence,” not a winner.

## 8. Cross-exchange portability and user customization

Separate the reusable signal semantics from venue-specific execution:

- **Shared signal layer:** normalized flow, depth, replenishment, spread pressure, and quote-response features with common definitions.
- **Venue adapter:** message parsing, timestamp/sequence integrity, book depth, tick/lot size, minimum notional, fee schedule, queue priority, and order types.
- **Pair/regime calibration:** robust baselines and optional pair-specific thresholds, with shrinkage toward a shared profile when pair evidence is sparse.
- **User controls:** permitted risk budget, maximum spread/impact, preferred confirmation speed, fee tier, and execution style. User customization should change an explicit parameter or hard constraint, and the graph should show which predicate changed.

A “portable gate” must pass tests on a venue and pair that were not used to select it. If it does not, label it pair- or venue-specific. Similar normalized features do not guarantee similar fill behavior, fees, or market impact across exchanges. Each user's execution profile must be evaluated separately; applying a maker fee or a custom risk cap does not transfer the original gate's performance claim automatically.

## 9. Preliminary evidence from the existing project

These project results motivate the protocol; they are not confirmatory:

- The current Kraken SAT search contains a finite 464-gate grid over base spread cap, slope bonus, hard spread ceiling, and log-depth threshold. Its objective is maximum summed independent fixed-ticket **training** P&L; later validation and holdout are reported separately. Entry uses depth ratio, 30-second slope, and spread. Executed trade-flow features are not part of that SAT gate.
- The separate Top 10 pattern study found the flow-plus-spread model did not improve average precision over price-and-spread alone on its later window (0.222 versus 0.225). Its selected $25 GNOT ticket lost $0.08 after modeled costs.
- A hand-mark-shaped recovery probe made +$4.55 across six completed tickets on the marked day, but zero trades on the later 11.5-hour window. The result illustrates why visually matching one graph is not enough.
- The local study documented a case where buyer-initiated prints and sampled best-queue OFI pointed in different directions, and a case where incomplete 2-second bars omitted a seller print that existed in raw prints.

Details and caveats are in [pilot evidence appendix](pilot-evidence.md). The next empirical paper should use a preregistered and point-in-time universe rather than selecting pairs from the eventual winners.

## 10. Limitations and risks

1. **Multiple testing:** expanding the search to millions of gates increases the chance of a spurious winner. Search size and selection procedure must be treated as part of the statistical experiment. MoE proposal also counts as adaptive search and must be included in the trial history.
2. **Nonstationarity:** crypto liquidity, participation, fee schedules, listings, and market regimes change. A stable result on one short sample can fail later.
3. **Data reconstruction:** sampled snapshots cannot always distinguish order adds, cancellations, and executions. Missing or delayed data can change both features and apparent signals.
4. **Execution realism:** top-of-book quotes do not prove a fill. Maker queue priority, partial fills, latency, adverse selection, fees, and market impact can erase small predictive effects.
5. **Cross-venue mismatch:** symbol names, timestamp quality, market rules, quote currencies, and data depth differ. Portability must be tested, not assumed.
6. **Label and state design:** exit choice, maximum exposure, risk invalidation, and handling of open positions affect outcome. They must be frozen or included in the candidate search with corresponding multiplicity accounting.
7. **Evidence concentration:** a gate can appear profitable because one pair or one shock dominates. Report concentration and use breadth constraints.

## 11. Proposed study phases

### Phase A — data and evaluator parity

Specify canonical event fields and gate semantics; verify exact agreement between an easy-to-audit Python reference replay and the optimized C evaluator on deterministic fixtures. Confirm next-observation timing, fees, spread, book walk, data gaps, partial fills, and restart recovery. Benchmark median and tail latency end-to-end; do not assert a sub-millisecond target until the hardware, load, and measurement path are defined and measured.

### Phase B — bounded gate library

Define and version a small predicate grammar. Generate single-feature, two-family, and three-family candidates. Estimate feature coverage and costs before widening the search. Compare grammar search with MoE-assisted candidate harvesting under equal budgets. Publish every candidate score and trial count for training and validation, not only the winner.

### Phase C — historical walk-forward

Run the frozen grammar on chronological windows and point-in-time pairs. Compare depth-only, trade-only, and combined gates. Report pair breadth, regime sensitivity, costs, and selection-bias diagnostics. Keep a final untouched period.

### Phase D — multi-venue replication

Add venue adapters and repeat the same feature definitions and gate family on another venue. Use venue-specific fills and fees, but do not silently retune on the test venue before reporting transfer results.

### Phase E — prospective paper study

Freeze a short list of gates, record all forward triggers and paper fills, and publish performance including losers, unfilled orders, gaps, and early stops. Only after the paper protocol has adequate prospective evidence should separate deployment review begin.

## 12. Proposed hypotheses and falsification criteria

The study should preregister a small set of falsifiable hypotheses rather than treating every generated pattern as a discovery:

- **H1 — incremental features:** adding event-level book additions/cancellations/replenishment to trades, spread, and depth improves forward net performance or useful trade selectivity after costs.
- **H2 — bounded compositional rules:** small Boolean interactions improve held-out net results over single-feature gates without unacceptable loss of breadth or robustness.
- **H3 — MoE proposal value:** MoE-assisted harvesting finds more distinct, stable validation candidates than grammar-only search under the same compute and candidate-evaluation budget.
- **H4 — transfer:** a shared normalized gate retains positive after-cost evidence on at least one venue/pair group held entirely out from gate selection; otherwise the result is classified as pair/venue-specific.

Falsification includes no incremental ablation gain, performance disappearing under next-observation fills or plausible cost stress, concentrated results from one pair/event, unstable neighboring parameters, or negative locked forward results. A failed hypothesis is a publishable outcome and should remain in the report.

## 13. Conclusion

The proposed MoE + SAT/MaxSAT approach is testable if the roles stay separate: the MoE may propose candidate predicates; deterministic replay measures them; SAT-family optimization enforces rule/portfolio constraints; and a frozen evaluator emits runtime decisions. Cross-venue customization is a per-venue execution and validation problem, not simply changing a fee number. SAT can enforce combinations and select configurations subject to explicit constraints. It cannot turn a large in-sample search into evidence of future profit. The scientifically important contribution would be a transparent gate-generation and evaluation pipeline that shows exactly which signals survive after costs and where they fail.

## References

1. R. Cont, A. Kukanov, and S. Stoikov. “The Price Impact of Order Book Events.” *Journal of Financial Econometrics*, 2014. [arXiv:1011.6402](https://arxiv.org/abs/1011.6402).
2. E. Silantyev. “Order flow analysis of cryptocurrency markets.” *Digital Finance*, 2019. [DOI: 10.1007/s42521-019-00007-w](https://doi.org/10.1007/s42521-019-00007-w).
3. Z. Shi, W. Jiang, X. Zhang, J. Luo, Y. Liang, Z. Chu, and Q. Xu. “DynamicSAT: Dynamic Configuration Tuning for SAT Solving.” *CP 2025*, LIPIcs 34. [DOI: 10.4230/LIPIcs.CP.2025.34](https://doi.org/10.4230/LIPIcs.CP.2025.34).
4. C. Ansótegui, J. Gabàs, Y. Malitsky, and M. Sellmann. “MaxSAT by Improved Instance-Specific Algorithm Configuration.” *Artificial Intelligence*, 235, 26–39, 2016. [DOI: 10.1016/j.artint.2015.12.006](https://doi.org/10.1016/j.artint.2015.12.006).
5. D. H. Bailey, J. M. Borwein, M. López de Prado, and Q. J. Zhu. “The Probability of Backtest Overfitting.” *Journal of Computational Finance*, 2015. [SSRN 2326253](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253).
6. “Explainable Patterns in Cryptocurrency Microstructure.” arXiv preprint. [arXiv:2602.00776](https://arxiv.org/abs/2602.00776). Treat as emerging evidence until independently replicated and publication status is confirmed.

---

**Reproducibility note:** this is a research design draft, not a complete empirical manuscript. Before submission, add the precise dataset period and licensing, venue/pair universe rules, code and configuration hashes, sample counts, all preregistered hypotheses, final evaluation tables, and a reproducibility package. Replace illustrative protocol language with results only after the specified experiments have been run.
