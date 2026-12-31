"""Tests exercise review logic with synthetic cases, not claimed device measurements."""
import copy
import json
import tempfile
from pathlib import Path
import unittest

from tools.check_acceptance import (
    ROOT, DEFAULT_BASELINE, CATEGORY_IDS, Invalid, assess, category_rows, effective_rules, load_baseline, read_json,
    template, validate_baseline,
)


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.baseline = load_baseline(DEFAULT_BASELINE)
        self.proposal = read_json(ROOT / "data/acceptance/p01-proposal.json")

    def item(self, review, rid):
        return next(x for x in review["items"] if x["id"] == rid)

    def profile(self, baseline, pid):
        return next(p for p in baseline["profiles"] if p["id"] == pid)

    def rule(self, baseline, rid):
        return next(r for r in baseline["requirements"] if r["id"] == rid)

    def test_baseline_and_hierarchy(self):
        profiles, _ = validate_baseline(self.baseline)
        self.assertEqual(profiles["S1"]["state"], "planned")
        self.assertEqual(profiles["M7"]["state"], "partial")
        self.assertEqual(profiles["P01-BOARD"]["parent"], "P01")
        self.assertEqual(profiles["P01-BOARD"]["state"], "active")

    def test_manifest_fragments_compose_without_duplicate_rows(self):
        root = read_json(DEFAULT_BASELINE)
        self.assertGreaterEqual(len(root["includes"]), 2)
        self.assertFalse(any(r["owner"] == "M7" for r in root["requirements"]))
        profiles, rules = validate_baseline(load_baseline(DEFAULT_BASELINE))
        self.assertIn("M7", profiles)
        self.assertIn("P01-BOARD", profiles)
        self.assertEqual(len(rules), len({r["id"] for r in self.baseline["requirements"]}))
        with self.assertRaisesRegex(Invalid, "unresolved"):
            validate_baseline(root)

    def test_resolved_export_is_also_a_valid_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resolved.json"
            path.write_text(json.dumps(self.baseline), encoding="utf-8")
            self.assertEqual(load_baseline(path), self.baseline)
            validate_baseline(load_baseline(path))

    def test_duplicate_fragment_rejected(self):
        root = read_json(DEFAULT_BASELINE)
        root["includes"].append(root["includes"][0])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.json"
            path.write_text(json.dumps(root), encoding="utf-8")
            with self.assertRaisesRegex(Invalid, "duplicate"):
                load_baseline(path)

    def test_outside_fragment_rejected(self):
        root = read_json(DEFAULT_BASELINE)
        root["includes"] = ["../other.json"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unsafe.json"
            path.write_text(json.dumps(root), encoding="utf-8")
            with self.assertRaisesRegex(Invalid, "invalid baseline fragment path"):
                load_baseline(path)

    def test_duplicate_requirement_across_fragments_rejected(self):
        root = read_json(DEFAULT_BASELINE)
        fragment = read_json(ROOT / root["includes"][0])
        root["requirements"].append(fragment["requirements"][0])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate-id.json"
            path.write_text(json.dumps(root), encoding="utf-8")
            with self.assertRaisesRegex(Invalid, "duplicate id"):
                validate_baseline(load_baseline(path))

    def test_p01_covers_components_without_flight_requirements(self):
        _, included, rules = effective_rules(self.baseline, "P01")
        self.assertEqual(len(included), 8)
        ids = {r["id"] for r in rules}
        self.assertIn("ACC-DEV-BOARD-02", ids)
        self.assertIn("ACC-DEV-CAM-02", ids)
        self.assertIn("ACC-KIT-READER-01", ids)
        self.assertIn("ACC-KIT-USB-01", ids)
        self.assertIn("ACC-CAM-02", ids)
        self.assertIn("ACC-REG-09", ids)
        self.assertNotIn("ACC-REG-06", ids)
        self.assertNotIn("ACC-ENV-01", ids)

    def test_p02_scope_and_partial_parent_requirements(self):
        profiles, rules = validate_baseline(self.baseline)
        self.assertEqual(profiles["S3"]["state"], "partial")
        self.assertEqual(profiles["M5"]["state"], "partial")
        self.assertEqual(profiles["M6"]["state"], "planned")
        _, included, effective = effective_rules(self.baseline, "P02")
        self.assertEqual(included, {"P02", "P02-HOST", "P02-SITL", "P02-GCS",
                                    "P02-ANALYSIS", "P02-MODEL"})
        ids = {r["id"] for r in effective}
        self.assertEqual(profiles["P02"]["parent"], "M5")
        for rid in ("ACC-S3-01", "ACC-M5-01", "ACC-M5-02", "ACC-REG-09",
                    "ACC-P02-03", "ACC-P02-HOST-01", "ACC-P02-SITL-04",
                    "ACC-P02-GCS-01", "ACC-P02-ANALYSIS-02", "ACC-P02-MODEL-02"):
            self.assertIn(rid, ids)
        # Real-aircraft obligations remain in the appropriate parent review;
        # they are not claimed as passed or silently made conditional in P02.
        _, _, s3_rules = effective_rules(self.baseline, "S3")
        s3_ids = {r["id"] for r in s3_rules}
        for rid in ("ACC-REG-01", "ACC-REG-06", "ACC-REG-07", "ACC-REG-08",
                    "ACC-PLT-05", "ACC-ENV-05", "ACC-PRJ-06"):
            self.assertNotIn(rid, ids)
            self.assertIn(rid, s3_ids)
            self.assertFalse(rules[rid]["conditional"])

    def test_p02_explicit_category_audit(self):
        rows = category_rows(self.baseline, "P02")
        self.assertEqual(len(rows), 6 * len(CATEGORY_IDS))
        self.assertTrue(all(r["explicit"] for r in rows))
        na = {(r["profile_id"], r["category"]) for r in rows if r["state"] == "not_applicable"}
        self.assertEqual(na, {(p, "environment") for p in ("P02-HOST", "P02-GCS", "P02-ANALYSIS")})
        self.assertEqual(sum(r["state"] == "defined" for r in rows), 63)
        self.assertFalse(any(r["state"] == "not_started" for r in rows))
        for pid in ("S3", "M5"):
            parent_rows = [r for r in category_rows(self.baseline, pid) if r["profile_id"] == pid]
            self.assertEqual(len(parent_rows), len(CATEGORY_IDS))
            self.assertTrue(all(r["explicit"] for r in parent_rows))

    def test_p02_proposal_remains_conditional_and_software_bench_passes(self):
        proposal = read_json(ROOT / "data/acceptance/p02-proposal.json")
        bench = read_json(ROOT / "data/acceptance/p02-bench.json")
        prop_result = assess(self.baseline, proposal)
        bench_result = assess(self.baseline, bench)
        self.assertEqual(prop_result["result"], "CONDITIONAL")
        self.assertFalse(prop_result["blocked"])
        self.assertEqual(bench_result["result"], "PASS")
        self.assertFalse(bench_result["blocked"])
        statuses = [x["status"] for x in bench["items"]]
        self.assertCountEqual(statuses, ["pass"]*29 + ["reviewed"]*3 + ["not_applicable"])
        self.assertFalse(bench_result["failed"])
        self.assertEqual(self.item(proposal, "ACC-P02-03")["status"], "pending")
        for rid in ("ACC-P02-03", "ACC-P02-HOST-01", "ACC-P02-HOST-02", "ACC-P02-HOST-03",
                    "ACC-P02-SITL-01", "ACC-P02-SITL-02", "ACC-P02-SITL-04",
                    "ACC-P02-GCS-01", "ACC-P02-GCS-02", "ACC-P02-GCS-03",
                    "ACC-P02-ANALYSIS-01", "ACC-P02-ANALYSIS-02", "ACC-P02-ANALYSIS-03", "ACC-P02-05",
                    "ACC-P02-04", "ACC-P02-06", "ACC-P02-SITL-03", "ACC-P02-MODEL-02",
                    "ACC-S3-01", "ACC-M5-02"):
            with self.subTest(rid=rid):
                self.assertNotIn(rid, bench_result["blocked"])
                self.assertEqual(self.item(bench, rid)["status"], "pass")
        for rid in ("ACC-PRJ-04", "ACC-P02-07", "ACC-P02-MODEL-01", "ACC-P02-MODEL-03"):
            with self.subTest(rid=rid):
                self.assertNotIn(rid, bench_result["blocked"])
                self.assertEqual(self.item(bench, rid)["status"], "pass")

    def test_p02_e06_published_evidence_and_scoped_review(self):
        base = ROOT / "data/prototypes/p02-flight-sim/e06"
        bench = read_json(ROOT / "data/acceptance/p02-bench.json")
        scoped = read_json(base / "review.json")
        self.assertEqual(scoped["parent_configuration_id"], bench["configuration_id"])
        self.assertEqual(len(scoped["items"]), 4)
        for item in scoped["items"]:
            self.assertEqual(item, self.item(bench, item["id"]))
            for ev in item["evidence"]:
                self.assertTrue((ROOT / ev["ref"]).is_file())
        summary = read_json(base / "summary.json")
        self.assertTrue(summary["passed"])
        self.assertEqual(len(summary["screening"]), 16)
        self.assertTrue(all(summary["screening"].values()))
        runs = {(r["case"], r["variant"], r["solver"], r["step_s"]): r for r in summary["runs"]}
        self.assertEqual(len(runs), len(summary["runs"]))
        self.assertEqual(len(runs), 56)
        self.assertEqual(sum(r["native_samples"] for r in runs.values()), summary["native_rows"])
        steady = runs["C01", "pd", "rk4", .0125]
        self.assertAlmostEqual(steady["terminal_target_error_rad"], .05, delta=2e-5)
        self.assertAlmostEqual(steady["terminal_equilibrium_error_rad"], 0, delta=2e-5)
        audit = read_json(base / "analysis-audit.json")
        self.assertTrue(audit["originals_unchanged"])
        self.assertEqual(sum(audit["history_manifest_entries_before_and_after"].values()), 678)
        self.assertEqual(audit["first_run_and_replay_isolated"],
                         {"loopback": "down", "ipv4_routes": 0, "ipv6_routes": 0})
        self.assertEqual(set(audit["independent_process_byte_identical"]),
                         {"summary.json", "comparison.csv", "convergence.csv", "trajectories-native.csv"})
        self.assertFalse((base / "trajectories-native.csv").exists())

    def test_p02_bench_e04_faults_and_clean_recovery_bind_evidence(self):
        base = ROOT / "data/prototypes/p02-flight-sim/e04"
        runs = read_json(base / "summary.json")["runs"]
        manifest = read_json(base / "raw-manifest.json")
        self.assertEqual([r["case"] for r in runs], ["N00", "F01", "R01", "F02", "R02", "F03", "R03"])
        self.assertEqual(len({manifest[f"runs/{r['run']}/logs/00000001.BIN"]["sha256"] for r in runs}), 7)
        for i, r in enumerate(runs):
            with self.subTest(case=r["case"]):
                self.assertTrue(r["network_isolated"] and r["terminal_valid"])
                self.assertGreaterEqual(r["hover"]["coverage_s"], 31)
                if r["case"].startswith("R"):
                    self.assertEqual(r["after_fault_run"], runs[i-1]["run"])
                    self.assertTrue(r["paired_fault_confirmed"])
                if r["case"].startswith("F"):
                    self.assertTrue(r["input_confirmed"] and r["fault_writes_match_registered_sequence"])
        self.assertEqual([runs[i]["auto_mode_reason"] for i in (1,3,5)], [3,6,None])
        self.assertEqual(runs[5]["verdict"], "alert_only")
        self.assertTrue(runs[5]["manual_land"])

    def test_p02_battery_candidate_and_atmosphere_evidence_are_independent(self):
        d = ROOT / 'data/prototypes/p02-flight-sim'
        a = read_json(d/'e04-batt-land/summary.json')
        b = read_json(d/'e05/summary.json')
        self.assertTrue(a['passed'])
        self.assertEqual(a['configuration_id'], 'P02-E04-BATT-LAND-v01')
        self.assertEqual([r['verdict'] for r in a['runs']], ['nominal_pass','automatic_protection','nominal_pass'])
        self.assertEqual([r['configuration']['differences_from_default'] for r in a['runs']],
                         [{'BATT_FS_LOW_ACT':[0,1]}, {'BATT_FS_LOW_ACT':[0,1]}, {}])
        self.assertEqual(a['runs'][1]['auto_mode_reason'], 4)
        self.assertFalse(a['runs'][1]['manual_land'])
        self.assertEqual(a['prior_default_f03']['verdict'], 'alert_only')
        self.assertEqual(b['configuration_id'], 'P02-E05-ATM-v01')
        self.assertTrue(b['ground']['flight_gate_passed'])
        ground = b['ground']['sites']
        self.assertEqual([x['declared_ground_msl_m'] for x in ground], [0,2500,5000])
        for x in ground:
            self.assertFalse(x['saw_armed'])
            self.assertTrue(x['passed'])
        for x in b['flights']:
            self.assertTrue(x['nominal_pass'])
            self.assertAlmostEqual(x['hover_environment']['actual_ground_msl_m']['mean'], x['declared_ground_msl_m'])
        for x in ground+b['flights']:
            self.assertEqual(x['battery_low_action'],0)
            self.assertEqual(x['parameters_checked'],1370)
            self.assertFalse(x['unchanged_config_overrides'])
            self.assertEqual(set(x['barometer_boot_calibration_values_pa']), {'BARO1_GND_PRESS','BARO2_GND_PRESS'})

    def test_p02_bench_e02_evidence_binds_three_independent_nominal_runs(self):
        evidence = ROOT / "data/prototypes/p02-flight-sim/e00-e02"
        runs = read_json(evidence / "summary.json")["independent_runs"]
        manifest = read_json(evidence / "raw-manifest.json")
        self.assertEqual(len(runs), 3)
        self.assertEqual(len({r["run"] for r in runs}), 3)
        self.assertEqual(len({manifest[f"runs/{r['run']}/logs/00000001.BIN"]["sha256"] for r in runs}), 3)
        for run in runs:
            with self.subTest(run=run["run"]):
                self.assertTrue(run["nominal"]["pass"])
                self.assertTrue(all(run["nominal"]["checks"].values()))
                self.assertEqual(run["commanded_height_m"], 10)
                self.assertGreaterEqual(run["hover_s_from_boot_markers"], 30)
                self.assertGreaterEqual(run["est_pos_relhome_hover_m"]["min"], 9)
                self.assertLessEqual(run["est_pos_relhome_hover_m"]["max"], 11)
                self.assertLessEqual(max(run["nominal"]["maximum_window_gap_s"].values()), 1)
                self.assertEqual(run["tlog"]["arming_transitions"], [False, True, False])
                self.assertGreater(manifest[f"runs/{run['run']}/telemetry.tlog"]["bytes"], 0)

    def test_p02_bench_e03_evidence_uses_matched_wind_groups_and_fixed_windows(self):
        evidence = ROOT / 'data/prototypes/p02-flight-sim/e03'
        result = read_json(evidence / 'summary.json')
        manifest = read_json(evidence / 'raw-manifest.json')
        self.assertEqual({k: v['n'] for k, v in result['groups'].items()},
                         {'historical_E02': 3, 'W00': 1, 'W02': 3, 'W04': 3})
        names = {r['run'] for r in result['run_results']}
        self.assertEqual(len(names), 10)
        for run in result['run_results']:
            with self.subTest(run=run['run']):
                if run['comparison_group'] == 'historical_E02':
                    self.assertIsNone(run['exposure_check'])
                    continue
                self.assertFalse(run['needs_error_review'])
                cfg = run['exposure_check']['config']
                window = run['windows']['primary']
                self.assertEqual(cfg['readback']['SIM_WIND_T'], 1)
                self.assertEqual(cfg['readback']['SIM_WIND_DIR'], 180)
                self.assertEqual(cfg['readback_count'], 1370)
                self.assertGreaterEqual(window['bounds_boot_s'][1]-window['bounds_boot_s'][0], 30.99)
                self.assertLessEqual(run['exposure_check']['fdm_flight_max_gap_s'], 1)
                self.assertLessEqual(abs(window['fdm_truth_wind_n_e_d_mps']['north']['mean']-run['set_wind_mps']), .08)
                self.assertIn(f"runs/{run['run']}/fdm-wind.csv", manifest)

    def test_p02_document_cannot_pass_actual_software_tests(self):
        current = read_json(ROOT / "data/acceptance/p02-bench.json")
        for rid in ("ACC-P02-03", "ACC-P02-04", "ACC-P02-SITL-02",
                    "ACC-P02-MODEL-01", "ACC-P02-MODEL-02"):
            with self.subTest(rid=rid):
                review = copy.deepcopy(current)
                self.item(review, rid).update(status="pass", evidence=[{"type": "document", "ref": "synthetic"}])
                with self.assertRaisesRegex(Invalid, "pass requires"):
                    assess(self.baseline, review)

    def test_p02_component_can_be_reviewed_independently(self):
        _, included, rules = effective_rules(self.baseline, "P02-HOST")
        ids = {r["id"] for r in rules}
        self.assertEqual(included, {"P02-HOST"})
        self.assertIn("ACC-P02-HOST-01", ids)
        self.assertIn("ACC-P02-01", ids)
        self.assertNotIn("ACC-P02-SITL-01", ids)
        self.assertNotIn("ACC-P02-03", ids)

    def test_component_can_be_reviewed_independently(self):
        _, included, rules = effective_rules(self.baseline, "P01-BOARD")
        ids = {r["id"] for r in rules}
        self.assertEqual(included, {"P01-BOARD"})
        self.assertIn("ACC-PRJ-02", ids)
        self.assertIn("ACC-CAM-08", ids)
        self.assertIn("ACC-DEV-BOARD-03", ids)
        self.assertNotIn("ACC-DEV-CAM-03", ids)

    def test_category_catalog_and_explicit_p01_review(self):
        self.assertEqual([c["id"] for c in self.baseline["categories"]], list(CATEGORY_IDS))
        rows = category_rows(self.baseline, "P01")
        self.assertEqual(len(rows), 8 * len(CATEGORY_IDS))
        self.assertTrue(all(row["explicit"] for row in rows))
        for row in rows:
            if row["state"] == "defined":
                self.assertTrue(row["rule_ids"])
            else:
                self.assertFalse(row["rule_ids"])
        # These are definition states, not bench or procurement passes.
        states = {(r["profile_id"], r["category"]): r["state"] for r in rows}
        self.assertEqual(states[("P01-SD", "environment")], "defined")
        self.assertEqual(states[("P01-BOARD", "environment")], "not_started")
        self.assertEqual(states[("P01-READER", "resources")], "not_applicable")

    def test_missing_or_unknown_category_tag_rejected(self):
        rule = self.rule(self.baseline, "ACC-DEV-BOARD-01")
        rule.pop("category")
        with self.assertRaisesRegex(Invalid, "primary category"):
            validate_baseline(self.baseline)
        rule["category"] = "unknown-dimension"
        with self.assertRaisesRegex(Invalid, "primary category"):
            validate_baseline(self.baseline)

    def test_duplicate_cross_category_tag_rejected(self):
        rule = self.rule(self.baseline, "ACC-DEV-BOARD-01")
        rule["related_categories"].append(rule["category"])
        with self.assertRaisesRegex(Invalid, "duplicate category"):
            validate_baseline(self.baseline)

    def test_active_profile_must_review_every_category(self):
        self.profile(self.baseline, "P01-BOARD")["category_coverage"].pop("environment")
        with self.assertRaisesRegex(Invalid, "incomplete category coverage"):
            validate_baseline(self.baseline)

    def test_defined_category_requires_scope_specific_matching_rule(self):
        # P01 itself now has an environment requirement. It does not
        # automatically define this component's own environment dimension.
        self.profile(self.baseline, "P01-BOARD")["category_coverage"]["environment"] = {
            "state": "defined", "rationale": "synthetic without matching rule",
        }
        with self.assertRaisesRegex(Invalid, "defined category needs"):
            validate_baseline(self.baseline)

    def test_not_applicable_cannot_hide_cascaded_compliance(self):
        self.profile(self.baseline, "P01-BOARD")["category_coverage"]["compliance"] = {
            "state": "not_applicable", "rationale": "synthetic",
            "revisit_when": "synthetic", "sources": ["docs/compliance.md"],
        }
        with self.assertRaisesRegex(Invalid, "cannot hide existing requirements"):
            validate_baseline(self.baseline)

    def test_not_started_cannot_hide_local_safety(self):
        self.profile(self.baseline, "P01-CAMERA")["category_coverage"]["safety"] = {
            "state": "not_started", "rationale": "synthetic",
            "due_gate": "outdoor", "next_action": "synthetic",
        }
        with self.assertRaisesRegex(Invalid, "cannot hide existing requirements"):
            validate_baseline(self.baseline)

    def test_not_started_requires_stage_and_next_action(self):
        row = self.profile(self.baseline, "P01-BOARD")["category_coverage"]["environment"]
        row["due_gate"] = "undefined"
        with self.assertRaisesRegex(Invalid, "not_started requires"):
            validate_baseline(self.baseline)
        row["due_gate"] = "outdoor"
        row["next_action"] = ""
        with self.assertRaisesRegex(Invalid, "not_started requires"):
            validate_baseline(self.baseline)

    def test_not_applicable_requires_reason_source_and_revisit(self):
        row = self.profile(self.baseline, "P01-READER")["category_coverage"]["environment"]
        row["revisit_when"] = ""
        with self.assertRaisesRegex(Invalid, "revisit_when"):
            validate_baseline(self.baseline)
        row["revisit_when"] = "synthetic"
        row["sources"] = []
        with self.assertRaisesRegex(Invalid, "missing sources"):
            validate_baseline(self.baseline)

    def test_category_metadata_cannot_override_derived_scope(self):
        row = self.profile(self.baseline, "P01-BOARD")["category_coverage"]["environment"]
        row["explicit"] = False
        with self.assertRaisesRegex(Invalid, "unexpected or missing category fields"):
            validate_baseline(self.baseline)

    def test_planned_profile_categories_are_unreviewed_not_nonapplicable(self):
        rows = category_rows(self.baseline, "M8")
        self.assertEqual(len(rows), len(CATEGORY_IDS))
        self.assertTrue(all(row["state"] == "not_started" and not row["explicit"] for row in rows))
        # Common inherited obligations continue to be collected by effective_rules.
        _, _, rules = effective_rules(self.baseline, "M8")
        self.assertIn("ACC-PRJ-05", {rule["id"] for rule in rules})

    def test_partial_profile_keeps_existing_tagged_rules_without_inferring_coverage(self):
        rows = category_rows(self.baseline, "M7")
        row = next(r for r in rows if r["profile_id"] == "M7" and r["category"] == "performance")
        self.assertEqual(row["state"], "not_started")
        self.assertFalse(row["explicit"])
        self.assertIn("ACC-CAM-02", row["rule_ids"])

    def test_category_gap_due_now_blocks_even_when_current_requirements_do_not(self):
        before = assess(self.baseline, self.proposal)
        self.assertFalse(before["category_blocked"])
        self.assertTrue(any(gap["profile_id"] == "P01-BOARD" and gap["category"] == "environment"
                            for gap in before["category_deferred"]))
        self.profile(self.baseline, "P01-BOARD")["category_coverage"]["environment"]["due_gate"] = "proposal"
        after = assess(self.baseline, self.proposal)
        self.assertEqual(after["result"], "BLOCKED")
        self.assertEqual(after["blocked"], [])  # only category definition gap
        self.assertTrue(any(gap["profile_id"] == "P01-BOARD" and gap["category"] == "environment"
                            for gap in after["category_blocked"]))

    def test_nonapplicable_support_dimensions_do_not_block(self):
        result = assess(self.baseline, self.proposal)
        self.assertGreater(result["category_counts"]["not_applicable"], 0)
        self.assertFalse(any(gap["profile_id"] == "P01-READER"
                             for gap in result["category_blocked"] + result["category_deferred"]))

    def test_purchase_environment_screen_due_but_flight_resources_not_due(self):
        review = read_json(ROOT / "data/acceptance/p01-purchase.json")
        result = assess(self.baseline, review)
        self.assertEqual(result["result"], "BLOCKED")
        self.assertIn("ACC-P01-05", result["blocked"])
        self.assertNotIn("ACC-DEV-BOARD-04", result["blocked"])
        self.assertIn("ACC-DEV-BOARD-04", result["deferred"])
        self.assertIn("ACC-DEV-BOARD-05", result["deferred"])
        self.assertIn("ACC-DEV-SD-04", result["deferred"])
        self.assertFalse(result["category_blocked"])
        self.assertIn("ACC-CAM-04", result["deferred"])

    def test_current_proposal_conditional_not_bench_pass(self):
        result = assess(self.baseline, self.proposal)
        self.assertEqual(result["result"], "CONDITIONAL")
        self.assertEqual(result["blocked"], [])
        self.assertIn("ACC-DEV-CAM-03", result["deferred"])

    def test_current_proposal_evidence_does_not_clear_purchase(self):
        self.proposal["gate"] = "purchase"
        result = assess(self.baseline, self.proposal)
        self.assertEqual(result["result"], "BLOCKED")
        self.assertIn("ACC-DEV-FFC-01", result["blocked"])
        self.assertIn("ACC-KIT-READER-01", result["blocked"])

    def test_missing_child_item_is_invalid(self):
        self.proposal["items"].remove(self.item(self.proposal, "ACC-DEV-BOARD-02"))
        with self.assertRaisesRegex(Invalid, "coverage mismatch"):
            assess(self.baseline, self.proposal)

    def test_duplicate_item_is_invalid(self):
        self.proposal["items"].append(copy.deepcopy(self.proposal["items"][0]))
        with self.assertRaisesRegex(Invalid, "duplicate"):
            assess(self.baseline, self.proposal)

    def test_hard_failure_at_later_gate_fails_now(self):
        item = self.item(self.proposal, "ACC-DEV-BOARD-03")
        item.update(status="fail", rationale="synthetic test failure",
                    evidence=[{"type": "bench", "ref": "synthetic"}], next_action="revise")
        result = assess(self.baseline, self.proposal)
        self.assertEqual(result["result"], "FAILED")
        self.assertIn("ACC-DEV-BOARD-03", result["failed"])

    def test_vendor_claim_cannot_pass_actual_p01_test(self):
        item = self.item(self.proposal, "ACC-DEV-CAM-03")
        item.update(status="pass", evidence=[{"type": "vendor", "ref": "synthetic"}])
        with self.assertRaisesRegex(Invalid, "pass requires"):
            assess(self.baseline, self.proposal)

    def test_new_component_safety_and_resource_rules_require_actual_evidence(self):
        for rid in ("ACC-DEV-BOARD-04", "ACC-DEV-CAM-04", "ACC-P01-06", "ACC-DEV-SD-04"):
            with self.subTest(rid=rid):
                review = copy.deepcopy(self.proposal)
                self.item(review, rid).update(status="pass", evidence=[{"type": "vendor", "ref": "synthetic"}])
                with self.assertRaisesRegex(Invalid, "pass requires"):
                    assess(self.baseline, review)

    def test_pass_with_no_evidence_is_invalid(self):
        self.item(self.proposal, "ACC-PRJ-02")["evidence"] = []
        with self.assertRaisesRegex(Invalid, "requires evidence"):
            assess(self.baseline, self.proposal)

    def test_cannot_mark_unconditional_requirement_not_applicable(self):
        self.item(self.proposal, "ACC-DEV-BOARD-01")["status"] = "not_applicable"
        with self.assertRaisesRegex(Invalid, "not_applicable is not allowed"):
            assess(self.baseline, self.proposal)

    def test_old_revision_is_invalid(self):
        self.proposal["baseline_revision"] = "old"
        with self.assertRaisesRegex(Invalid, "revision mismatch"):
            assess(self.baseline, self.proposal)

    def test_partial_system_cannot_be_claimed_complete(self):
        review = template(self.baseline, "S4", "proposal", "synthetic")
        review.update(configuration_refs=["synthetic"], limitations="test", review_date=self.baseline["as_of"])
        for i in review["items"]:
            i.update(rationale="synthetic", next_action="synthetic")
        result = assess(self.baseline, review)
        self.assertEqual(result["result"], "BLOCKED")
        self.assertIn("M8", result["incomplete_profiles"])

    def test_root_mission_requires_targets_and_completed_profiles(self):
        review = template(self.baseline, "PROJECT", "mission", "synthetic")
        review.update(configuration_refs=["synthetic"], limitations="test only",
                      review_date=self.baseline["as_of"], operation_ref="synthetic")
        _, _, rules = effective_rules(self.baseline, "PROJECT")
        for item, rule in zip(review["items"], rules):
            # Use a rule's allowed evidence type in this purely synthetic
            # status fixture: P02's software tests require simulation or
            # calculation evidence rather than a declared physical bench test.
            evidence_type = (rule.get("pass_evidence_any") or ["bench"])[0]
            item.update(rationale="synthetic", next_action="synthetic",
                        evidence=[{"type": evidence_type, "ref": "synthetic"}])
            item["status"] = {"hard": "pass", "target": "reference_met",
                              "preference": "reviewed"}[rule["kind"]]
        result = assess(self.baseline, review)
        self.assertEqual(result["result"], "BLOCKED")
        self.assertIn("ACC-ENV-01", result["blocked"])
        self.assertIn("S1", result["incomplete_profiles"])
        self.assertTrue(any(gap["profile_id"] == "P01-CAMERA" and gap["category"] == "environment"
                            for gap in result["category_blocked"]))

    def test_component_cannot_be_a_flight_permission_review(self):
        self.proposal.update(gate="outdoor", operation_ref="synthetic")
        with self.assertRaisesRegex(Invalid, "PROJECT"):
            assess(self.baseline, self.proposal)


if __name__ == "__main__":
    unittest.main()
