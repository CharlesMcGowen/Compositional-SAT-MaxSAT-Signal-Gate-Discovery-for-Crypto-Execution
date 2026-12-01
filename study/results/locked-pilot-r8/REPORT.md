# Grammar vs. MoE-assisted gate search: pilot results

**Generated:** 2026-12-01T17:06:23.619348+00:00  
**Data license note:** any Binance Vision-derived tables or conclusions in this report are under CC BY-NC-SA 4.0 with Binance attribution; this does not relicense unrelated repository material.  
**Study:** `grammar-vs-moe-crypto-microstructure-v1` · protocol `d3085818d0bb7c34f0c66824adf7246a76a0da6ef8b9c8cc8ff720ab0045072c` · runner `67d002c35ce307e9d2e0f0adc67c5b70cd408772a80eb8d7bbbb75ad4576b274`  
**Report renderer SHA-256:** `9e674f8431947189619c02bd2decb77049bc399c3a789d55c3cf8224b5e4a590`
**Feature cache SHA-256:** `af9f29dddc00b8de011019752d32ade0bf27ef3564051d9c6aa689b00046e734`
**Gate freeze:** `09b95e1b7aae6a8a01571818ae25b437ee713e89c7bf5b217e1ceb3bf959bb9c` · frozen 2026-12-01T17:06:23.668251+00:00 · locked test opened 2026-12-01T17:06:24.247054+00:00  
**Runtime / runner peak RAM:** 2765.9 seconds / 1013.0 MB · Python 3.12.3 · NumPy 1.26.4  

## Scope and design

- Kraken archive cadence: 2 s; time split: train 2026-11-22 04:00 UTC–2026-11-24 22:00 UTC, validation 2026-11-24 22:00 UTC–2026-11-25 20:00 UTC, locked test 2026-11-25 20:00 UTC–2026-11-26 18:00 UTC.
- Pair split: 20 training pairs and 5 hash-held-out pairs (ETCUSD, ETHUSD, SHIBUSD, ATOMUSD, XDGUSD).
- Search grid: 16000 configurations; candidate budget 64 per method; 16 shared warm-up gates. Grammar evaluated 17 unique candidates; MoE evaluated 17 unique candidates (1 valid new proposals, 0 invalid/out-of-grid, 0 duplicates).
- Both searches use the same frozen finite gate grid. Selection uses training-only eligibility and validation block return; test outcomes are evaluated after selection.
- This is a 17-candidate comparison, not an exhaustive 16,000-gate evaluation or SAT/MaxSAT solve.
- Gate-pair replays per method: 340 training, 340 validation; locked independent pair replays 150 across fill and execution scenarios, plus 6 shared-cash portfolio runs.

### Source and model versions

| Source file | SHA-256 | UTC interval | Rows |
|---|---|---|---:|
| second_bins_2s.npz | `5c4b67bc1cbbb496e15163e1aa9b4389f49206be69c14dcdf275dedf8b5bbfde` | 2026-11-22 04:00 UTC–2026-11-23 18:00 UTC | 68400 |
| second_bins_2s_2026-11-23T18_to_26T18.npz | `e959d8a2175a181310fc2139d2a091c407cd1a328f66f992e21baa4f0e8b9779` | 2026-11-23 18:00 UTC–2026-11-26 18:00 UTC | 129600 |

MoE model `gpt-oss:20b` · digest `f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe` · Ollama 0.30.10 · temperature 0 · seed 20261130 · proposal attempts 4 · accepted unique proposals 1 · malformed responses 3 · invalid proposals 0 · duplicates 0 · prompt/generated tokens 11884/504 · generation wall 2474.9 s.
Candidate scoring runtime: `{"candidate_scoring": {"grammar_train": 37.45450817106757, "grammar_validation": 17.094703776063398, "moe_train": 32.605787218082696, "moe_validation": 15.891820864751935}, "locked_test_and_portfolio": 22.35017742495984, "moe_candidate_generation_model_reported": 2474.9011785570765, "moe_candidate_generation_wall": 2475.57533307001, "shared_warmup_training_scores": 35.83295888698194}`.

