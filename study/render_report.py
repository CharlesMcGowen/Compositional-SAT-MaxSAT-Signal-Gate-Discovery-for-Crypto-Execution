#!/usr/bin/env python3
"""Render a reproducible Markdown summary and compact trade outcomes."""
import argparse, csv, hashlib, json
from datetime import datetime, timezone
from pathlib import Path


def fnum(x, digits=2):
    return "n/a" if x is None else f"{float(x):.{digits}f}"


def usd(x):
    return "n/a" if x is None else f"${float(x):+,.2f}"


def pct(x):
    return "n/a" if x is None else f"{float(x)*100:+.2f}%"


def utc(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def metric_row(method, cohort, fill, mode, s):
    ci=s.get("ci90_block_return") or [None,None]
    return (f"| {method} | {cohort} | {fill}% | {mode} | {s['completed_trades']} | "
            f"{s['wins']} | {pct(s.get('win_rate'))} | {usd(s.get('net_usd'))} | "
            f"{pct(s.get('net_return_on_filled_notional'))} | {usd(s.get('spread_cost_usd'))} | "
            f"{usd(s.get('fees_usd'))} | [{pct(ci[0])}, {pct(ci[1])}] | "
            f"{usd(s.get('max_realized_drawdown_usd'))} | {s['censored_positions']} | "
            f"{s['unfilled_orders']} | {s['n_6h_blocks_with_trades']}/{s['n_6h_blocks']} |")


TRADE_FIELDS=["venue","method","cohort","pair","gate_id","assumed_fill_percent",
              "execution_mode","trade_index_for_pair","requested_usd","filled_usd",
              "gross_mid_edge_usd","spread_cost_usd","entry_fee_usd","exit_fee_usd",
              "fees_usd","net_usd","net_return_pct",
              "hold_seconds","exit_reason","data_quality"]

def write_trade_outcomes(results,path):
    """Write one row per closed test trade without raw quote times or prices."""
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); count=0
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=TRADE_FIELDS,extrasaction="ignore")
        writer.writeheader()
        for method,cohorts in sorted(results.get("locked_test",{}).items()):
            for cohort,data in sorted(cohorts.items()):
                for fill,modes in sorted(data.items(),key=lambda item:float(item[0])):
                    for mode,record in sorted(modes.items()):
                        pair_counts={}
                        for trade in record.get("trades",[]):
                            pair=trade.get("pair","unknown")
                            pair_counts[pair]=pair_counts.get(pair,0)+1
                            filled=trade.get("filled_usd") or 0.
                            net=trade.get("net_usd")
                            gross=trade.get("gross_mid_edge_usd")
                            fees=trade.get("fees_usd")
                            writer.writerow({
                              "venue":trade.get("venue","Kraken"),"method":method,"cohort":cohort,
                              "pair":pair,"gate_id":trade.get("gate_id"),
                              "assumed_fill_percent":float(fill),"execution_mode":mode,
                              "trade_index_for_pair":pair_counts[pair],
                              "requested_usd":trade.get("requested_usd"),"filled_usd":filled,
                              "gross_mid_edge_usd":gross,
                              "spread_cost_usd":(gross-net-fees if gross is not None and net is not None and fees is not None else None),
                              "entry_fee_usd":trade.get("entry_fee_usd"),
                              "exit_fee_usd":trade.get("exit_fee_usd"),"fees_usd":fees,"net_usd":net,
                              "net_return_pct":(100.*net/filled if net is not None and filled else None),
                              "hold_seconds":trade.get("hold_seconds"),"exit_reason":trade.get("exit_reason"),
                              "data_quality":trade.get("data_quality")})
                            count+=1
    return count


