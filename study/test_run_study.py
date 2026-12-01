"""Small deterministic paper-engine checks using synthetic observations."""
import unittest
import csv
import json
import tempfile
from unittest.mock import patch
from pathlib import Path

import numpy as np

import run_study as study
import render_report
import binance_transfer_eval as transfer


class PaperEngineTest(unittest.TestCase):
    def setUp(self):
        self.times = 1_763_800_000 + 2 * np.arange(40, dtype=np.int64)
        n = len(self.times)
        flow = np.zeros(n, dtype=float)
        flow[31:34] = 0.5
        flow[34:] = -0.5
        self.features = {
            "bid": np.full(n, 0.999), "ask": np.full(n, 1.001),
            "mid": np.full(n, 1.0), "spread": np.full(n, 20.0),
            "bd": np.full(n, 10_000.0), "ad": np.full(n, 10_000.0),
            "depth": np.zeros(n), "f10": flow, "f30": flow.copy(),
            "slope": np.zeros(n), "age": np.zeros(n),
            "event_ts": self.times.astype(float),
            "trade_rate_30s": np.ones(n), "trade_obs_n_10s": np.full(n, 5),
            "trade_obs_n_30s": np.full(n, 15), "vol_mad_30s": np.ones(n) * 0.001,
            "vol_mad_n_30s": np.full(n, 14),
            "fresh": np.ones(n, dtype=bool), "ready": np.ones(n, dtype=bool),
            "long_gap": np.zeros(n, dtype=bool),
        }
        self.gate = {
            "flow_window_s": 10, "flow_threshold": 0.2,
            "depth_threshold": None, "spread_cap_bps": 50.0,
            "entry_slope_threshold": None,
            "exit_feature": "flow10", "exit_threshold": -0.2,
        }

    def replay(self, fill_fraction, mode="taker"):
        return study.portfolio(
            self.gate, ["AAAUSD"], {"AAAUSD": self.features}, self.times,
            int(self.times[0]), int(self.times[-1] + study.STEP),
            fill_fraction, mode, {"AAAUSD": 1.0},
        )

    def test_model_request_timeout_is_forwarded_to_http_client(self):
        import io
        response = io.BytesIO(b'{"ok": true}')
        with patch("run_study.urllib.request.urlopen", return_value=response) as open_url:
            result = study.request_json("http://localhost/api/generate", {"prompt": "x"}, timeout=1800)
        self.assertTrue(result["ok"])
        self.assertEqual(open_url.call_args.kwargs["timeout"], 1800)

    def test_moe_requests_training_only_unique_gates_with_seed_and_prior_context(self):
        warm = {"flow_window_s": 10, "flow_threshold": .1, "depth_threshold": .15,
                "spread_cap_bps": 25, "entry_slope_threshold": .02,
                "exit_feature": "flow30", "exit_threshold": -.1}
        proposed = [
            {"flow_window_s": 10, "flow_threshold": .2, "depth_threshold": None,
             "spread_cap_bps": 40, "entry_slope_threshold": None,
             "exit_feature": "flow10", "exit_threshold": -.2},
            {"flow_window_s": 30, "flow_threshold": .3, "depth_threshold": .3,
             "spread_cap_bps": 60, "entry_slope_threshold": .08,
             "exit_feature": "depth_ratio", "exit_threshold": -.35},
        ]
        generation_calls = []

        def fake_request(url, payload=None, timeout=360):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "gpt-oss:20b", "digest": "model-digest"}]}
            if url.endswith("/api/version"):
                return {"version": "test"}
            if url.endswith("/api/show"):
                return {"model_info": {}, "details": {}}
            if url.endswith("/api/generate"):
                generation_calls.append((payload, timeout))
                gate = proposed[len(generation_calls)-1]
                response_doc = {"gates": [gate]} if len(generation_calls) == 1 else gate
                return {"response": json.dumps(response_doc), "eval_count": 70,
                        "prompt_eval_count": 300, "eval_duration": 1000,
                        "load_duration": 0}
            self.fail(f"unexpected URL: {url}")

        warm_score = {"completed_trades": 1, "pairs_traded": 1,
                      "net_return_on_filled_notional": 0., "mean_6h_block_return": 0.,
                      "lcb90_block_return": 0.}
        with patch.object(study, "request_json", side_effect=fake_request):
            gates, meta = study.moe_candidates("gpt-oss:20b", "http://localhost:11435",
                [warm], [warm_score], {"train_only": True}, 3, request_timeout_seconds=77)

        self.assertEqual(len(gates), 3)
        self.assertEqual(meta["valid_unique_proposals"], 2)
        self.assertEqual(meta["attempts"], 2)
        self.assertEqual([call[1] for call in generation_calls], [77, 77])
        self.assertEqual([call[0]["options"]["seed"] for call in generation_calls],
                         [study.SEED, study.SEED + 1])
        self.assertEqual([call[0]["options"]["num_predict"] for call in generation_calls],
                         [128, 128])
        self.assertEqual([call[0]["think"] for call in generation_calls], ["low", "low"])
        self.assertTrue(all("format" not in call[0] for call in generation_calls))
        self.assertEqual(meta["response_mode"], "plain JSON prompt with strict local gate validation")
        second_prompt = json.loads(generation_calls[1][0]["prompt"])
        self.assertEqual(second_prompt["required_exact_gate_count"], 1)
        self.assertEqual(second_prompt["z_prior_proposed_gates"], [proposed[0]])
        self.assertEqual(second_prompt["required_gate_fields"], sorted(study.GRID_VALUES))
        self.assertNotIn("output", second_prompt)
        self.assertIn("do not echo a sample gate", second_prompt["selection_guidance"])
        self.assertNotEqual(meta["prompt_sha256"][0], meta["prompt_sha256"][1])
        self.assertEqual([row["new_valid_unique_count"] for row in meta["proposal_batches"]], [1, 1])
        self.assertEqual([row["requested_gate_count"] for row in meta["proposal_batches"]], [1, 1])
        self.assertEqual(meta["proposal_batches"][1]["returned_gate_count"], 1)
        self.assertEqual(meta["proposal_batches"][1]["parse_error"], None)
        self.assertIn('"flow_window_s": 30', meta["proposal_batches"][1]["response_preview"])

    def test_moe_stops_after_three_valid_responses_add_no_unique_gate(self):
        warm = {"flow_window_s": 10, "flow_threshold": .1, "depth_threshold": .15,
                "spread_cap_bps": 25, "entry_slope_threshold": .02,
                "exit_feature": "flow30", "exit_threshold": -.1}
        proposed = {"flow_window_s": 10, "flow_threshold": .2, "depth_threshold": None,
                    "spread_cap_bps": 40, "entry_slope_threshold": None,
                    "exit_feature": "flow10", "exit_threshold": -.2}
        calls = []

        def fake_request(url, payload=None, timeout=360):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "gpt-oss:20b", "digest": "model-digest"}]}
            if url.endswith("/api/version"):
                return {"version": "test"}
            if url.endswith("/api/show"):
                return {"model_info": {}, "details": {}}
            if url.endswith("/api/generate"):
                calls.append(payload)
                return {"response": json.dumps(proposed), "eval_count": 40,
                        "prompt_eval_count": 300, "eval_duration": 1000,
                        "load_duration": 0}
            self.fail(f"unexpected URL: {url}")

        warm_score = {"completed_trades": 1, "pairs_traded": 1,
                      "net_return_on_filled_notional": 0., "mean_6h_block_return": 0.,
                      "lcb90_block_return": 0.}
        with patch.object(study, "request_json", side_effect=fake_request):
            gates, meta = study.moe_candidates("gpt-oss:20b", "http://localhost:11435",
                [warm], [warm_score], {"train_only": True}, 4,
                request_timeout_seconds=77, max_consecutive_no_new=3)

        self.assertEqual(gates, [warm, proposed])
        self.assertEqual(meta["valid_unique_proposals"], 1)
        self.assertEqual(meta["attempts"], 4)
        self.assertEqual(len(calls), 4)
        self.assertEqual(meta["consecutive_no_new_unique"], 3)
        self.assertEqual(meta["max_consecutive_no_new_unique"], 3)

    def test_zero_moe_proposals_abort_before_validation_and_write_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = {"valid_unique_proposals": 0, "attempts": 2,
                    "proposal_batches": [{"parse_error": "missing gates"}]}
            with self.assertRaisesRegex(RuntimeError, "stopped before validation"):
                study.require_moe_proposals(tmp, meta, "protocol", "runner", "features")
            audit = json.loads((Path(tmp) / "moe-proposal-abort.json").read_text())
        self.assertEqual(audit["status"], "aborted_before_validation")
        self.assertTrue(audit["locked_test_not_opened"])
        self.assertEqual(audit["model_generation"]["proposal_batches"][0]["parse_error"], "missing gates")

    def test_moe_bounds_json_parse_failures_and_audits_reasoning_without_storing_it(self):
        warm = {"flow_window_s": 10, "flow_threshold": .1, "depth_threshold": .15,
                "spread_cap_bps": 25, "entry_slope_threshold": .02,
                "exit_feature": "flow30", "exit_threshold": -.1}
        calls = []
        def fake_request(url, payload=None, timeout=360):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "gpt-oss:20b", "digest": "model-digest"}]}
            if url.endswith("/api/version"):
                return {"version": "test"}
            if url.endswith("/api/show"):
                return {"model_info": {}, "details": {},
                        "capabilities": ["completion", "thinking"],
                        "template": "<|start|>system<|message|>test"}
            if url.endswith("/api/generate"):
                calls.append(payload)
                return {"response": "", "thinking": "private reasoning text",
                        "done_reason": "stop", "eval_count": 56}
            self.fail(f"unexpected URL: {url}")
        warm_score = {"completed_trades": 0, "pairs_traded": 0,
                      "net_return_on_filled_notional": 0., "mean_6h_block_return": 0.,
                      "lcb90_block_return": 0.}
        with patch.object(study, "request_json", side_effect=fake_request):
            gates, meta = study.moe_candidates("gpt-oss:20b", "http://localhost:11435",
                [warm], [warm_score], {"train_only": True}, 2, request_timeout_seconds=77)
        self.assertEqual(gates, [warm])
        self.assertEqual(len(calls), 3)
        self.assertEqual(meta["attempts"], 3)
        self.assertEqual(meta["valid_unique_proposals"], 0)
        self.assertEqual(calls[0]["think"], "low")
        self.assertTrue(all("format" not in call for call in calls))
        attempt = meta["proposal_batches"][-1]
        self.assertIsNotNone(attempt["response_sha256"])
        self.assertEqual(attempt["thinking_field_chars"], len("private reasoning text"))
        self.assertTrue(attempt["thinking_field_sha256"])
        self.assertEqual(attempt["done_reason"], "stop")
        self.assertNotIn("private reasoning text", json.dumps(attempt))
        self.assertEqual(meta["model_capabilities"], ["completion", "thinking"])
        self.assertTrue(meta["model_template_sha256"])

    def test_full_fill_uses_next_observations_and_reconciles_cash(self):
        result = self.replay(1.0)
        self.assertEqual(result["completed_trades"], 1)
        trade = result["trade_rows"][0]
        self.assertEqual(len(trade["execution_legs"]), 2)
        for leg in trade["execution_legs"]:
            self.assertEqual(leg["fill_time"] - leg["signal_time"], study.STEP)
        self.assertEqual(result["unfilled_orders"], 0)
        self.assertAlmostEqual(
            result["net_equity_change_usd"], result["net_realized_usd"], places=8
        )
        self.assertAlmostEqual(result["equity_reconciliation_error_usd"], 0.0, places=8)
        self.assertAlmostEqual(
            result["gross_mid_usd"] - result["net_realized_usd"],
            result["spread_cost_usd"] + result["fees_on_realized_trades_usd"],
            places=8,
        )
        self.assertLess(result["net_realized_usd"], 0.0)  # spread plus both fees

    def test_fill_waits_for_first_fresh_quote_within_four_seconds(self):
        self.features["fresh"][32] = False
        self.features["fresh"][35] = False
        result = self.replay(1.0)
        self.assertEqual(result["completed_trades"], 1)
        trade = result["trade_rows"][0]
        legs = trade["execution_legs"]
        self.assertEqual([leg["fill_time"]-leg["signal_time"] for leg in legs], [4, 4])
        self.assertEqual([leg["fill_delay_seconds"] for leg in legs], [4, 4])
        self.assertEqual(result["unfilled_orders"], 0)

        standalone = study.simulate(
            "AAAUSD", self.gate, self.features, self.times,
            0, len(self.times), 1.0, "taker",
        )
        self.assertEqual(len(standalone["trades"]), 1)
        standalone_legs = (standalone["trades"][0]["entry_executions"] +
                           standalone["trades"][0]["exit_executions"])
        self.assertEqual([leg["fill_delay_seconds"] for leg in standalone_legs], [4, 4])
        self.assertEqual(standalone["unfilled_orders"], 0)

    def test_fill_percentage_applies_to_buy_and_sell_and_leaves_marked_residual(self):
        result = self.replay(0.55)
        self.assertEqual(result["completed_trades"], 0)
        self.assertEqual(result["partially_filled_orders"], 2)
        self.assertEqual(result["unfilled_orders"], 2)
        self.assertEqual(len(result["open_positions"]), 1)
        self.assertGreater(result["open_positions"][0]["remaining_qty"], 0.0)
        self.assertIsNotNone(result["ending_equity_usd"])
        self.assertAlmostEqual(result["equity_reconciliation_error_usd"], 0.0, places=8)

    def test_score_separates_top_of_book_spread_cost_from_fees(self):
        result = study.score(
            self.gate, ["AAAUSD"], {"AAAUSD": self.features}, self.times,
            int(self.times[0]), int(self.times[-1] + study.STEP), 1.0,
        )
        self.assertEqual(result["completed_trades"], 1)
        self.assertAlmostEqual(
            result["gross_mid_usd"] - result["net_usd"],
            result["spread_cost_usd"] + result["fees_usd"], places=8,
        )
        self.assertAlmostEqual(
            result["entry_fees_usd"] + result["exit_fees_usd"],
            result["fees_usd"], places=8,
        )

    def test_no_fresh_end_mark_makes_equity_unknown(self):
        self.features["fresh"][-1] = False
        result = self.replay(0.55)
        self.assertEqual(result["unmarked_open_positions"], 1)
        self.assertIsNone(result["ending_equity_usd"])
        self.assertIsNone(result["net_equity_change_usd"])

    def test_portfolio_censors_position_after_long_recorder_gap(self):
        self.features["long_gap"][33:] = True
        result = self.replay(1.0)
        self.assertEqual(result["completed_trades"], 0)
        self.assertEqual(result["censored_positions"], 1)
        self.assertEqual(result["net_realized_usd"], 0.0)
        self.assertTrue(result["open_positions"][0]["censored"])
        self.assertEqual(result["open_positions"][0]["censor_reason"], "recorder_gap_over_60s")
        standalone = study.simulate(
            "AAAUSD", self.gate, self.features, self.times,
            0, len(self.times), 1.0, "taker",
        )
        self.assertEqual(standalone["trades"], [])
        self.assertEqual(standalone["censored"][0]["reason"], "recorder_gap_over_60s")

    def test_entry_slope_threshold_blocks_nonrecovering_depth(self):
        self.gate["entry_slope_threshold"] = 0.04
        self.features["slope"][31:33] = 0.03
        self.assertFalse(study.entry(self.gate, self.features)[31])
        self.features["slope"][31:33] = 0.05
        self.assertTrue(study.entry(self.gate, self.features)[31])

    def test_both_search_methods_share_the_same_finite_grid(self):
        self.assertEqual(len(study.grid()), 16_000)
        valid = dict(self.gate, entry_slope_threshold=0.04, spread_cap_bps=40.0)
        self.assertIsNotNone(study.valid_gate(valid))
        self.assertIsNone(study.valid_gate(dict(valid, flow_threshold=0.23)))

    def test_frozen_gate_manifest_is_saved_before_locked_test(self):
        selected = {
            "grammar": ({"gate_id": "abc123", "gate": self.gate,
                         "net_return_on_filled_notional": 0.01}, True),
            "moe": (None, False),
        }
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            path = Path(tmp) / "frozen-gates.json"
            manifest = study.freeze_gate_manifest(
                path, selected, {"grammar": [self.gate], "moe": []},
                "protocol-hash", "runner-hash", "feature-hash", 1,
                {"model": "gpt-oss:20b", "digest": "model-digest"},
            )
            saved = json.loads(path.read_text(encoding="utf-8"))
            manifest_hash = study.sha(path)
        self.assertTrue(saved["locked_test_not_yet_replayed"])
        self.assertEqual(saved["methods"]["grammar"]["selected_gate_id"], "abc123")
        self.assertEqual(saved["methods"]["grammar"]["candidate_count"], 1)
        self.assertEqual(saved["methods"]["moe"]["status"], "no_candidate_available")
        self.assertEqual(manifest["manifest_sha256"], manifest_hash)

    def test_robust_volatility_reports_sample_count_and_skips_sparse_windows(self):
        values = np.full(20, np.nan)
        values[4:16] = np.arange(12, dtype=float)
        mad, count = study.rolling_mad(values, 15)
        self.assertEqual(int(count[18]), 12)
        self.assertGreaterEqual(float(mad[18]), 0.0)
        self.assertEqual(int(count[19]), 11)
        self.assertTrue(np.isnan(mad[19]))  # fewer than 80% usable observations

    def test_report_renderer_labels_the_pilot_and_license_scope(self):
        result = {
            "study_id": "test", "execution": {"sample_seconds": 2,
                "taker_fee_each_side": 0.006, "maker_fee_each_side": 0.003,
                "fill_definition": "assumed only", "max_fill_latency_seconds": 4,
                "freshness_source": "proxy"},
            "time_split_utc": {"train": [0, 2], "validation": [2, 4],
                               "test": [4, 6]},
            "pair_split": {"train": ["AAAUSD"], "heldout": ["BBBUSD"]},
            "search_counts": {"finite_grid_size": 16000},
            "selected": {}, "locked_test": {}, "portfolio": {},
            "gate_freeze_manifest": {"sha256": "freeze-hash", "frozen_utc": "before",
                                     "locked_test_opened_utc": "after"},
            "paired_test_difference_55pct": {},
        }
        report = render_report.render(result)
        self.assertIn("not an exhaustive 16,000-gate evaluation", report)
        self.assertIn("CC BY-NC-SA 4.0", report)
        self.assertIn("freeze-hash", report)
        self.assertIn("has not been established", report)
        self.assertIn("1970-01-01", report)
        self.assertIn("No gate met the training eligibility rule", report)

    def test_trade_outcome_export_keeps_trade_rows_but_omits_quote_times_and_prices(self):
        trade = {"venue": "Kraken", "pair": "AAAUSD", "gate_id": "gate-1",
                 "requested_usd": 750.0, "filled_usd": 100.0,
                 "gross_mid_edge_usd": 5.2, "entry_fee_usd": 0.6, "exit_fee_usd": 0.6,
                 "fees_usd": 1.2, "net_usd": 2.8,
                 "hold_seconds": 120, "exit_reason": "flow10", "data_quality": "assumed",
                 "entry_time": 123, "exit_time": 456, "entry_price": 1.0, "exit_price": 1.1}
        result = {"locked_test": {"grammar": {"known_pairs_time_test": {
            "55": {"taker": {"trades": [trade]}}}}}}
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            path = Path(tmp) / "trades.csv"
            count = render_report.write_trade_outcomes(result, path)
            with path.open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
        self.assertEqual(count, 1)
        self.assertEqual(rows[0]["net_return_pct"], "2.8")
        self.assertAlmostEqual(float(rows[0]["spread_cost_usd"]), 1.2)
        self.assertNotIn("entry_time", rows[0])
        self.assertNotIn("entry_price", rows[0])

    def test_cross_venue_partial_gate_uses_symmetric_bands_and_exact_30s_slope(self):
        start = transfer.START
        times = np.asarray([start+85, start+91, start+115, start+121], dtype=float)
        prices = np.asarray([1.00, 1.01, 1.02, 0.98])
        buys = np.asarray([100., 0., 0., 0.])
        sells = np.asarray([0., 0., 100., 0.])
        depth = {
            start+60: {-0.5: 100., 0.5: 100.},
            start+90: {-0.5: 200., 0.5: 100.},
            start+120: {-0.5: 200., 0.5: 100.},
            start+150: {-0.5: 200., 0.5: 100.},
        }
        gate = {"flow_window_s": 10, "flow_threshold": .1, "depth_threshold": None,
                "entry_slope_threshold": .02, "spread_cap_bps": 40,
                "exit_feature": "flow10", "exit_threshold": -.2}
        result = transfer.response(gate, "AAAUSD", times, prices, buys, sells, depth)
        self.assertEqual(result["buy_pulses"], 1)
        self.assertEqual(result["closed_trade_price_responses"], 1)
        self.assertFalse(result["spread_cap_checked"])
        gapped_depth = {start+60: depth[start+60], start+120: depth[start+90]}
        positive_buys = np.asarray([100., 0., 100., 0.])
        no_sells = np.zeros(4)
        gapped = transfer.response(gate, "AAAUSD", times, prices, positive_buys, no_sells, gapped_depth)
        self.assertEqual(gapped["buy_pulses"], 0)


if __name__ == "__main__":
    unittest.main()
