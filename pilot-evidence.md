# Kraken marked Top 10 pattern review

The monitor now offers a paced view of the November 28 marked tape and the latest cached Top 10. The marked study displays the user's approximate blue, yellow, and red zones separately from the detector's recorded buy, sell, and blocked markers. The graph uses recorded 10-second quote and executed-trade samples; it never sends orders.

## Flow-rule alert audit

The blue B and orange triangles come from a separate fixed flow-transition rule, not the trained classifier or actual orders. Pairing that rule's accepted buy and sell alerts at recorded ask and bid quotes, with 0.9% modeled fee/slippage on each side, yields **22 closed $25 paper round trips, 2 net winners, and -$8.69** across the ten retrospectively selected pairs. The cost calculation divides entry quantity by 1.009 and discounts exit proceeds by 0.991. These are independent tickets, not a wallet replay, and top-of-book fill depth is unverified. GNOT has two losing pairs (-$1.50 combined); both buy alerts overlap the user's approximate red sell-mark intervals. The rule reacts to a short buyer-volume pulse and then a short seller-volume pulse, so it churns near local peaks without requiring an after-cost expected move. It is rejected as a trading signal. The monitor retains its markers for diagnosis and now shows their after-cost outcomes separately from the classifier check below.

The GNOT alert audit now shows the five-minute price change at each marker. The two buys arrived after +1.42% and +0.89% five-minute rises; their paired sells arrived after -1.30% and -1.34% five-minute changes. The rule requires only three ten-second flow samples, has a loose entry trend check, and has no price-gradient gate on exit. A read-only recovery-and-gradient probe made six closed paper pairs across the marked ten, two winners, and +$4.55, largely from one GNOT rise. That probe was shaped by this marked graph. On the next 11.5 hours of archived tape for the same ten pairs it made **zero** trades, so it has no fresh evidence of profitable selection and was not promoted. The rejected flow rule made ten closed pairs, one winner, and -$3.97 on that later tape; GNOT contributed one -$0.28 pair. These windows are short and fills remain unverified.

## Chronological paper check

The numeric model was fitted on November 25 20:28 through November 27 20:28 Pacific time and scored on November 27 20:28 through November 28 20:28. It saw only current and earlier prices, buyer/seller volume, spread, and quote coverage at each decision. A positive label meant a fixed two-hour ask-to-bid exit returned at least 1% after modeled costs of 0.9% per side. Entries required spread at or below 50 basis points. The ten symbols were selected from the later Top 10, so this is a diagnostic comparison with selection bias, not a deployable universe test.

| Later-day result | Value |
| --- | ---: |
| Scorable minute decisions | 3,497 |
| Positive fixed two-hour outcomes | 14.9% |
| Combined price, flow, spread model average precision | 0.222 |
| Price and spread alone average precision | 0.225 |
| Flow and spread alone average precision | 0.226 |
| Combined model ROC AUC | 0.591 |
| Trades at the 0.50 probability threshold | 1 |
| After-cost result of that $25 GNOT ticket | **-$0.08** |

Adding the recorded buyer/seller volume did not improve this model's precision over price and spread on this later day. The single selected GNOT entry lost 0.33% after modeled costs. These are independent paper tickets; displayed top-of-book depth and actual fills were not verified, and no $1,000 wallet was replayed here.

## Human mark audit

Of 21 marked blue starts, 8 had a valid quote within five minutes with a spread at or below 50 basis points. Only 1 of those 8 had a positive fixed two-hour net return, and none cleared a 1% net target. A separate blue-to-next-red hindsight pairing produced 3 wins in 5 sequential completed pair trades and +$1.71 across independent $25 tickets. That uses red marks drawn after the outcome was visible, so it is not a predictive trading result. Of 28 scorable red marks, 9 preceded some decline over the next 30 minutes; 5 preceded a decline of at least 1% in the best bid.

Quote availability is a material blocker. On the marked day the 50 basis point entry cap plus complete one-hour history left **no** scorable SCOR decision minutes, and only 38 of 4,139 INFI candidate minutes. The monitor displays missing quotes as gaps instead of treating them as flat prices.

The review panel is for checking where the graph and numeric inputs diverge. A next model iteration should first improve quote coverage and then compare causal entries and exits on pairs selected before the test period. The present comparison does not support activating this detector for live orders.

## Gap and executed-flow follow-up

The marked GNOT chart suggested treating the size of a shock as a price gap rather than waiting a fixed number of minutes. A read-only `gap_recovery` variant keeps the original recovery and sell logic, but enters only if the quote is still at least 3% below the preceding 30-minute high. `gap_recovery_exit` also checks whether seller volume grows as the rise gives back some of its observed gain. It has no holding timeout. On the marked day both gap variants kept the 03:22:50 GNOT buy and 07:55:00 sell (+17.99% after modeled costs on one $25 ticket, about +$4.50) and rejected the two other GNOT buys. The proposed exit check confirmed the **same** sell timestamp; it did not improve peak timing. The first rejected buy later had a visible rise, so filtering it was conservative, not proof that it could never pay.

| Read-only replay | Original recovery probe | Gap recovery + seller exit |
| --- | ---: | ---: |
| Earlier 24h, same retrospectively chosen ten symbols | 4 closed, 1 win, -$1.09 | 2 closed, 0 wins, -$0.73 |
| Marked 24h | 6 closed, 2 wins, +$4.55 | 1 closed, 1 win, +$4.50 |
| Later 11.5h | 0 closed | 0 closed |