## Selected gates

| Method | Status | Gate ID | Gate |
|---|---|---|---|
| grammar | diagnostic_fallback_no_train_gate_met_eligibility | `e65d4058c9ea` | `{"depth_threshold": null, "entry_slope_threshold": 0.08, "exit_feature": "flow30", "exit_threshold": -0.5, "flow_threshold": 0.2, "flow_window_s": 10, "spread_cap_bps": 60}` |
| moe | diagnostic_fallback_no_train_gate_met_eligibility | `e65d4058c9ea` | `{"depth_threshold": null, "entry_slope_threshold": 0.08, "exit_feature": "flow30", "exit_threshold": -0.5, "flow_threshold": 0.2, "flow_window_s": 10, "spread_cap_bps": 60}` |

### Selected-gate validation outcomes

No gate met the training eligibility rule; the displayed selection is a diagnostic fallback only. These validation values are not evidence of an eligible gate or test results.

| Method | Trades | Pairs | Net USD | Net / filled | Spread cost | Fees | Mean 6h block | LCB90 | 90% block CI | Realized DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| grammar | 812 | 20 | $-2,592.52 | -1.22% | $+91.58 | $+2,556.24 | -1.21% | -1.23% | [-1.23%, -1.19%] | $+2,592.52 |
| moe | 812 | 20 | $-2,592.52 | -1.22% | $+91.58 | $+2,556.24 | -1.21% | -1.23% | [-1.23%, -1.19%] | $+2,592.52 |

## Locked-test independent paper replays

These rows replay the selected gate independently across the named cohort; their P&L is not a shared-wallet total.

