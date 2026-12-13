"""Frozen real-page observations, replayed offline without network access."""
import json
import unittest

from jsonschema import Draft202012Validator, FormatChecker
from test_core import ROOT, module, p

d = module("discover_opportunities")
f = module("finish_search")
s = module("local_state")


class PublicReplay(unittest.TestCase):
    def setUp(self):
        path = ROOT / "evaluation/public-e2e"
        self.evidence = json.loads((path / "observations.json").read_text())
        self.activity = json.loads((path / "activity.json").read_text())
        self.plan = d.run(json.loads((path / "plan-input.json").read_text()))
        self.scenarios = json.loads((path / "scenarios.json").read_text())

    def test_real_page_record_contract_and_false_merge_prevention(self):
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(self.evidence)
        triage = d.run(self.evidence)
        self.assertEqual(triage["counts"]["source_backed_vacancy"], 4)
        self.assertEqual(triage["counts"]["closed"], 1)
        self.assertEqual(triage["counts"]["talent_pool"], 2)
        result = p.process({"version": 1, "now": self.evidence["now"], "batches": [triage["processing_batch"]]})
        self.assertEqual(len(result["jobs"]), 4)
        self.assertEqual(sum(job["company"] == "SAIC" for job in result["jobs"]), 2)
        self.assertFalse(any(job["company"] == "Apple" for job in result["jobs"]))

    def test_five_profiles_exports_unknowns_and_repeat_state(self):
        expected = {"accounting-experienced": 1, "accounting-junior": 0, "nursing-licensed": 1, "engineering-no-clearance": 0, "engineering-declared-constraints": 1}
        schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/search-output.schema.json").read_text())
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        triage = d.run(self.evidence)
        for name, requirements in self.scenarios.items():
            with self.subTest(scenario=name):
                result = p.process({"version": 1, "now": self.evidence["now"], "requirements": requirements, "batches": [triage["processing_batch"]]})
                validator.validate(result)
                report = f.run({"version": 1, "plan": self.plan, "activity": self.activity, "triage": triage, "processed": result})
                self.assertEqual(len(report["selected_ids"]), expected[name])
                self.assertTrue(report["audit"]["within_bounds"])
                self.assertEqual(report["audit"]["search_attempts"], 7)
                self.assertEqual(report["audit"]["page_inspections"], 16)
                selected = [job for job in result["jobs"] if job["selected"]]
                self.assertTrue(all(job["eligibility"] == "potentially_eligible" for job in selected))
                self.assertTrue(all(any(check["requirement"] == "country" and check["state"] == "unknown" for check in job["eligibility_checks"]) for job in selected))
                state = s.run({"version": 1, "action": "snapshot", "now": self.evidence["now"], "jobs": selected})
                again = s.run({"version": 1, "action": "snapshot", "now": self.evidence["now"], "jobs": selected, "state": state["state"]})
                self.assertEqual(again["changes"], [])

    def test_antigravity_live_two_hop_replay(self):
        live = ROOT / "evaluation/antigravity-live"
        plan = d.run(json.loads((live / "plan-input.json").read_text()))
        expanded = d.run(json.loads((live / "expand-input.json").read_text()))
        obs = json.loads((live / "observations.json").read_text())
        activity = json.loads((live / "activity.json").read_text())
        in_schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json").read_text())
        out_schema = json.loads((ROOT / "skill/rolewisp-career-intelligence/schemas/search-output.schema.json").read_text())
        Draft202012Validator(in_schema, format_checker=FormatChecker()).validate(obs)
        triage = d.run(obs)
        self.assertEqual(triage["counts"], {"source_backed_vacancy": 1, "hiring_signal": 0, "talent_pool": 1, "unverified_lead": 2, "closed": 0})
        self.assertEqual(len(triage["discovered_portals"]), 2)
        processed = p.process({"version": 1, "now": obs["now"], "requirements": {"titles": ["Environmental Engineer"], "country": "US", "skills": ["environmental", "consulting"]}, "batches": [triage["processing_batch"]]})
        Draft202012Validator(out_schema, format_checker=FormatChecker()).validate(processed)
        report = f.run({"version": 1, "plan": plan, "expanded_plan": expanded, "activity": activity, "triage": triage, "processed": processed})
        self.assertTrue(report["audit"]["within_bounds"])
        self.assertEqual(report["audit"]["search_attempts"], 7)
        self.assertEqual(report["audit"]["page_inspections"], 16)
        self.assertEqual(len(report["audit"]["access_failures"]), 9)
        self.assertIn("## Discovered niche portals", report["markdown"])
        selected = [job for job in processed["jobs"] if job["selected"]]
        portals = [{"name": item["name"], "url": item["url"], "scope": item["scope"], "category": item["category"]} for item in triage["discovered_portals"]]
        state = s.run({"version": 1, "action": "snapshot", "now": obs["now"], "jobs": selected, "portals": portals})
        again = s.run({"version": 1, "action": "snapshot", "now": obs["now"], "jobs": selected, "portals": portals, "state": state["state"]})
        self.assertEqual(again["changes"], [])
        self.assertEqual(again["portal_changes"], [])


if __name__ == "__main__":
    unittest.main()