These figures add independent $25 ticket P&L across pairs. They are not a shared-wallet result. The gap threshold came from the marked GNOT example; the loss in the earlier window and no trades in the later window give no support for live promotion. Quotes are modeled at the observed ask/bid with 0.9% fee/slippage cost on each side and a 50 bp entry-spread cap. Fill depth is unverified.

The green/red tape here is **executed buyer- and seller-initiated USD volume**, not resting buy/sell orders. The source archive has 2-second aggregate bars, while the chart research cache compressed them to 10-second bins. That can blur an event sequence such as red–green–green. A second read-only probe represented the last four active bins, USD size, volume acceleration, inter-event gaps, quote response, and spread. It entered at the next valid ask, trained a simple logistic classifier on the preceding 24h, and graded later fixed 30-minute and 120-minute bid exits after the same modeled costs. The fixed horizons are for evaluation; they are not an exit policy.

For the 30-minute outcome, the flow-plus-spread model's highest-scoring decile averaged **-2.16% net** on the marked day and **-0.68% net** on the later 11.5h. For the 120-minute outcome, it averaged **-0.90%** and **-1.44%**. The price-plus-spread and combined models also had negative top-decile mean returns in both windows. The global high-score group was dominated by NIGHT/USD, which is why the probe also reports top-decile results *within each pair*; those remained negative. Candidate events and outcomes overlap, so these are diagnostic ranking results rather than independent trade counts. They do not show a profitable order-flow strategy.

The companion Sabrina Console workspace contains the research code (`kraken_gradient_flow_research.py`, `kraken_flow_sequence_research.py`) and machine-readable flow result files (`Top10-2026-11-28-flow-sequence-evaluation.json`, `Top10-2026-11-28-flow-sequence-120m.json`); those files are not bundled in this paper-only repository. To study unfilled order placement and cancellations, the archive needs raw timestamped order-book updates; executed-volume bars and 2-second book snapshots do not preserve every update.

### Live multi-resolution input

The recorder already subscribes to Kraken WebSocket trade, ticker, and book channels. Its one-second publication carries individual trade prints and native 2-second buyer/seller USD bars. `sabrina_console_desktop/tools/kraken_live_flow_window.py` now reads those publications in as-received order. It retains four hours of raw prints and deduplicated native bars, lets a caller request any trailing window or aligned bins (for example 2, 10, 30, 120, and 600 seconds), and returns the individual green/red print sequence. **The prints are the source of flow volume and bins; the bars are a separate coverage check.** It keeps quote changes, spread, and book imbalance alongside the flow. It clears history on recorder restart, reconnect, subscription error, or a long publication gap. `follow_top25` validates and tracks the rotating canonical Top 25 without retaining all 585+ USD pairs. This is a read-only feature adapter; the fixed-shape trained decision model has not yet been retrained to use it.

The command-line reader can stream JSON profiles from the live public frames for one pair (`--pair EVAAUSD`) or the rotating list (`--top25-ranking <canonical latest.json>`), with caller-selected `--windows 2,10,120,600` and `--watch`. A cold start exposes its short observed history through each window's bar coverage and oldest-bar age; it does not fabricate four hours of live context.

### Executions against the standing order pool

The adapter now also validates the recorder's checksum-approved ten-level bid/ask snapshots and reports best-queue sizes, top-ten USD depth, microprice bias, and changes in visible bid and ask depth. Its `sampled_l1_ofi_usd` applies the [best-queue order-flow imbalance definition from Cont, Kukanov, and Stoikov](https://arxiv.org/pdf/1011.6402) to consecutive valid snapshots, then converts the base-asset quantity to USD at the current midpoint. A snapshot transition can reflect executions, new limit orders, and cancellations together; this is a sampled proxy, **not** message-by-message OFI or a decomposition of who canceled an order. The live feature stream keeps raw executed-trade flow and book changes separate so a model can learn their joint behavior.

At November 29 08:53:17 PT, a read-only EVAA/USD feed sample had about $642 buyer-initiated and $509 eller-initiated prints over the previous two minutes, while sampled best-queue OFI across 31 valid snapshot changes was about **-$3,102**. The visible ten-level pool was about $14,077 on bids and $12,208 on asks, and the spread was 88.1 bp. This shows that recent executed buying and changes in the standing book can point in different directions. It is one observation, not a predictive result, and the spread exceeded the existing 50 bp paper entry cap.

A read-only Ego run on current Top 25 EVAA/USD at November 29 08:41:46 PT exposed an actual input mismatch: during the preceding 120 seconds, individual as-received prints summed to about **$1,621 buying and $630 selling**, while the available 2-second bars summed to **$1,573 buying and $0 selling**. Bar coverage was only 67%; relying on the bars alone would hide that seller print. The observed spread was 93.7 bp, above the existing 50 bp entry cap. That snapshot is a feed check, not a trade. A separate marked-day GNOT diagnostic produced different candidate counts and rankings at native 2-second resolution than at compressed 10-second resolution; neither 30-minute candidate group had positive mean after-cost returns. The candidate timestamps differ, so this is evidence that aggregation changes the inputs, not proof that 2-second trading is better.

Detailed machine-readable results: `Top10-2026-11-28-pattern-evaluation.json` and `Top10-2026-11-28-mark-audit.json` in this directory.


> Code paths mentioned in this pilot memo refer to the companion Sabrina Console workspace; source code is not included in this paper repository.