| Method | Cohort | Assumed fill | Mode | Trades | Wins | Win rate | Net USD | Net / filled | Spread cost | Fees | 90% block CI | Realized DD | Censored | Unfilled | Active 6h blocks |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| grammar | known_pairs_time_test | 25.0% | taker | 307 | 0 | +0.00% | $-529.17 | -1.20% | $+13.80 | $+528.56 | [-1.22%, -1.18%] | $+529.17 | 43 | 11271 | 4/4 |
| grammar | known_pairs_time_test | 25.0% | maker | 301 | 12 | +3.99% | $-244.78 | -0.54% | $-19.76 | $+272.09 | [-0.56%, -0.52%] | $+244.78 | 42 | 11273 | 4/4 |
| grammar | known_pairs_time_test | 55.0% | taker | 769 | 0 | +0.00% | $-2,647.94 | -1.25% | $+72.94 | $+2,542.41 | [-1.26%, -1.23%] | $+2,647.94 | 41 | 11319 | 4/4 |
| grammar | known_pairs_time_test | 55.0% | maker | 761 | 12 | +1.58% | $-1,237.24 | -0.56% | $-87.05 | $+1,327.47 | [-0.57%, -0.55%] | $+1,237.24 | 39 | 11334 | 4/4 |
| grammar | known_pairs_time_test | 100.0% | taker | 4768 | 4 | +0.08% | $-27,231.93 | -1.23% | $+760.84 | $+26,492.95 | [-1.24%, -1.23%] | $+27,231.93 | 26 | 5167 | 4/4 |
| grammar | known_pairs_time_test | 100.0% | maker | 4862 | 47 | +0.97% | $-13,612.50 | -0.56% | $-827.42 | $+14,608.81 | [-0.56%, -0.55%] | $+13,612.50 | 27 | 4917 | 4/4 |
| grammar | heldout_pairs_time_test | 25.0% | taker | 65 | 0 | +0.00% | $-123.48 | -1.24% | $+3.02 | $+119.19 | [-1.26%, -1.21%] | $+123.48 | 11 | 2433 | 4/4 |
| grammar | heldout_pairs_time_test | 25.0% | maker | 62 | 2 | +3.23% | $-61.20 | -0.56% | $-5.05 | $+65.84 | [-0.57%, -0.55%] | $+61.20 | 12 | 2436 | 4/4 |
| grammar | heldout_pairs_time_test | 55.0% | taker | 161 | 0 | +0.00% | $-687.05 | -1.23% | $+17.55 | $+672.39 | [-1.24%, -1.19%] | $+687.05 | 10 | 2451 | 4/4 |
| grammar | heldout_pairs_time_test | 55.0% | maker | 164 | 3 | +1.83% | $-303.39 | -0.58% | $-19.05 | $+315.05 | [-0.59%, -0.56%] | $+303.39 | 11 | 2451 | 4/4 |
| grammar | heldout_pairs_time_test | 100.0% | taker | 1186 | 0 | +0.00% | $-9,029.86 | -1.21% | $+136.85 | $+8,926.67 | [-1.22%, -1.21%] | $+9,029.86 | 8 | 743 | 4/4 |
| grammar | heldout_pairs_time_test | 100.0% | maker | 1292 | 9 | +0.70% | $-4,529.70 | -0.58% | $-144.30 | $+4,699.37 | [-0.58%, -0.57%] | $+4,529.70 | 8 | 629 | 4/4 |
| moe | known_pairs_time_test | 25.0% | taker | 307 | 0 | +0.00% | $-529.17 | -1.20% | $+13.80 | $+528.56 | [-1.22%, -1.18%] | $+529.17 | 43 | 11271 | 4/4 |
| moe | known_pairs_time_test | 25.0% | maker | 301 | 12 | +3.99% | $-244.78 | -0.54% | $-19.76 | $+272.09 | [-0.56%, -0.52%] | $+244.78 | 42 | 11273 | 4/4 |
| moe | known_pairs_time_test | 55.0% | taker | 769 | 0 | +0.00% | $-2,647.94 | -1.25% | $+72.94 | $+2,542.41 | [-1.26%, -1.23%] | $+2,647.94 | 41 | 11319 | 4/4 |
| moe | known_pairs_time_test | 55.0% | maker | 761 | 12 | +1.58% | $-1,237.24 | -0.56% | $-87.05 | $+1,327.47 | [-0.57%, -0.55%] | $+1,237.24 | 39 | 11334 | 4/4 |
| moe | known_pairs_time_test | 100.0% | taker | 4768 | 4 | +0.08% | $-27,231.93 | -1.23% | $+760.84 | $+26,492.95 | [-1.24%, -1.23%] | $+27,231.93 | 26 | 5167 | 4/4 |
| moe | known_pairs_time_test | 100.0% | maker | 4862 | 47 | +0.97% | $-13,612.50 | -0.56% | $-827.42 | $+14,608.81 | [-0.56%, -0.55%] | $+13,612.50 | 27 | 4917 | 4/4 |
| moe | heldout_pairs_time_test | 25.0% | taker | 65 | 0 | +0.00% | $-123.48 | -1.24% | $+3.02 | $+119.19 | [-1.26%, -1.21%] | $+123.48 | 11 | 2433 | 4/4 |
| moe | heldout_pairs_time_test | 25.0% | maker | 62 | 2 | +3.23% | $-61.20 | -0.56% | $-5.05 | $+65.84 | [-0.57%, -0.55%] | $+61.20 | 12 | 2436 | 4/4 |
| moe | heldout_pairs_time_test | 55.0% | taker | 161 | 0 | +0.00% | $-687.05 | -1.23% | $+17.55 | $+672.39 | [-1.24%, -1.19%] | $+687.05 | 10 | 2451 | 4/4 |
| moe | heldout_pairs_time_test | 55.0% | maker | 164 | 3 | +1.83% | $-303.39 | -0.58% | $-19.05 | $+315.05 | [-0.59%, -0.56%] | $+303.39 | 11 | 2451 | 4/4 |
| moe | heldout_pairs_time_test | 100.0% | taker | 1186 | 0 | +0.00% | $-9,029.86 | -1.21% | $+136.85 | $+8,926.67 | [-1.22%, -1.21%] | $+9,029.86 | 8 | 743 | 4/4 |
| moe | heldout_pairs_time_test | 100.0% | maker | 1292 | 9 | +0.70% | $-4,529.70 | -0.58% | $-144.30 | $+4,699.37 | [-0.58%, -0.57%] | $+4,529.70 | 8 | 629 | 4/4 |

