"""Development-only JSON Schema and source-boundary verification."""
import ast
import json
import re
import unittest

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from test_core import NOW, ROOT, SCRIPTS, e, envelope, p, s


class Contracts(unittest.TestCase):
    def test_documented_envelopes_match_runtime(self):
        schemas = ROOT / "skill/rolewisp-career-intelligence/schemas"
        sample = json.loads((ROOT / "skill/rolewisp-career-intelligence/examples/search-input.json").read_text())
        for name, value in (("search-input", sample), ("search-output", p.process(sample)), ("search-output", p.process(envelope([])))):
            with self.subTest(schema=name):
                schema = json.loads((schemas / (name + ".schema.json")).read_text())
                Draft202012Validator.check_schema(schema)
                Draft202012Validator(schema, format_checker=FormatChecker()).validate(value)

    def test_candidate_and_state_schema_contracts(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/candidate-and-state.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        ev = [{"id": "e1", "text": "5 years Python and NY RN licence.", "source": "CV", "status": "declared"}]
        job_out = p.process(envelope())["jobs"][0]
        state_snap = s.run({"version": 1, "action": "snapshot", "now": NOW, "jobs": [job_out]})["state"]
        cand_cases = [
            {"version": 1, "evidence": ev, "claims": [{"text": "5 years Python", "evidence_id": "e1"}]},
            {"version": 1, "action": "audit_claims", "evidence": ev, "claims": [{"text": "5 years Python", "evidence_id": "e1"}]},
            {"version": 1, "action": "gap_map", "evidence": ev, "job": {"title": "Nurse", "company": "Hospital"}, "candidate": {"years": 5}},
            {"version": 1, "action": "review_draft", "evidence": ev, "draft_text": "5 years Python", "claims": [{"text": "5 years Python", "evidence_id": "e1"}]},
            {"version": 1, "action": "interview_brief", "evidence": ev, "job": {"title": "Nurse", "company": "Hospital"}},
        ]
        state_cases = [
            {"version": 1, "action": "snapshot", "now": NOW, "jobs": [job_out], "portals": [{"name": "Hub", "url": "https://hub.example.org/", "scope": "Roles"}]},
            {"version": 1, "action": "event", "now": NOW, "confirmed": True, "state": state_snap, "event": {"id": "ev1", "job_id": job_out["id"], "status": "reviewed"}},
            {"version": 1, "action": "delete_all", "confirmed": True, "state": state_snap},
            {"version": 1, "action": "career_summary", "now": NOW, "state": state_snap, "jobs": [job_out]},
        ]
        for idx, item in enumerate(cand_cases):
            with self.subTest(kind="candidate", idx=idx):
                validator.validate(item)
                self.assertEqual(e.run(item)["version"], 1)
        for idx, item in enumerate(state_cases):
            with self.subTest(kind="state", idx=idx):
                validator.validate(item)
                self.assertEqual(s.run(item)["version"], 1)

    def test_all_local_markdown_links_resolve(self):
        md_files = [
            ROOT / "README.md",
            ROOT / "SECURITY.md",
            ROOT / "CONTRIBUTING.md",
            ROOT / "AGENTS.md",
            ROOT / "CHANGELOG.md",
            ROOT / "submission-zip/UPLOAD_GUIDE.md",
            *sorted((ROOT / "docs").glob("*.md")),
            *sorted((ROOT / "skill/rolewisp-career-intelligence").rglob("*.md")),
        ]
        for file in md_files:
            if not file.exists():
                continue
            for target in re.findall(r"\]\(([^)]+)\)", file.read_text()):
                if "://" in target or target.startswith("#"):
                    continue
                resolved = (file.parent / target.split("#")[0]).resolve()
                self.assertTrue(resolved.is_relative_to(ROOT.resolve()) and resolved.exists(), f"Broken link {target} in {file}")

    def test_every_labelled_pair_has_valid_emitted_contract(self):
        fixture = json.loads((ROOT / "fixtures/dedup-pairs.json").read_text())
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/search-output.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        for pair in fixture["pairs"]:
            with self.subTest(pair=pair["name"]):
                batches = [{"source": source, "status": "complete", "records": [record]} for source, record in zip(pair["sources"], pair["records"])]
                output = p.process({"version": 1, "now": fixture["now"], "batches": batches})
                validator.validate(output)
                self.assertFalse(output["rejected"])
                self.assertTrue(all(job["observations"] and job["field_provenance"] for job in output["jobs"]))

    def test_scripts_have_no_external_io_capabilities(self):
        allowed = {"copy", "csv", "hashlib", "io", "ipaddress", "json", "math", "re", "sys", "unicodedata", "datetime", "urllib.parse", "decimal"}
        for file in SCRIPTS.glob("*.py"):
            with self.subTest(script=file.name):
                tree = ast.parse(file.read_text())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        self.assertTrue(all(n.name in allowed for n in node.names))
                    elif isinstance(node, ast.ImportFrom):
                        self.assertIn(node.module, allowed)
                        self.assertEqual(node.level, 0)
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotIn(node.func.id, {"eval", "exec", "open", "compile", "__import__", "input"})
                self.assertLess(file.stat().st_size, 20000)

    def test_agensi_eight_point_security_preflight(self):
        skill = ROOT / "skill/rolewisp-career-intelligence"
        paths = sorted(p_item for p_item in skill.rglob("*") if p_item.is_file() and "__pycache__" not in p_item.parts)
        self.assertFalse(any(p_item.is_symlink() for p_item in skill.rglob("*")))
        self.assertLessEqual(len(paths), 100)
        header = yaml.safe_load((skill / "SKILL.md").read_text().split("---", 2)[1])
        self.assertEqual(header["name"], skill.name)
        self.assertTrue(1 <= len(header["description"]) <= 1024)
        self.assertTrue(all(isinstance(v, str) for v in header.get("metadata", {}).values()))
        secret = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk_live_|sk-proj-)[A-Za-z0-9_\-]{16,}|\bAKIA[A-Z0-9]{16}\b")
        local_path = re.compile(r"(?:/Users/|/Volumes/|/var/folders/|C:\\Users\\)")
        unverified_provider = re.compile(r"\b(?:indeed|ycombinator):")
        total_chars = 0
        for path in paths:
            rel = path.relative_to(skill).as_posix()
            self.assertIn(path.suffix, {".md", ".json", ".py", ".txt"})
            self.assertFalse(any(part.startswith(".") for part in path.relative_to(skill).parts))
            content = path.read_bytes().decode("utf-8")
            total_chars += len(content)
            self.assertIsNone(secret.search(content), f"secret in {rel}")
            self.assertIsNone(local_path.search(content), f"local path in {rel}")
            self.assertIsNone(unverified_provider.search(content), f"provider id in {rel}")
            if path.suffix == ".json":
                json.loads(content)
            elif path.suffix == ".md":
                for target in re.findall(r"\]\(([^)]+)\)", content):
                    if "://" in target or target.startswith("#"):
                        continue
                    resolved = (path.parent / target.split("#")[0]).resolve()
                    self.assertTrue(resolved.is_relative_to(skill.resolve()) and resolved.is_file(), f"bad skill link {target} in {rel}")
        self.assertLessEqual(total_chars, 6_000_000)


if __name__ == "__main__":
    unittest.main()
