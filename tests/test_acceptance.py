"""Tests exercise review logic with synthetic cases, not claimed device measurements."""
import copy
import json
import tempfile
from pathlib import Path
import unittest

from tools.check_acceptance import (
    ROOT, DEFAULT_BASELINE, Invalid, assess, effective_rules, load_baseline, read_json,
    template, validate_baseline,
)


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.baseline = load_baseline(DEFAULT_BASELINE)
        self.proposal = read_json(ROOT / "data/acceptance/p01-proposal.json")

    def item(self, review, rid):
        return next(x for x in review["items"] if x["id"] == rid)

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

    def test_component_can_be_reviewed_independently(self):
        _, included, rules = effective_rules(self.baseline, "P01-BOARD")
        ids = {r["id"] for r in rules}
        self.assertEqual(included, {"P01-BOARD"})
        self.assertIn("ACC-PRJ-02", ids)
        self.assertIn("ACC-CAM-08", ids)
        self.assertIn("ACC-DEV-BOARD-03", ids)
        self.assertNotIn("ACC-DEV-CAM-03", ids)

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
            item.update(rationale="synthetic", next_action="synthetic",
                        evidence=[{"type": "bench", "ref": "synthetic"}])
            item["status"] = {"hard": "pass", "target": "reference_met",
                              "preference": "reviewed"}[rule["kind"]]
        result = assess(self.baseline, review)
        self.assertEqual(result["result"], "BLOCKED")
        self.assertIn("ACC-ENV-01", result["blocked"])
        self.assertIn("S1", result["incomplete_profiles"])

    def test_component_cannot_be_a_flight_permission_review(self):
        self.proposal.update(gate="outdoor", operation_ref="synthetic")
        with self.assertRaisesRegex(Invalid, "PROJECT"):
            assess(self.baseline, self.proposal)


if __name__ == "__main__":
    unittest.main()