## Shared-cash portfolio replay

One $1,000 cash balance, two slots, $750 requested size, no leverage; deterministic simultaneous-entry priority. This table reports each method separately, not additive profits across methods.

| Method | Fill | Mode | Realized net | Spread cost | Fees | Marked unrealized | End equity change | Max drawdown | Closed | Censored open | Rejected | Partial fills | Unfilled |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| grammar | 25.0% | taker | $-73.03 | $+1.99 | $+72.14 | $-0.54 | $-73.87 | $-73.90 | 36 | 0 | 29289 | 1286 | 1286 |
| grammar | 25.0% | maker | $-9.09 | $-0.97 | $+13.19 | $-0.18 | $-9.36 | $-9.48 | 11 | 2 | 30819 | 434 | 434 |
| grammar | 55.0% | taker | $-114.24 | $+2.65 | $+121.96 | $+0.02 | $-114.39 | $-115.13 | 28 | 2 | 29836 | 430 | 430 |
| grammar | 55.0% | maker | $-183.07 | $-7.51 | $+188.17 | $-0.00 | $-183.68 | $-184.77 | 98 | 0 | 28790 | 1441 | 1441 |
| grammar | 100.0% | taker | $-253.64 | $+5.30 | $+263.43 | $+0.00 | $-253.64 | $-253.64 | 40 | 0 | 32971 | 42 | 42 |
| grammar | 100.0% | maker | $-250.25 | $-14.91 | $+289.88 | $+0.00 | $-250.25 | $-253.95 | 88 | 0 | 32574 | 77 | 77 |
| moe | 25.0% | taker | $-73.03 | $+1.99 | $+72.14 | $-0.54 | $-73.87 | $-73.90 | 36 | 0 | 29289 | 1286 | 1286 |
| moe | 25.0% | maker | $-9.09 | $-0.97 | $+13.19 | $-0.18 | $-9.36 | $-9.48 | 11 | 2 | 30819 | 434 | 434 |
| moe | 55.0% | taker | $-114.24 | $+2.65 | $+121.96 | $+0.02 | $-114.39 | $-115.13 | 28 | 2 | 29836 | 430 | 430 |
| moe | 55.0% | maker | $-183.07 | $-7.51 | $+188.17 | $-0.00 | $-183.68 | $-184.77 | 98 | 0 | 28790 | 1441 | 1441 |
| moe | 100.0% | taker | $-253.64 | $+5.30 | $+263.43 | $+0.00 | $-253.64 | $-253.64 | 40 | 0 | 32971 | 42 | 42 |
| moe | 100.0% | maker | $-250.25 | $-14.91 | $+289.88 | $+0.00 | $-250.25 | $-253.95 | 88 | 0 | 32574 | 77 | 77 |

## Pair outcomes at 55% assumed fill, taker

Per-pair independent results are shown for breadth diagnostics; they do not share capital.

