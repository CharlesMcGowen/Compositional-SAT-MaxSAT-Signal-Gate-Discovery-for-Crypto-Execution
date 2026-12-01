# Held-out grammar vs. MoE study

This study compares two ways to propose interpretable Boolean signal gates:

- Grammar search: 16 shared warm-up gates plus a seeded sample from a fixed finite threshold grid.
- MoE-assisted search: the same 16 warm-up gates, then proposals from local gpt-oss:20b using only the training feature summary and warm-up training outcomes. Out-of-grid proposals are rejected.

Both methods use the same 16,000-gate grid and candidate budget (64 by default). This is a sampled grammar-vs-model comparison, not SAT/MaxSAT solving or an exhaustive 16,000-gate replay. The run records valid, invalid, duplicate, proposed, and scored counts.

The selection rule is frozen in protocol.json. The model never sees validation or test observations. Gates are selected on validation; the locked test runs only after selection. The five pair holdouts are selected by a predeclared SHA-256 rule. [OpenAI describes gpt-oss-20b as a mixture-of-experts model](https://openai.com/index/introducing-gpt-oss/) with 20.9B total and 3.6B active parameters per token; the run records the local model digest and Ollama version.

The MoE proposer asks for one plain-JSON gate per request using Ollama's `think=low` setting. Each request contains only the training feature summary and warm-up training outcomes, names the allowed discrete values, includes earlier proposals to reduce repeats, and varies the recorded deterministic seed. It lists required field names without showing a concrete example/default gate. The response is parsed and validated locally; malformed, incomplete, invalid, and out-of-grid gates are rejected. Retries stop after three consecutive JSON parse failures or three consecutive valid responses that add no unique gate. The model output ceiling is 128 tokens, and each request has a 900-second timeout. The run may still fall short of 64 unique candidates; the report must show that shortfall, and the grammar candidate count is reduced to match. This finite candidate budget is an experiment setting, not an exhaustive search.

R7 was retained as an aborted diagnostic: the first two valid proposals had the same response hash as each other and as the synthetic smoke gate, before validation or locked-test access. Protocol v2.4 removes the concrete placeholder from the prompt and bounds repeated no-new-gate attempts. See `diagnostics/aborted-r7.json`; R7 is not included in study results.

## Locked pilot result: R8

- [Full report](results/locked-pilot-r8/REPORT.md)
- [Compact completed-trade outcomes](results/locked-pilot-r8/REPORT.trade-outcomes.csv)
- [Binance transfer diagnostic data](results/locked-pilot-r8/binance-transfer.json)
- [Data and license notice](results/locked-pilot-r8/DATA_NOTICE.md)

R8 completed the predeclared 20-pair training/validation and 25-pair locked test, but the MoE generated only one valid new gate in four attempts; three responses were malformed or truncated at the output limit. Both methods selected the same diagnostic fallback gate, and neither method produced a training-eligible gate. The shared-cash replay was negative at every assumed fill level. The Binance transfer check had no historical BBO, fees, latency, queue, or executable fills, so it is a gross-response diagnostic only. These results do not support live deployment or a claim of profitability.

Entry gates combine signed trade flow, spread, optional resting-depth imbalance, and an optional positive trailing 30-second log-depth slope. The slope condition is a first-class grammar/MoE parameter so the search can represent buy pressure that is accompanied by recovering bid-versus-ask depth.

Flow is eligible only when all sampled bins in its 10- or 30-second window contain finite trade fields. The 30-second trade-rate and robust volatility logs include their usable observation counts. Rolling volatility MAD is left missing when fewer than 12 of 15 returns are available, rather than warning on an all-missing gap window.

## Reproduction

The Kraken recorder archives remain on Ego and are not distributed in this repository. Install Python 3 and NumPy, install Ollama, and pull gpt-oss:20b. Then run:

    python3 precompute_features.py --npz /path/to/second_bins_2s.npz /path/to/second_bins_2s_2026-11-23T18_to_26T18.npz --out /path/to/private/features_v3.npz
    python3 run_study.py --feature-cache /path/to/private/features_v3.npz --out /path/to/private/results --model gpt-oss:20b --ollama http://127.0.0.1:11435 --fill-percentages 25 55 100
    python3 render_report.py --results /path/to/private/results/results.json --binance /path/to/private/binance-transfer.json --out REPORT.md

Use `--fill-percentages 25 55 100` to override the default execution sensitivity cases. For example, `--fill-percentages 40 70` runs the same frozen gates with 40% and 70% assumed fill on each submitted order; it does not retune or select gates on the locked test.

MoE generation uses the 900-second per-request timeout declared in `protocol.json`; the runner records the effective timeout in `results.json`. `--model-timeout-seconds N` can override it for a rerun and must be reported as a protocol deviation.

Outputs:

- results.json: source hashes, protocol and runner hashes, candidate counts, settings, train/validation results, selected gates, held-out results by fill scenario and venue cohort, and shared-cash portfolio replays.
- frozen-gates.json: timestamped, fsynced candidate-set hashes and validation-selected gates saved immediately before the locked-test replay; results.json records its hash and the test-open time.
- locked-test-trades.jsonl: trade-level paper outcomes.
- REPORT.trade-outcomes.csv: one row per completed test trade with gate, pair, fill scenario, fees, net result, and holding time; exact event timestamps and fill prices are omitted.
- protocol.json: frozen split, pair universe, search space, fees, fill assumptions, portfolio and statistics.
- runtime_smokes_2026-12-01.json: synthetic-only Ollama output-format checks that determined the proposer request mode; it contains no market data or performance evidence.
- render_report.py: creates a methods/results summary and compact trade outcomes while keeping the full event ledger separate.

Raw market data and model weights are never copied into this repository.

## What the fill control means

`--fill-percentages 25 55 100` is an execution sensitivity control. The submitted entry order remains $750, and an exit signal requests the remaining position. Each scenario assumes that the stated percentage of each order fills, further capped by the first subsequent fresh sample's best-quote notional depth, up to four seconds after the signal; the unfilled amount and partial-fill count are recorded. A 25% setting therefore means a $750 buy request may fill up to $187.50 before the depth cap, while an exit can leave inventory open after a partial fill. It does not mean the AI receives a share of profits. It is not an observed fill rate or a guarantee. The Kraken archive has sampled L1 only, so it cannot estimate a book walk or queue position.

The taker replay crosses the observed spread and charges 0.60% per side. The maker replay assumes a best-bid buy and best-ask sell at 0.30% per side. Since historical queue position and passive fills are absent, maker numbers are a queue-unverified estimate and can be optimistic.

The report separates signed top-of-book spread cost from fees: spread cost is the execution price versus midpoint, excluding fees. A maker estimate can show spread capture as a negative cost. It does not estimate deeper-book market impact.

Shared-cash portfolio results report realized P&L, remaining marked inventory, unrealized P&L, and end equity separately. Inventory is marked at the observed bid with a taker-fee liquidation haircut. If an open position has no fresh end mark, ending equity and net equity change are reported as unknown rather than treating the position as either a win or a loss.

## Evidence boundaries

The source recorder contains 2-second samples for 628 USD pairs over the available history; this experiment intentionally uses a predeclared 25-pair subset over 110 hours. It is not a lossless quote/trade event stream. `last_quote_received` and `last_sample_at` are empty; the runner uses `last_ts` relative to the bin end as a sampled-event freshness proxy and records `recv_ts` as unavailable. It records trailing 30-second trade arrival rate and a robust rolling MAD of midpoint returns as volatility context. Spread ticks, full depth walking, observed end-to-end latency, sequence gaps, and reconnect/resync events are not in these files. Open or data-gap positions are censored.

The Binance cross-venue downloader targets the five preregistered pair holdouts for the same test interval from public USD-M futures aggTrades and 30-second bookDepth archives. The archived sample has checksum-verified files for four pairs; SHIBUSDT's four daily files return 404. These give executed trade direction and percent-band depth, but no historical BBO, spread, queue, or executable fill. Cross-venue findings therefore cannot be described as net paper-trading P&L. Raw Binance files stay outside the repository under the source terms; only properly attributed non-commercial aggregate results may be published.

The Binance Vision terms currently state CC BY-NC-SA 4.0 and restrict use to non-commercial research; redistribution of derivatives must retain that license, and the data cannot be used for live proprietary trading or commercial signal generation. See the [official terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md). Kraken archive data are locally recorded and are not copied into this repository. Kraken's API guide says prior permission is required for certain non-personal commercial uses of public endpoint data; keep raw quotes and timestamps private unless the applicable data rights are confirmed. See [Kraken API notices](https://docs-legacy.kraken.com/api/docs/guides/global-intro/).

This is a research pilot. The replay uses the Python evaluator in this directory; parity against the application’s C evaluator has not been established. A gate with fewer than 20 completed test trades is labeled early evidence. Even a positive held-out replay would not validate a live trading system.
