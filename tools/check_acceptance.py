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
CATEGORY_IDS = (
    "functionality", "performance", "compatibility", "economics", "resources",
    "reliability", "environment", "safety", "compliance", "maintainability",
    "extensibility",
)
CATEGORY_STATES = {"defined", "not_started", "not_applicable"}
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


def rule_categories(rule):
    """Primary dimension plus genuinely cross-cutting dimensions, not extra rules."""
    return (rule["category"], *rule.get("related_categories", []))


def direct_category_rules(profiles, rules, pid, category):
    """One object's rules only (its own, explicit inheritance, and global cascades).

    Child rules count in a combined stage review, but cannot establish the
    parent's separate category definition by themselves.
    """
    inherited = set(profiles[pid]["inherits"])
    return [
        rid for rid, rule in rules.items()
        if category in rule_categories(rule)
        and (rule["owner"] == pid or rid in inherited or rule["cascade"])
    ]


def check_sources(refs, label):
    require(isinstance(refs, list) and bool(refs) and all(filled(x) for x in refs),
            f"{label}: missing sources")
    for ref in refs:
        if not ref.startswith(("https://", "http://")):
            require((ROOT / ref.split("#", 1)[0]).is_file(), f"{label}: missing source file {ref}")


def validate_baseline(base):
    require(isinstance(base, dict), "baseline must be an object")
    require("includes" not in base, "unresolved baseline manifest; use load_baseline")
    require(base.get("schema_version") == 2, "unsupported schema_version; use the categorized baseline")
    require(filled(base.get("baseline_id")) and filled(base.get("revision")), "missing baseline id/revision")
    check_date(base.get("as_of"), "baseline as_of")
    require(tuple(base.get("gates", [])) == GATES, "invalid gate order")
    categories = unique_index(base.get("categories"), "categories")
    require(tuple(categories) == CATEGORY_IDS, "invalid category catalog/order")
    for cid, category in categories.items():
        require(filled(category.get("title")) and filled(category.get("definition")),
                f"{cid}: missing category title/definition")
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
        require(isinstance(rule.get("category"), str) and rule["category"] in categories,
                f"{rid}: unknown or missing primary category")
        related = rule.get("related_categories", [])
        require(isinstance(related, list) and all(isinstance(c, str) and c in categories for c in related),
                f"{rid}: invalid related_categories")
        require(len(set(related)) == len(related) and rule["category"] not in related,
                f"{rid}: duplicate category")
        for field in ("title", "acceptance", "verification"):
            require(filled(rule.get(field)), f"{rid}: missing {field}")
        require(type(rule.get("conditional")) is bool and type(rule.get("cascade")) is bool,
                f"{rid}: conditional/cascade must be boolean")
        require(not rule["cascade"] or rule["owner"] == "PROJECT", f"{rid}: only project rules may cascade globally")
        check_sources(rule.get("sources"), rid)
        if rule["kind"] == "target":
            require("reference_target" in rule, f"{rid}: specify reference_target (null if unknown)")
        types = rule.get("pass_evidence_any", [])
        require(isinstance(types, list) and all(isinstance(t, str) and t in EVIDENCE for t in types),
                f"{rid}: invalid pass_evidence_any")
        require(rule["kind"] == "hard" or not types, f"{rid}: pass evidence condition only for hard rules")
    for pid, profile in profiles.items():
        coverage = profile.get("category_coverage", {})
        require(isinstance(coverage, dict) and set(coverage) <= categories.keys(),
                f"{pid}: invalid category_coverage")
        if profile["state"] == "active":
            require(coverage.keys() == categories.keys(),
                    f"{pid}: incomplete category coverage; missing={sorted(categories.keys() - coverage.keys())}")
        if profile["state"] == "planned":
            require(not coverage, f"{pid}: planned profile has reviewed categories; update state")
        for cid, entry in coverage.items():
            label = f"{pid}/{cid}"
            require(isinstance(entry, dict) and isinstance(entry.get("state"), str)
                    and entry["state"] in CATEGORY_STATES,
                    f"{label}: invalid category state")
            require(filled(entry.get("rationale")), f"{label}: missing category rationale")
            state = entry["state"]
            keys = {
                "defined": {"state", "rationale"},
                "not_started": {"state", "rationale", "due_gate", "next_action"},
                "not_applicable": {"state", "rationale", "revisit_when", "sources"},
            }[state]
            require(set(entry) == keys, f"{label}: unexpected or missing category fields")
            matching = direct_category_rules(profiles, rules, pid, cid)
            if state == "defined":
                require(bool(matching), f"{label}: defined category needs a local or inherited matching requirement")
            else:
                # A category label must never hide an existing applicable rule,
                # including unconditional project safety/compliance constraints.
                require(not matching, f"{label}: {state} cannot hide existing requirements {matching}")
            if state == "not_started":
                require(entry.get("due_gate") in GATES and filled(entry.get("next_action")),
                        f"{label}: not_started requires due_gate and next_action")
            if state == "not_applicable":
                require(filled(entry.get("revisit_when")),
                        f"{label}: not_applicable requires revisit_when")
                check_sources(entry.get("sources"), label)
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


