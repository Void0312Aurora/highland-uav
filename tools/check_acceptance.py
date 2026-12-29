#!/usr/bin/env python3
"""Validate layered acceptance reviews; never certify engineering or legal facts."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "config/acceptance-baseline.json"
GATES = ("proposal", "purchase", "bench", "outdoor", "mission")
KINDS = {
    "hard": {"pass", "fail", "pending", "not_applicable"},
    "target": {"reference_met", "reference_not_met", "pending", "not_applicable"},
    "preference": {"reviewed", "pending", "not_applicable"},
}
EVIDENCE = {
    "document", "vendor", "quote", "calculation", "simulation", "inspection",
    "bench", "flight", "official", "private_reference", "decision",
}
LEVELS = {"project", "system", "module", "prototype", "component", "support"}
STATES = {"active", "partial", "planned"}


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def read_json(path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def load_baseline(path=DEFAULT_BASELINE):
    """Load the root manifest plus module/prototype fragments; do not mutate sources.

    Include paths are repository-relative, and fragments only contribute rows.
    The existing fully resolved schema is also accepted for standalone exports.
    """
    manifest = read_json(path)
    require(isinstance(manifest, dict), "baseline must be an object")
    includes = manifest.get("includes", [])
    require(isinstance(includes, list) and all(filled(x) for x in includes),
            "baseline includes must be a list of repository-relative JSON paths")
    profiles = manifest.get("profiles")
    rules = manifest.get("requirements")
    require(isinstance(profiles, list) and isinstance(rules, list),
            "baseline must have profiles and requirements lists")
    base = {k: v for k, v in manifest.items() if k != "includes"}
    base["profiles"], base["requirements"] = list(profiles), list(rules)
    seen = {Path(path).resolve()}
    for ref in includes:
        rel = Path(ref)
        require(not rel.is_absolute() and ".." not in rel.parts and rel.suffix == ".json",
                f"invalid baseline fragment path: {ref}")
        fragment_path = (ROOT / rel).resolve()
        require(fragment_path.is_relative_to(ROOT) and fragment_path not in seen,
                f"duplicate or out-of-repository baseline fragment: {ref}")
        seen.add(fragment_path)
        fragment = read_json(fragment_path)
        require(isinstance(fragment, dict)
                and set(fragment) == {"schema_version", "profiles", "requirements"}
                and fragment["schema_version"] == manifest.get("schema_version"),
                f"invalid fragment schema: {ref}")
        require(isinstance(fragment["profiles"], list) and isinstance(fragment["requirements"], list),
                f"invalid fragment rows: {ref}")
        base["profiles"].extend(fragment["profiles"])
        base["requirements"].extend(fragment["requirements"])
    return base


def check_date(value, label):
    try:
        require(filled(value) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), f"{label}: missing/invalid date")
        date.fromisoformat(value)
    except ValueError as exc:
        raise Invalid(f"{label}: expected YYYY-MM-DD") from exc


def unique_index(rows, label):
    require(isinstance(rows, list), f"{label}: expected a list")
    result = {}
    for row in rows:
        require(isinstance(row, dict) and filled(row.get("id")), f"{label}: missing id")
        rid = row["id"]
        require(rid not in result, f"{label}: duplicate id {rid}")
        result[rid] = row
    return result


def validate_baseline(base):
    require(isinstance(base, dict), "baseline must be an object")
    require("includes" not in base, "unresolved baseline manifest; use load_baseline")
    require(base.get("schema_version") == 1, "unsupported schema_version")
    require(filled(base.get("baseline_id")) and filled(base.get("revision")), "missing baseline id/revision")
    check_date(base.get("as_of"), "baseline as_of")
    require(tuple(base.get("gates", [])) == GATES, "invalid gate order")
    profiles = unique_index(base.get("profiles"), "profiles")
    rules = unique_index(base.get("requirements"), "requirements")
    roots = [p for p in profiles.values() if p.get("parent") is None]
    require(len(roots) == 1 and roots[0]["id"] == "PROJECT", "one PROJECT root is required")
    require(profiles["PROJECT"].get("level") == "project", "PROJECT level must be project")
    for pid, profile in profiles.items():
        require(profile.get("level") in LEVELS, f"{pid}: invalid level")
        require(profile.get("state") in STATES, f"{pid}: invalid state")
        require(filled(profile.get("title")) and filled(profile.get("scope_note")), f"{pid}: missing title/scope_note")
        parent = profile.get("parent")
        require(parent is None or parent in profiles, f"{pid}: unknown parent")
        seen = {pid}
        while parent is not None:
            require(parent in profiles and parent not in seen, f"{pid}: invalid/cyclic hierarchy")
            seen.add(parent)
            parent = profiles[parent].get("parent")
        inherited = profile.get("inherits")
        require(isinstance(inherited, list) and all(isinstance(i, str) for i in inherited),
                f"{pid}: inherits must be a list of requirement ids")
        require(len(set(inherited)) == len(inherited) and set(inherited) <= rules.keys(),
                f"{pid}: unknown or duplicate inherited requirement")
        require(all(rules[i].get("owner") != pid for i in inherited), f"{pid}: cannot inherit own rule")
        owned = [r for r in rules.values() if r.get("owner") == pid]
        if profile["state"] == "planned":
            require(not owned and not inherited, f"{pid}: planned profile has actual requirements; update state")
        if profile["state"] == "active":
            require(bool(owned), f"{pid}: active profile needs local requirements")
        if profile["state"] != "planned":
            require(not any(profiles[x]["state"] == "planned" for x in seen - {pid}),
                    f"{pid}: defined profile under planned ancestor")
    for rid, rule in rules.items():
        require(rid.startswith("ACC-"), f"{rid}: requirement id must start with ACC-")
        require(rule.get("owner") in profiles, f"{rid}: unknown owner")
        require(rule.get("kind") in KINDS and rule.get("due_gate") in GATES, f"{rid}: invalid kind/gate")
        for field in ("title", "acceptance", "verification"):
            require(filled(rule.get(field)), f"{rid}: missing {field}")
        require(type(rule.get("conditional")) is bool and type(rule.get("cascade")) is bool,
                f"{rid}: conditional/cascade must be boolean")
        require(not rule["cascade"] or rule["owner"] == "PROJECT", f"{rid}: only project rules may cascade globally")
        refs = rule.get("sources")
        require(isinstance(refs, list) and bool(refs) and all(filled(x) for x in refs), f"{rid}: missing sources")
        for ref in refs:
            if not ref.startswith(("https://", "http://")):
                require((ROOT / ref.split("#", 1)[0]).is_file(), f"{rid}: missing source file {ref}")
        if rule["kind"] == "target":
            require("reference_target" in rule, f"{rid}: specify reference_target (null if unknown)")
        types = rule.get("pass_evidence_any", [])
        require(isinstance(types, list) and all(isinstance(t, str) and t in EVIDENCE for t in types),
                f"{rid}: invalid pass_evidence_any")
        require(rule["kind"] == "hard" or not types, f"{rid}: pass evidence condition only for hard rules")
    return profiles, rules


def subtree(profiles, pid):
    """Includes the selected profile and all its children; no omitted component."""
    require(pid in profiles, f"unknown profile {pid}")
    included = {pid}
    while True:
        additions = {p["id"] for p in profiles.values() if p["parent"] in included} - included
        if not additions:
            return included
        included.update(additions)


def effective_rules(base, pid):
    profiles, rules = validate_baseline(base)
    included = subtree(profiles, pid)
    inherited = {rid for p in included for rid in profiles[p]["inherits"]}
    selected = [r for r in rules.values()
                if r["cascade"] or r["owner"] in included or r["id"] in inherited]
    return profiles, included, selected


def template(base, pid, gate, config_id):
    require(gate in GATES and filled(config_id), "invalid gate/configuration id")
    _, _, rules = effective_rules(base, pid)
    return {
        "baseline_id": base["baseline_id"], "baseline_revision": base["revision"],
        "configuration_id": config_id, "profile_id": pid, "gate": gate,
        "review_date": "", "configuration_refs": [],
        "limitations": "", "operation_ref": "",
        "items": [
            {"id": r["id"], "status": "pending", "rationale": "", "evidence": [],
             "next_action": ""}
            for r in rules
        ],
    }


def assess(base, review):
    """Return declared review result plus outstanding requirements; no claims of real proof."""
    require(isinstance(review, dict), "review must be an object")
    require(review.get("baseline_id") == base["baseline_id"]
            and review.get("baseline_revision") == base["revision"],
            "review baseline id/revision mismatch; regenerate and reassess")
    for field in ("configuration_id", "profile_id", "limitations"):
        require(filled(review.get(field)), f"review: missing {field}")
    gate, pid = review.get("gate"), review["profile_id"]
    require(gate in GATES, "review: invalid gate")
    check_date(review.get("review_date"), "review_date")
    require(review["review_date"] >= base["as_of"], "review predates baseline")
    refs = review.get("configuration_refs")
    require(isinstance(refs, list) and bool(refs) and all(filled(x) for x in refs),
            "review: configuration_refs required")
    if gate in {"outdoor", "mission"}:
        require(pid == "PROJECT", "outdoor/mission require PROJECT, not a subprofile")
        require(filled(review.get("operation_ref")), "outdoor/mission require specific operation_ref")
    profiles, included, selected = effective_rules(base, pid)
    items = unique_index(review.get("items"), "review items")
    expected = {r["id"] for r in selected}
    require(items.keys() == expected,
            f"coverage mismatch: missing={sorted(expected - items.keys())}, unexpected={sorted(items.keys() - expected)}")
    incomplete = sorted(p for p in included if profiles[p]["state"] != "active")
    blocked, failed, deferred, targets = [], [], [], []
    for rule in selected:
        rid, kind = rule["id"], rule["kind"]
        item = items[rid]
        status = item.get("status")
        require(status in KINDS[kind], f"{rid}: invalid {kind} status {status}")
        require(filled(item.get("rationale")), f"{rid}: missing rationale")
        evidence = item.get("evidence")
        require(isinstance(evidence, list), f"{rid}: evidence must be a list")
        for ev in evidence:
            require(isinstance(ev, dict) and ev.get("type") in EVIDENCE and filled(ev.get("ref")),
                    f"{rid}: evidence requires supported type and nonempty ref")
        if status != "pending":
            require(bool(evidence), f"{rid}: status {status} requires evidence")
        if status == "not_applicable":
            require(rule["conditional"], f"{rid}: not_applicable is not allowed")
        if status == "pass" and rule.get("pass_evidence_any"):
            require(bool(set(rule["pass_evidence_any"]) & {ev["type"] for ev in evidence}),
                    f"{rid}: pass requires declared evidence type {rule['pass_evidence_any']}")
        if status in {"pending", "fail", "reference_met", "reference_not_met"}:
            require(filled(item.get("next_action")), f"{rid}: missing next_action")
        due = GATES.index(rule["due_gate"]) <= GATES.index(gate)
        if status == "fail":
            failed.append(rid)  # Known hard non-compliance cannot be hidden in a future gate.
        elif kind == "target" and status != "not_applicable":
            targets.append(rid)  # A reference comparison never freezes a target.
            if gate == "mission":
                blocked.append(rid)
            else:
                deferred.append(rid)
        elif status == "pending":
            (blocked if due else deferred).append(rid)
    result = ("FAILED" if failed else "BLOCKED" if blocked or incomplete
              else "CONDITIONAL" if deferred else "PASS")
    return {
        "result": result, "profile": pid, "gate": gate, "configuration_id": review["configuration_id"],
        "profiles": sorted(included), "incomplete_profiles": incomplete,
        "covered_requirements": len(expected), "blocked": blocked, "failed": failed,
        "deferred": deferred, "unresolved_targets": targets,
        "status_counts": dict(Counter(item["status"] for item in items.values())),
    }


def profile_tree(profiles, pid="PROJECT", depth=0):
    """Render the hierarchy in natural ID order, independent of fragment order."""
    yield depth, profiles[pid]
    children = sorted(
        (p["id"] for p in profiles.values() if p["parent"] == pid),
        key=lambda value: re.sub(r"\d+", lambda m: m.group().zfill(8), value),
    )
    for child in children:
        yield from profile_tree(profiles, child, depth + 1)


def print_assessment(result, base):
    _, rules = validate_baseline(base)
    print(f"{result['result']} | {result['profile']} / {result['gate']} | {result['configuration_id']}")
    print(f"Coverage: {result['covered_requirements']} requirements across included profiles and inherited rules; "
          f"subtree profiles: {', '.join(result['profiles'])}")
    print("Declared statuses:", json.dumps(result["status_counts"], ensure_ascii=False))
    if result["incomplete_profiles"]:
        print("Profiles not fully defined:", ", ".join(result["incomplete_profiles"]))
    for label, key in (("Blocking now", "blocked"), ("Hard failures", "failed"), ("Deferred/targets", "deferred")):
        ids = result[key]
        if ids:
            print(f"{label} ({len(ids)}):")
            for rid in ids:
                print(f"  {rid} [{rules[rid]['due_gate']}] {rules[rid]['title']}")
    print("Internal review logic only; no verification of actual measurements, authority or flight permission.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", nargs="?", type=Path)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--template", nargs=2, metavar=("PROFILE", "GATE"))
    parser.add_argument("--configuration-id")
    parser.add_argument("--resolved", action="store_true", help="emit the validated, fully merged baseline JSON")
    args = parser.parse_args()
    try:
        base = load_baseline(args.baseline)
        profiles, rules = validate_baseline(base)
        if args.resolved:
            require(args.review is None and args.template is None, "--resolved cannot be combined with a review or template")
            print(json.dumps(base, ensure_ascii=False, indent=2))
            return 0
        if args.template:
            require(args.review is None, "template and review are mutually exclusive")
            require(filled(args.configuration_id), "--template requires --configuration-id")
            print(json.dumps(template(base, *args.template, args.configuration_id), ensure_ascii=False, indent=2))
            return 0
        if args.review:
            result = assess(base, read_json(args.review))
            print_assessment(result, base)
            return 1 if result["result"] in {"FAILED", "BLOCKED"} else 0
        print(f"VALID {base['baseline_id']} v{base['revision']} — {len(rules)} requirements, {len(profiles)} profiles")
        for depth, p in profile_tree(profiles):
            owned = sum(r["owner"] == p["id"] for r in rules.values())
            label = "  " * depth + p["id"]
            print(f"  {label:20} {p['state']:8} local={owned:2} {p['title']}")
        return 0
    except (Invalid, OSError, ValueError, TypeError, KeyError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
