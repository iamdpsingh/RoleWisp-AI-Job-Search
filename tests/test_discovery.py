"""General occupations, source-independent plans, and public lead separation."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from test_core import NOW, ROOT, SCRIPTS, module, p

d = module("discover_opportunities")


def lead(**changes):
    value = {"url": "https://careers.example.com/nurse-123", "application_url": "https://careers.example.com/nurse-123/apply",
             "company": "Example Hospital", "title": "Registered Nurse", "location": "India",
             "kind": "vacancy", "authority": "employer_verified", "authority_note": "Inspected employer career page linking this posting",
             "page_state": "open", "source_text": "Registered Nurse. Applications open. Apply using this posting.",
             "quote": "Applications open.", "checked_at": NOW}
    value.update(changes)
    return value


def triage(leads, **changes):
    return d.run({"version": 1, "action": "triage", "now": NOW, "leads": leads, **changes})


class Discovery(unittest.TestCase):
    def test_default_public_plan_does_not_request_unselected_managed_sources(self):
        plan = d.run({"version": 1, "action": "plan", "roles": ["Nurse"], "capabilities": ["web_search", "public_fetch"]})
        self.assertTrue(plan["steps"])
        self.assertFalse(any(step["channel"] == "managed_search" for step in plan["steps"]))

    def test_documented_discovery_contract(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        inputs = [{"version": 1, "action": "plan", "roles": ["Nurse", "Accountant"], "approved_aliases": []}, {"version": 1, "action": "triage", "now": NOW, "leads": [lead()]}]
        for item in inputs:
            validator.validate(item)
            self.assertEqual(d.run(item)["version"], 1)

    def test_any_occupation_and_no_required_board(self):
        for role in ("Registered Nurse", "Mechanical Engineer", "Boulanger", "会計士"):
            with self.subTest(role=role):
                out = d.run({"version": 1, "action": "plan", "roles": [role], "locations": ["India"], "capabilities": ["web_search", "public_fetch"]})
                self.assertTrue(any(step["available"] for step in out["steps"]))
                self.assertTrue(all(role in step["query"] for step in out["steps"]))
                self.assertFalse(out["paid_calls_authorised"])
                self.assertFalse(out["exhaustive"])
                self.assertTrue(all("indeed" not in step["query"] and "ycombinator" not in step["query"] for step in out["steps"]))

    def test_bounds_and_unplanned_roles(self):
        out = d.run({"version": 1, "action": "plan", "roles": ["Teacher", "Nurse", "Accountant"], "max_queries": 2, "max_pages": 4})
        self.assertEqual(len(out["steps"]), 2)
        self.assertEqual(out["unplanned_roles"], ["Accountant"])
        self.assertFalse(any(step["available"] for step in out["steps"]))
        with self.assertRaises(ValueError):
            d.run({"version": 1, "action": "plan", "roles": ["Teacher"], "max_queries": 21})

    def test_small_cap_covers_both_roles_and_available_channel(self):
        plan = d.run({"version": 1, "action": "plan", "roles": ["Nurse", "Accountant"], "max_queries": 2, "capabilities": ["web_search"]})
        self.assertEqual({step["role"] for step in plan["steps"]}, {"Nurse", "Accountant"})
        managed = d.run({"version": 1, "action": "plan", "roles": ["Teacher"], "max_queries": 1, "capabilities": ["managed_tools"]})
        self.assertEqual(managed["steps"][0]["channel"], "managed_search")
        self.assertTrue(managed["steps"][0]["available"])

    def test_verified_employer_seed_is_not_fixed_vendor(self):
        out = d.run({"version": 1, "action": "plan", "roles": ["Nurse"], "employers": [{"name": "Hospital", "careers_url": "https://hospital.example.com/careers"}]})
        self.assertIn("site:hospital.example.com", out["steps"][0]["query"])

    def test_signal_pool_closed_not_open_jobs(self):
        out = triage([lead(), lead(kind="hiring_signal", page_state="unknown"), lead(kind="talent_pool", page_state="unknown"), lead(url="https://example.com/old", page_state="closed")])
        self.assertEqual(out["counts"]["source_backed_vacancy"], 1)
        self.assertEqual(out["counts"]["hiring_signal"], 1)
        self.assertEqual(out["counts"]["talent_pool"], 1)
        self.assertEqual(out["counts"]["closed"], 1)
        self.assertEqual(len(out["processing_batch"]["records"]), 1)

    def test_unverified_authority_route_and_stale_check(self):
        for change in ({"authority": "third_party"}, {"authority_note": None}, {"application_url": None}, {"title": None}, {"page_state": "unknown"}, {"checked_at": "2026-11-01T00:00:00Z"}):
            with self.subTest(change=change):
                out = triage([lead(**change)])
                self.assertEqual(out["counts"]["unverified_lead"], 1)
                self.assertFalse(out["processing_batch"]["records"])

    def test_conflicting_open_closed_never_promoted(self):
        out = triage([lead(), lead(page_state="closed")])
        self.assertEqual(out["counts"]["unverified_lead"], 2)
        self.assertFalse(out["processing_batch"]["records"])

    def test_board_overlap_is_sample_only(self):
        out = triage([lead()], board_urls_in_run=["https://board.example.com/another"], previous_urls=[lead()["url"] + "?utm_source=test"])
        item = out["leads"][0]
        self.assertEqual(item["board_sample_relation"], "not_seen_in_this_run_board_sample")
        self.assertTrue(item["previously_seen"])
        self.assertNotIn("hidden", item)

    def test_triage_to_ranking_does_not_invent_eligibility(self):
        result = triage([lead()])
        out = p.process({"version": 1, "now": NOW, "requirements": {"country": "IN", "titles": ["Nurse"]}, "batches": [result["processing_batch"]]})
        self.assertFalse(out["rejected"])
        self.assertEqual(out["jobs"][0]["eligibility"], "potentially_eligible")
        self.assertEqual(out["jobs"][0]["facts"], {})
        self.assertFalse(out["search_complete"])

    def test_public_email_only_vacancy_is_supported_without_sending(self):
        item = lead(application_url=None, application_method="public_email", source_text="Applications open. Email careers@example.com to apply.", application_quote="Email careers@example.com to apply.")
        out = triage([item])
        self.assertEqual(out["counts"]["source_backed_vacancy"], 1)
        self.assertIsNone(out["processing_batch"]["records"][0]["application_url"])
        bad = triage([item | {"application_quote": "Send private details elsewhere"}])
        self.assertEqual(len(bad["rejected"]), 1)

    def test_unsafe_missing_and_future_evidence(self):
        for change in ({"url": "https://127.0.0.1/a"}, {"quote": "invented"}, {"checked_at": "2027-01-01T00:00:00Z"}, {"url": "file:///etc/passwd"}):
            with self.subTest(change=change):
                self.assertEqual(len(triage([lead(**change)])["rejected"]), 1)

    def test_alone_script_and_no_network_or_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "one.py"
            script.write_bytes((SCRIPTS / "discover_opportunities.py").read_bytes())
            data = {"version": 1, "action": "plan", "roles": ["Accountant"]}
            result = subprocess.run([sys.executable, "-I", str(script)], check=False, input=json.dumps(data), text=True, capture_output=True, cwd=tmp, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("steps", json.loads(result.stdout))
            self.assertEqual([f.name for f in Path(tmp).iterdir()], ["one.py"])

    def test_plan_with_exclude_domains_and_new_channels(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        req = {"version": 1, "action": "plan", "roles": ["Environmental Engineer"], "locations": ["United States"],
               "capabilities": ["web_search", "public_fetch"], "channels": ["niche_portals", "community_hiring"],
               "exclude_domains": ["example-mega.com", "Board.Example.Net"], "max_queries": 4, "max_pages": 10}
        validator.validate(req)
        out = d.run(req)
        self.assertEqual(out["excluded_domains"], ["example-mega.com", "board.example.net"])
        self.assertTrue(all("-site:example-mega.com -site:board.example.net" in s["query"] for s in out["steps"]))
        self.assertEqual({s["channel"] for s in out["steps"]}, {"niche_portals", "community_hiring"})
        for bad in ("https://example.com", "127.0.0.1", "host.local", "bad domain"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                d.run(req | {"exclude_domains": [bad]})

    def test_expand_two_hop_targets_and_bounds(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        req = {"version": 1, "action": "expand", "roles": ["Registered Nurse", "Accountant"], "locations": ["United States"],
               "capabilities": ["web_search", "public_fetch"], "remaining_queries": 3, "remaining_pages": 8,
               "discovered_portals": [{"name": "Regional Nursing Board", "url": "https://nursing.example.org/jobs", "category": "association"}],
               "discovered_employers": [{"name": "Civic Water", "url": "https://civicwater.example.org/careers"}, {"name": "Extra Org", "url": "https://extra.example.org/jobs"}]}
        validator.validate(req)
        out = d.run(req)
        self.assertEqual(out["action"], "expand")
        self.assertEqual(len(out["steps"]), 3)
        self.assertEqual(out["steps"][0]["channel"], "niche_portal_hop")
        self.assertIn("site:nursing.example.org", out["steps"][0]["query"])
        self.assertEqual(out["steps"][1]["channel"], "employer_hop")
        self.assertEqual(out["unplanned_targets"], [])
        self.assertFalse(out["paid_calls_authorised"])
        tight = d.run(req | {"remaining_queries": 2})
        self.assertEqual(tight["unplanned_targets"], ["https://extra.example.org/jobs"])
        with self.assertRaises(ValueError):
            d.run(req | {"discovered_portals": [{"name": "Bad", "url": "https://127.0.0.1/x"}], "discovered_employers": []})

    def test_triage_discovered_portals_and_discovery_channel(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        payload = {
            "version": 1, "action": "triage", "now": NOW,
            "leads": [lead(discovery_channel="niche_portal")],
            "discovered_portals": [
                {"name": "Specialist Hub", "url": "https://hub.example.org/careers?utm_source=x", "scope": "Regional environmental engineering roles",
                 "category": "association", "checked_at": NOW, "source_text": "Specialist Hub regional environmental engineering job board.", "quote": "regional environmental engineering job board."},
                {"name": "Broken Portal", "url": "https://bad.example.org/p", "scope": "Bad", "checked_at": NOW, "source_text": "No match", "quote": "Absent quote"},
            ],
        }
        validator.validate(payload)
        out = d.run(payload)
        self.assertEqual(out["channel_counts"], {"niche_portal": 1})
        self.assertEqual(out["leads"][0]["discovery_channel"], "niche_portal")
        self.assertEqual(out["leads"][0]["source_host"], "careers.example.com")
        self.assertEqual(len(out["discovered_portals"]), 1)
        self.assertEqual(out["discovered_portals"][0]["url"], "https://hub.example.org/careers")
        self.assertEqual(out["discovered_portals"][0]["status"], "verified")
        self.assertEqual(len(out["rejected_portals"]), 1)

    def test_expand_role_pinning(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        req = {
            "version": 1, "action": "expand",
            "roles": ["Environmental Engineer", "Registered Nurse"],
            "locations": ["United States"],
            "capabilities": ["web_search", "public_fetch"],
            "discovered_portals": [
                {"name": "Nurse Assoc", "url": "https://nursing.example.org/jobs", "category": "nursing_association", "role": "Registered Nurse"},
                {"name": "Eco Hub", "url": "https://eco.example.org/jobs", "category": "niche_sector_board"},
            ],
            "remaining_queries": 4,
            "remaining_pages": 8,
        }
        validator.validate(req)
        out = d.run(req)
        nurse_steps = [s for s in out["steps"] if s["target_host"] == "nursing.example.org"]
        eco_steps = [s for s in out["steps"] if s["target_host"] == "eco.example.org"]
        self.assertEqual(len(nurse_steps), 1)
        self.assertEqual(nurse_steps[0]["role"], "Registered Nurse")
        self.assertEqual([s["role"] for s in eco_steps], ["Environmental Engineer", "Registered Nurse"])


if __name__ == "__main__":
    unittest.main()
