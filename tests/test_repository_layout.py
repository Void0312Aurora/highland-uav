"""Keep project navigation and local file references working after moves."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

from tools.check_acceptance import ROOT, DEFAULT_BASELINE, load_baseline, read_json


class RepositoryLayoutTests(unittest.TestCase):
    def test_local_markdown_links_exist(self):
        docs = [ROOT / "README.md", ROOT / "AGENTS.md"]
        for section in ("docs", "config", "systems", "prototypes", "hardware", "data"):
            docs.extend((ROOT / section).rglob("*.md"))
        for path in docs:
            if any(part in {"private", "raw", "__pycache__"} for part in path.relative_to(ROOT).parts):
                continue
            for link in re.findall(r"\]\(([^\s()]+)\)", path.read_text(encoding="utf-8")):
                parsed = urlsplit(link)
                if parsed.scheme or not parsed.path or link.startswith("//"):
                    continue
                target = path.parent / unquote(parsed.path)
                with self.subTest(document=path.relative_to(ROOT), link=link):
                    self.assertTrue(target.exists(), f"missing target: {target}")

    def test_baseline_and_current_review_local_references(self):
        baseline = load_baseline(DEFAULT_BASELINE)
        reviews = [read_json(ROOT / "data/acceptance" / filename)
                   for filename in ("p01-proposal.json", "p01-purchase.json",
                                    "p02-proposal.json", "p02-bench.json")]
        refs = [
            ref for profile in baseline["profiles"]
            if (ref := profile.get("configuration_ref"))
        ]
        refs += [ref for rule in baseline["requirements"] for ref in rule["sources"]]
        refs += [ref for profile in baseline["profiles"]
                 for entry in profile.get("category_coverage", {}).values()
                 for ref in entry.get("sources", [])]
        for review in reviews:
            refs += review["configuration_refs"]
            refs += [e["ref"] for item in review["items"] for e in item["evidence"]]
        for ref in set(refs):
            parsed = urlsplit(ref)
            if parsed.scheme:
                continue
            with self.subTest(ref=ref):
                self.assertTrue((ROOT / unquote(parsed.path)).is_file())

    def test_m7_models_run_from_another_working_directory(self):
        module = ROOT / "systems/s4-photography/m7-camera"
        with tempfile.TemporaryDirectory() as cwd:
            for script in sorted((module / "simulation").glob("*_tradeoffs.py")):
                with self.subTest(script=script.name):
                    completed = subprocess.run(
                        [sys.executable, str(script)], cwd=cwd,
                        capture_output=True, text=True, timeout=20,
                    )
                    self.assertEqual(completed.returncode, 0, completed.stderr)
                    self.assertTrue(completed.stdout.strip())


if __name__ == "__main__":
    unittest.main()