| Method | Cohort | Pair | Trades | Wins | Net USD | Censored |
|---|---|---|---:|---:|---:|---:|
| grammar | known_pairs_time_test | AAVEUSD | 25 | 0 | $-80.29 | 3 |
| grammar | known_pairs_time_test | ADAUSD | 57 | 0 | $-96.69 | 3 |
| grammar | known_pairs_time_test | ARBUSD | 13 | 0 | $-62.85 | 2 |
| grammar | known_pairs_time_test | AVAXUSD | 23 | 0 | $-106.17 | 2 |
| grammar | known_pairs_time_test | BCHUSD | 26 | 0 | $-57.69 | 1 |
| grammar | known_pairs_time_test | DOTUSD | 45 | 0 | $-107.16 | 2 |
| grammar | known_pairs_time_test | FILUSD | 6 | 0 | $-34.92 | 2 |
| grammar | known_pairs_time_test | INJUSD | 37 | 0 | $-90.10 | 2 |
| grammar | known_pairs_time_test | LINKUSD | 48 | 0 | $-172.16 | 1 |
| grammar | known_pairs_time_test | LTCUSD | 49 | 0 | $-204.64 | 3 |
| grammar | known_pairs_time_test | NEARUSD | 64 | 0 | $-187.68 | 2 |
| grammar | known_pairs_time_test | OPUSD | 4 | 0 | $-25.43 | 2 |
| grammar | known_pairs_time_test | SOLUSD | 65 | 0 | $-288.45 | 1 |
| grammar | known_pairs_time_test | SUIUSD | 33 | 0 | $-163.08 | 3 |
| grammar | known_pairs_time_test | TONUSD | 16 | 0 | $-69.42 | 1 |
| grammar | known_pairs_time_test | TRXUSD | 35 | 0 | $-156.98 | 4 |
| grammar | known_pairs_time_test | UNIUSD | 34 | 0 | $-70.15 | 2 |
| grammar | known_pairs_time_test | WIFUSD | 24 | 0 | $-72.64 | 2 |
| grammar | known_pairs_time_test | XBTUSD | 94 | 0 | $-356.00 | 2 |
| grammar | known_pairs_time_test | XRPUSD | 71 | 0 | $-245.42 | 1 |
| grammar | heldout_pairs_time_test | ETCUSD | 11 | 0 | $-33.74 | 3 |
| grammar | heldout_pairs_time_test | ETHUSD | 70 | 0 | $-316.47 | 1 |
| grammar | heldout_pairs_time_test | SHIBUSD | 12 | 0 | $-60.23 | 2 |
| grammar | heldout_pairs_time_test | ATOMUSD | 21 | 0 | $-85.68 | 1 |
| grammar | heldout_pairs_time_test | XDGUSD | 47 | 0 | $-190.94 | 3 |
| moe | known_pairs_time_test | AAVEUSD | 25 | 0 | $-80.29 | 3 |
| moe | known_pairs_time_test | ADAUSD | 57 | 0 | $-96.69 | 3 |
| moe | known_pairs_time_test | ARBUSD | 13 | 0 | $-62.85 | 2 |
| moe | known_pairs_time_test | AVAXUSD | 23 | 0 | $-106.17 | 2 |
| moe | known_pairs_time_test | BCHUSD | 26 | 0 | $-57.69 | 1 |
| moe | known_pairs_time_test | DOTUSD | 45 | 0 | $-107.16 | 2 |
| moe | known_pairs_time_test | FILUSD | 6 | 0 | $-34.92 | 2 |
| moe | known_pairs_time_test | INJUSD | 37 | 0 | $-90.10 | 2 |
| moe | known_pairs_time_test | LINKUSD | 48 | 0 | $-172.16 | 1 |
| moe | known_pairs_time_test | LTCUSD | 49 | 0 | $-204.64 | 3 |
| moe | known_pairs_time_test | NEARUSD | 64 | 0 | $-187.68 | 2 |
| moe | known_pairs_time_test | OPUSD | 4 | 0 | $-25.43 | 2 |
| moe | known_pairs_time_test | SOLUSD | 65 | 0 | $-288.45 | 1 |
| moe | known_pairs_time_test | SUIUSD | 33 | 0 | $-163.08 | 3 |
| moe | known_pairs_time_test | TONUSD | 16 | 0 | $-69.42 | 1 |
| moe | known_pairs_time_test | TRXUSD | 35 | 0 | $-156.98 | 4 |
| moe | known_pairs_time_test | UNIUSD | 34 | 0 | $-70.15 | 2 |
| moe | known_pairs_time_test | WIFUSD | 24 | 0 | $-72.64 | 2 |
| moe | known_pairs_time_test | XBTUSD | 94 | 0 | $-356.00 | 2 |
| moe | known_pairs_time_test | XRPUSD | 71 | 0 | $-245.42 | 1 |
| moe | heldout_pairs_time_test | ETCUSD | 11 | 0 | $-33.74 | 3 |
| moe | heldout_pairs_time_test | ETHUSD | 70 | 0 | $-316.47 | 1 |
| moe | heldout_pairs_time_test | SHIBUSD | 12 | 0 | $-60.23 | 2 |
| moe | heldout_pairs_time_test | ATOMUSD | 21 | 0 | $-85.68 | 1 |
| moe | heldout_pairs_time_test | XDGUSD | 47 | 0 | $-190.94 | 3 |