def _category_rows(profiles, rules, included):
    rows = []
    for pid in sorted(included):
        coverage = profiles[pid].get("category_coverage", {})
        for cid in CATEGORY_IDS:
            entry = coverage.get(cid)
            if entry is None:
                # Unreviewed planned/partial profile. Existing tagged rules still
                # apply; never infer non-applicability or a completed category.
                entry = {
                    "state": "not_started",
                    "rationale": "本对象尚未逐类审查；已有适用条目仍有效。",
                    "next_action": "开展该对象时完成本类别审查并建立适用要求。",
                }
            rows.append({
                **entry,
                "profile_id": pid, "category": cid,
                "explicit": cid in coverage,
                "rule_ids": direct_category_rules(profiles, rules, pid, cid),
            })
    return rows


def category_rows(base, pid):
    """Definition coverage, distinct from the test/status of individual rules."""
    profiles, rules = validate_baseline(base)
    return _category_rows(profiles, rules, subtree(profiles, pid))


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
    coverage = _category_rows(profiles, {r["id"]: r for r in base["requirements"]}, included)
    category_blocked, category_deferred = [], []
    for row in coverage:
        if row["state"] == "not_started" and row["explicit"]:
            gap = {key: row[key] for key in ("profile_id", "category", "due_gate", "next_action")}
            due = GATES.index(row["due_gate"]) <= GATES.index(gate)
            (category_blocked if due else category_deferred).append(gap)
    # Review status of individual items and completeness of the category
    # definitions are separate. A future unresolved dimension is not a pass.
    result = ("FAILED" if failed else "BLOCKED" if blocked or incomplete or category_blocked
              else "CONDITIONAL" if deferred or category_deferred else "PASS")
    return {
        "result": result, "profile": pid, "gate": gate, "configuration_id": review["configuration_id"],
        "profiles": sorted(included), "incomplete_profiles": incomplete,
        "covered_requirements": len(expected), "blocked": blocked, "failed": failed,
        "deferred": deferred, "unresolved_targets": targets,
        "status_counts": dict(Counter(item["status"] for item in items.values())),
        "category_counts": dict(Counter(row["state"] for row in coverage)),
        "category_unreviewed": sum(not row["explicit"] for row in coverage),
        "category_blocked": category_blocked,
        "category_deferred": category_deferred,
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
    print("Category definitions (not test results):",
          json.dumps(result["category_counts"], ensure_ascii=False))
    if result["category_unreviewed"]:
        print(f"  Not yet explicitly audited: {result['category_unreviewed']} profile/category pairs")
    if result["incomplete_profiles"]:
        print("Profiles not fully defined:", ", ".join(result["incomplete_profiles"]))
    for label, key in (("Blocking now", "blocked"), ("Hard failures", "failed"), ("Deferred/targets", "deferred")):
        ids = result[key]
        if ids:
            print(f"{label} ({len(ids)}):")
            for rid in ids:
                print(f"  {rid} [{rules[rid]['due_gate']}] {rules[rid]['title']}")
    titles = {c["id"]: c["title"] for c in base["categories"]}
    for label, key in (("Category definitions blocking now", "category_blocked"),
                       ("Category definitions deferred", "category_deferred")):
        gaps = result[key]
        if gaps:
            print(f"{label} ({len(gaps)}):")
            for gap in gaps:
                print(f"  {gap['profile_id']}/{titles[gap['category']]} [{gap['due_gate']}] {gap['next_action']}")
    print("Internal review logic only; no verification of actual measurements, authority or flight permission.")


def print_categories(base, pid):
    titles = {c["id"]: c["title"] for c in base["categories"]}
    rows = category_rows(base, pid)
    for profile_id in sorted({row["profile_id"] for row in rows}):
        group = [row for row in rows if row["profile_id"] == profile_id]
        print(f"{profile_id} | {json.dumps(dict(Counter(r['state'] for r in group)), ensure_ascii=False)}")
        for row in group:
            print(f"  {titles[row['category']]}: {row['state']}"
                  f"{' (未逐类审查)' if not row['explicit'] else ''}")
            if row["rule_ids"]:
                print("    ACC:", ", ".join(row["rule_ids"]))
            print(f"    {row['rationale']}")
            if row["state"] == "not_started" and row["explicit"]:
                print(f"    最迟 {row['due_gate']}: {row['next_action']}")
            if row["state"] == "not_applicable":
                print(f"    重审条件: {row['revisit_when']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", nargs="?", type=Path)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--template", nargs=2, metavar=("PROFILE", "GATE"))
    parser.add_argument("--configuration-id")
    parser.add_argument("--resolved", action="store_true", help="emit the validated, fully merged baseline JSON")
    parser.add_argument("--categories", metavar="PROFILE", help="show category definitions for a profile and its children")
    args = parser.parse_args()
    try:
        base = load_baseline(args.baseline)
        profiles, rules = validate_baseline(base)
        require(sum(bool(x) for x in (args.review, args.resolved, args.template, args.categories)) <= 1,
                "review, --resolved, --template and --categories are mutually exclusive")
        if args.categories:
            print_categories(base, args.categories)
            return 0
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
        print(f"VALID {base['baseline_id']} v{base['revision']} — {len(rules)} requirements, {len(profiles)} profiles, {len(base['categories'])} categories")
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