def render(results, transfer=None):
    protocol=results["execution"]
    splits=results["time_split_utc"]
    test_window=splits.get("test",splits.get("final_time_test"))
    if test_window is None:
        raise ValueError("results are missing the locked test time window")
    renderer_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    counts=results.get("search_counts",{})
    freeze=results.get("gate_freeze_manifest",{})
    lines=["# Grammar vs. MoE-assisted gate search: pilot results", "",
      f"**Generated:** {results.get('generated_utc','unknown')}  ",
      "**Data license note:** any Binance Vision-derived tables or conclusions in this report are under CC BY-NC-SA 4.0 with Binance attribution; this does not relicense unrelated repository material.  ",
      f"**Study:** `{results.get('study_id')}` · protocol `{results.get('protocol_sha256')}` · runner `{results.get('runner_sha256')}`  ",
      f"**Report renderer SHA-256:** `{renderer_sha}`",
      f"**Feature cache SHA-256:** `{results.get('feature_cache_sha256')}`",
      f"**Gate freeze:** `{freeze.get('sha256','not recorded')}` · frozen {freeze.get('frozen_utc','n/a')} · locked test opened {freeze.get('locked_test_opened_utc','n/a')}  ",
      f"**Runtime / runner peak RAM:** {fnum(results.get('wall_time_seconds'),1)} seconds / {fnum(results.get('peak_process_rss_mb'),1)} MB · Python {results.get('environment',{}).get('python','n/a').split()[0]} · NumPy {results.get('environment',{}).get('numpy','n/a')}  ",
      "", "## Scope and design", "",
      f"- Kraken archive cadence: {protocol['sample_seconds']} s; time split: "
      f"train {utc(splits['train'][0])}–{utc(splits['train'][1])}, validation "
      f"{utc(splits['validation'][0])}–{utc(splits['validation'][1])}, locked test "
      f"{utc(test_window[0])}–{utc(test_window[1])}.",
      f"- Pair split: {len(results['pair_split']['train'])} training pairs and "
      f"{len(results['pair_split']['heldout'])} hash-held-out pairs ({', '.join(results['pair_split']['heldout'])}).",
      f"- Search grid: {counts.get('finite_grid_size','n/a')} configurations; candidate budget "
      f"{counts.get('candidate_budget_per_method','n/a')} per method; "
      f"{counts.get('shared_warmup_gates','n/a')} shared warm-up gates. Grammar evaluated "
      f"{counts.get('grammar_unique_candidates','n/a')} unique candidates; MoE evaluated "
      f"{counts.get('moe_unique_candidates','n/a')} unique candidates ("
      f"{counts.get('moe_valid_unique_proposals','n/a')} valid new proposals, "
      f"{counts.get('moe_invalid_or_out_of_grid','n/a')} invalid/out-of-grid, "
      f"{counts.get('moe_duplicates','n/a')} duplicates).",
      f"- Both searches use the same frozen finite gate grid. Selection uses training-only eligibility "
      f"and validation block return; test outcomes are evaluated after selection.",
      f"- This is a {results.get('candidate_count_each_method','n/a')}-candidate comparison, not an exhaustive "
      f"16,000-gate evaluation or SAT/MaxSAT solve.",
      f"- Gate-pair replays per method: {counts.get('training_gate_pair_replays_per_method','n/a')} training, "
      f"{counts.get('validation_gate_pair_replays_per_method','n/a')} validation; locked independent pair replays "
      f"{counts.get('locked_test_independent_pair_replays_per_method_total','n/a')} across fill and execution scenarios, "
      f"plus {counts.get('shared_cash_portfolio_replays_per_method','n/a')} shared-cash portfolio runs.",
      "", "### Source and model versions", "",
      "| Source file | SHA-256 | UTC interval | Rows |", "|---|---|---|---:|"]
    for segment in results.get("source_archives",{}).get("segments",[]):
        lines.append(f"| {Path(segment.get('path','')).name} | `{segment.get('sha256')}` | "
          f"{utc(segment.get('start',0))}–{utc(segment.get('end',0))} | {segment.get('rows')} |")
    model=results.get("model_generation",{})
    usage=model.get("inference_usage",{})
    lines += ["", f"MoE model `{model.get('model','n/a')}` · digest `{model.get('digest','n/a')}` · "
      f"Ollama {model.get('ollama_version','n/a')} · temperature {model.get('temperature','n/a')} · "
      f"seed {model.get('seed','n/a')} · proposal attempts {model.get('attempts','n/a')} · "
      f"accepted unique proposals {model.get('valid_unique_proposals','n/a')} · "
      f"malformed responses {model.get('malformed_responses','n/a')} · "
      f"invalid proposals {model.get('invalid','n/a')} · duplicates {model.get('duplicates','n/a')} · "
      f"prompt/generated tokens {usage.get('prompt_tokens','n/a')}/{usage.get('generated_tokens','n/a')} · "
      f"generation wall {fnum(usage.get('generation_wall_seconds'),1)} s.",
      f"Candidate scoring runtime: `{json.dumps(results.get('runtime_breakdown_seconds',{}),sort_keys=True)}`.", "",
      "## Selected gates", "", "| Method | Status | Gate ID | Gate |", "|---|---|---|---|"]
    for method,selected in results.get("selected",{}).items():
        lines.append(f"| {method} | {selected.get('status')} | `{selected.get('gate_id','n/a')}` | "
                     f"`{json.dumps(selected.get('gate',{}),sort_keys=True)}` |")
    eligibility_note=("Selected gates passed the training eligibility rule. These values are validation results, not test results."
      if any(s.get("evidence_eligible") for s in results.get("selected",{}).values()) else
      "No gate met the training eligibility rule; the displayed selection is a diagnostic fallback only. These validation values are not evidence of an eligible gate or test results.")
    lines += ["", "### Selected-gate validation outcomes", "", eligibility_note,
      "", "| Method | Trades | Pairs | Net USD | Net / filled | Spread cost | Fees | Mean 6h block | LCB90 | 90% block CI | Realized DD |",
      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
    for method,selected in results.get("selected",{}).items():
        s=selected.get("validation",{})
        ci=s.get("ci90_block_return") or [None,None]
        lines.append(f"| {method} | {s.get('completed_trades','n/a')} | {s.get('pairs_traded','n/a')} | "
          f"{usd(s.get('net_usd'))} | {pct(s.get('net_return_on_filled_notional'))} | "
          f"{usd(s.get('spread_cost_usd'))} | {usd(s.get('fees_usd'))} | "
          f"{pct(s.get('mean_6h_block_return'))} | {pct(s.get('lcb90_block_return'))} | "
          f"[{pct(ci[0])}, {pct(ci[1])}] | {usd(s.get('max_realized_drawdown_usd'))} |")
    lines += ["", "## Locked-test independent paper replays", "",
      "These rows replay the selected gate independently across the named cohort; their P&L is not a shared-wallet total.",
      "", "| Method | Cohort | Assumed fill | Mode | Trades | Wins | Win rate | Net USD | Net / filled | Spread cost | Fees | 90% block CI | Realized DD | Censored | Unfilled | Active 6h blocks |",
      "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|"]
    for method,cohorts in results.get("locked_test",{}).items():
        for cohort,data in cohorts.items():
            for fill,modes in data.items():
                for mode,record in modes.items():
                    lines.append(metric_row(method,cohort,fill,mode,record["summary"]))
    lines += ["", "## Shared-cash portfolio replay", "",
      "One $1,000 cash balance, two slots, $750 requested size, no leverage; deterministic simultaneous-entry priority. "
      "This table reports each method separately, not additive profits across methods.",
      "", "| Method | Fill | Mode | Realized net | Spread cost | Fees | Marked unrealized | End equity change | Max drawdown | Closed | Censored open | Rejected | Partial fills | Unfilled |",
      "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for method,scenarios in results.get("portfolio",{}).items():
        for fill,modes in scenarios.items():
            for mode,p in modes.items():
                lines.append(f"| {method} | {fill}% | {mode} | {usd(p.get('net_realized_usd'))} | "
                  f"{usd(p.get('spread_cost_usd'))} | {usd(p.get('fees_on_realized_trades_usd'))} | "
                  f"{usd(p.get('unrealized_net_usd'))} | {usd(p.get('net_equity_change_usd'))} | "
                  f"{usd(-p.get('max_drawdown_usd',0.0))} | {p.get('completed_trades')} | "
                  f"{p.get('censored_positions')} | {p.get('capital_or_slot_rejections')} | "
                  f"{p.get('partially_filled_orders')} | {p.get('unfilled_orders')} |")
    lines += ["", "## Pair outcomes at 55% assumed fill, taker", "",
      "Per-pair independent results are shown for breadth diagnostics; they do not share capital.",
      "", "| Method | Cohort | Pair | Trades | Wins | Net USD | Censored |", "|---|---|---|---:|---:|---:|---:|"]
    for method,cohorts in results.get("locked_test",{}).items():
        for cohort,data in cohorts.items():
            if "55.0" not in data: continue
            for pair,row in data["55.0"]["taker"]["by_pair"].items():
                lines.append(f"| {method} | {cohort} | {pair} | {row['trades']} | {row['wins']} | "
                             f"{usd(row.get('net_usd'))} | {row['censored']} |")
    lines += ["", "## Method comparison and additional venue", "",
      "| Test cohort | Paired 6h blocks | Mean grammar minus MoE | 90% bootstrap CI |",
      "|---|---:|---:|---|"]
    paired=results.get("paired_test_difference_55pct",{})
    for label,key in (("Known pairs, time test","known_pairs_time_test_taker"),
                      ("Held-out pairs and time test","heldout_pairs_and_time_test_taker")):
        row=paired.get(key,{})
        ci=row.get("ci90") or [None,None]
        lines.append(f"| {label} | {row.get('n_blocks','n/a')} | {pct(row.get('mean_difference'))} | "
                     f"[{pct(ci[0])}, {pct(ci[1])}] |")
    lines += ["", "These block intervals are based on very few test blocks and have low precision.",
      "", "The Binance USD-M result is a threshold-transfer diagnostic, not a replay with executable quotes. "
      "It uses aggregate trades and 30-second percent-band depth; the Kraken spread-cap condition is unavailable, "
      "so it is not the exact gate. Fills, queue position, fees, latency and net P&L are not measured."]
    if transfer:
        lines += ["", "### Binance data coverage", "",
          "| Pair | Trade prints | Depth snapshots | Expected | Coverage |", "|---|---:|---:|---:|---:|"]
        for pair,row in transfer.get("pairs",{}).items():
            lines.append(f"| {pair} | {row.get('trades_in_window')} | {row.get('depth_snapshots')} | "
                         f"{row.get('expected_30s_snapshots')} | {pct(row.get('snapshot_coverage'))} |")
        lines += ["", "### Partial-condition transfer (gross print-price response only)", "",
          "| Method | Gate evidence status | Closed responses | Mean gross | Median gross | Win fraction before costs |",
          "|---|---|---:|---:|---:|---:|"]
        for method,row in transfer.get("selected_gate_transfer",{}).items():
            lines.append(f"| {method} | {row.get('selected_status')} | {row.get('closed_responses')} | "
              f"{pct(row.get('mean_gross_trade_price_return'))} | {pct(row.get('median_gross_trade_price_return'))} | "
              f"{pct(row.get('win_fraction_before_costs'))} |")
    lines += ["", "## Reproduction and evidence limits", "",
      f"- Taker scenario charges {pct(protocol['taker_fee_each_side'])} per side. Maker uses "
      f"{pct(protocol['maker_fee_each_side'])} per side and is an optimistic queue-unverified proxy.",
      "- Spread cost is the observed top-of-book execution price versus midpoint, excluding fees; net = gross mid edge minus spread cost and fees. No deeper-book impact is estimated.",
      f"- Fill assumption: {protocol.get('fill_definition')}",
      f"- Freshness: {protocol.get('freshness_source')}. Maximum assumed sample-to-fill delay: "
      f"{protocol.get('max_fill_latency_seconds')} s. This is not measured end-to-end latency.",
      "- Archive is sampled L1, not lossless L2; no deeper book walk, tick-size validation, queue position, "
      "actual exchange fills, sequence-gap log, reconnect/resync history, or receiver timestamp is available.",
      "- Python gate/replay engine; parity with an existing production C gate evaluator has not been established.",
      "- Only 22 hours of final time test and five Kraken pair holdouts; block intervals are few, so confidence intervals are weak. "
      "Gates with fewer than 20 completed test trades are early evidence only.",
      "- Historical results do not establish live or forward profitability. No live WebSocket paper-forward period was collected.",
      "- Trade-level test ledger is `locked-test-trades.jsonl` and should remain private unless data rights permit release.",
      "- The accompanying compact trade-outcomes CSV contains one row per completed test trade but omits event timestamps and execution prices; it is an assumed paper-fill result, not a record of actual orders or fills.",
      "", "### Data licensing", "",
      "Binance Vision terms designate these archives CC BY-NC-SA 4.0, limit use to non-commercial research, and prohibit live "
      "proprietary execution, automated commercial order generation and compensated signal distribution without a separate license. "
      "Any distributed derivative must retain attribution and the same license. [Official Binance terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md).",
      "Kraken recorder data remain private. Kraken states prior permission is required for certain non-personal commercial public-endpoint uses. "
      "[Kraken API notices](https://docs-legacy.kraken.com/api/docs/guides/global-intro/).",
      "", "## Raw artifacts", "",
      "The result JSON, trade-level JSONL, Binance transfer JSON, source archives, model weights, feature cache, and benchmark logs are kept outside the public repository unless their terms allow publication.", ""]
    return "\n".join(lines)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--results",required=True); ap.add_argument("--binance")
    ap.add_argument("--out",required=True); ap.add_argument("--trade-outcomes-out")
    x=ap.parse_args()
    results=json.loads(Path(x.results).read_text(encoding="utf-8"))
    transfer=json.loads(Path(x.binance).read_text(encoding="utf-8")) if x.binance else None
    out=Path(x.out); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(render(results,transfer),encoding="utf-8")
    trades_out=Path(x.trade_outcomes_out) if x.trade_outcomes_out else out.with_name(out.stem+".trade-outcomes.csv")
    trade_count=write_trade_outcomes(results,trades_out)
    print(json.dumps({"report":str(out),"trade_outcomes":str(trades_out),"trade_rows":trade_count,
                      "selected":list(results.get("selected",{})),
                      "cross_venue_included":transfer is not None}))


if __name__=="__main__": main()