## Method comparison and additional venue

| Test cohort | Paired 6h blocks | Mean grammar minus MoE | 90% bootstrap CI |
|---|---:|---:|---|
| Known pairs, time test | 4 | +0.00% | [+0.00%, +0.00%] |
| Held-out pairs and time test | 4 | +0.00% | [+0.00%, +0.00%] |

These block intervals are based on very few test blocks and have low precision.

The Binance USD-M result is a threshold-transfer diagnostic, not a replay with executable quotes. It uses aggregate trades and 30-second percent-band depth; the Kraken spread-cap condition is unavailable, so it is not the exact gate. Fills, queue position, fees, latency and net P&L are not measured.

### Binance data coverage

| Pair | Trade prints | Depth snapshots | Expected | Coverage |
|---|---:|---:|---:|---:|
| ETCUSD | 23540 | 2640 | 2640 | +100.00% |
| ETHUSD | 961278 | 2640 | 2640 | +100.00% |
| SHIBUSD | 0 | 0 | 2640 | +0.00% |
| ATOMUSD | 33225 | 2640 | 2640 | +100.00% |
| XDGUSD | 81138 | 2640 | 2640 | +100.00% |

### Partial-condition transfer (gross print-price response only)

| Method | Gate evidence status | Closed responses | Mean gross | Median gross | Win fraction before costs |
|---|---|---:|---:|---:|---:|
| grammar | diagnostic_fallback_no_train_gate_met_eligibility | 42 | +0.00% | -0.02% | +35.71% |
| moe | diagnostic_fallback_no_train_gate_met_eligibility | 42 | +0.00% | -0.02% | +35.71% |

## Reproduction and evidence limits

- Taker scenario charges +0.60% per side. Maker uses +0.30% per side and is an optimistic queue-unverified proxy.
- Spread cost is the observed top-of-book execution price versus midpoint, excluding fees; net = gross mid edge minus spread cost and fees. No deeper-book impact is estimated.
- Fill assumption: assumed fraction of each submitted order filled; entry request is $750 and exit request is remaining inventory; fill is capped by observed L1 notional at the first subsequent fresh sample within 4 seconds and the balance is unfilled. Sensitivity only, not an observed fill rate or profit share.
- Freshness: last_ts age to 2-second bin end; last_quote_received was empty, so this is a sampled-event freshness proxy, not verified quote receive age. Maximum assumed sample-to-fill delay: 4 s. This is not measured end-to-end latency.
- Archive is sampled L1, not lossless L2; no deeper book walk, tick-size validation, queue position, actual exchange fills, sequence-gap log, reconnect/resync history, or receiver timestamp is available.
- Python gate/replay engine; parity with an existing production C gate evaluator has not been established.
- Only 22 hours of final time test and five Kraken pair holdouts; block intervals are few, so confidence intervals are weak. Gates with fewer than 20 completed test trades are early evidence only.
- Historical results do not establish live or forward profitability. No live WebSocket paper-forward period was collected.
- Trade-level test ledger is `locked-test-trades.jsonl` and should remain private unless data rights permit release.
- The accompanying compact trade-outcomes CSV contains one row per completed test trade but omits event timestamps and execution prices; it is an assumed paper-fill result, not a record of actual orders or fills.

### Data licensing

Binance Vision terms designate these archives CC BY-NC-SA 4.0, limit use to non-commercial research, and prohibit live proprietary execution, automated commercial order generation and compensated signal distribution without a separate license. Any distributed derivative must retain attribution and the same license. [Official Binance terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md).
Kraken recorder data remain private. Kraken states prior permission is required for certain non-personal commercial public-endpoint uses. [Kraken API notices](https://docs-legacy.kraken.com/api/docs/guides/global-intro/).

## Raw artifacts

The result JSON, trade-level JSONL, Binance transfer JSON, source archives, model weights, feature cache, and benchmark logs are kept outside the public repository unless their terms allow publication.
