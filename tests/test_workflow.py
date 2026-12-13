"""Test real stage handoffs, requirement preservation and audited final output."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_core import NOW, SCRIPTS, module, p
from test_discovery import lead, triage

d = module("discover_opportunities")
f = module("finish_search")


def stages():
    plan = d.run({"version": 1, "action": "plan", "roles": ["Nurse"], "channels": ["employer_direct"], "max_queries": 2, "max_pages": 2, "capabilities": ["web_search", "public_fetch"]})
    filtered = triage([lead()])
    processed = p.process({"version": 1, "now": NOW, "requirements": {"titles": ["Nurse"]}, "batches": [filtered["processing_batch"]]})
    return {"version": 1, "plan": plan, "triage": filtered, "processed": processed,
            "activity": [{"kind": "search", "step_id": "step-1", "executed_query": plan["steps"][0]["query"], "status": "completed"}, {"kind": "page", "url": lead()["url"], "status": "completed"}]}


class Workflow(unittest.TestCase):
    def test_triage_preserves_exact_facts_into_ranking(self):
        item = lead(source_text="Nurse. NY licence required. Apply now.", quote="Apply now.", facts={"qualifications": {"value": ["NY nurse licence"], "quote": "NY licence required.", "status": "confirmed"}})
        batch = triage([item])["processing_batch"]
        self.assertEqual(batch["records"][0]["facts"], item["facts"])
        output = p.process({"version": 1, "now": NOW, "requirements": {"titles": ["Nurse"], "qualifications": []}, "batches": [batch]})
        self.assertEqual(output["jobs"][0]["eligibility"], "confirmed_mismatch")

    def test_empty_languages_do_not_pass_required_language(self):
        item = lead(source_text="Nurse. Spanish required. Apply now.", quote="Apply now.", facts={"languages": {"value": ["Spanish"], "quote": "Spanish required.", "status": "confirmed"}})
        output = p.process({"version": 1, "now": NOW, "requirements": {"languages": []}, "batches": [triage([item])["processing_batch"]]})
        self.assertFalse(output["jobs"][0]["selected"])

    def test_omitted_candidate_licence_stays_unknown(self):
        item = lead(source_text="NY licence required. Apply now.", quote="Apply now.", facts={"qualifications": {"value": ["NY nurse licence"], "quote": "NY licence required.", "status": "confirmed"}})
        output = p.process({"version": 1, "now": NOW, "requirements": {"titles": ["Nurse"]}, "batches": [triage([item])["processing_batch"]]})
        self.assertEqual(output["jobs"][0]["eligibility"], "potentially_eligible")

    def test_mandatory_source_constraints_need_candidate_declarations(self):
        item = lead(source_text="Clearance required. Apply now.", quote="Apply now.", facts={"mandatory_requirements": {"value": ["Interim Secret clearance"], "quote": "Clearance required.", "status": "confirmed"}})
        batch = triage([item])["processing_batch"]
        for req, expected in (({}, "eligibility_uncertain"), ({"mandatory_requirements": []}, "confirmed_mismatch"), ({"mandatory_requirements": ["Interim Secret clearance"]}, "confirmed_eligible")):
            with self.subTest(requirements=req):
                output = p.process({"version": 1, "now": NOW, "requirements": req, "batches": [batch]})
                self.assertEqual(output["jobs"][0]["eligibility"], expected)

    def test_invalid_fact_trace_rejected_after_triage(self):
        item = lead(facts={"countries": {"value": ["IN"], "quote": "Invented source quote", "status": "confirmed"}})
        output = p.process({"version": 1, "now": NOW, "batches": [triage([item])["processing_batch"]]})
        self.assertEqual(len(output["rejected"]), 1)
        self.assertEqual(output["jobs"], [])

    def test_completed_report_is_deterministic_and_bounded(self):
        data = stages()
        out = f.run(data)
        self.assertTrue(out["audit"]["plan_complete"])
        self.assertEqual(out, f.run(data))
        self.assertEqual(len(out["selected_ids"]), 1)
        self.assertEqual(out["csv"], data["processed"]["csv"])

    def test_count_failures_and_employer_searches_against_bounds(self):
        data = stages()
        data["activity"].append({"kind": "employer_search", "url": lead()["url"], "status": "unreadable", "reason": "JS shell"})
        out = f.run(data)
        self.assertEqual(out["audit"]["search_attempts"], 2)
        self.assertEqual(out["audit"]["page_inspections"], 2)
        data["activity"].append({"kind": "page", "url": lead()["url"], "status": "failed"})
        with self.assertRaisesRegex(ValueError, "bound exceeded"):
            f.run(data)

    def test_preflight_checks_the_next_attempt_without_marking_it_executed(self):
        data = stages()
        value = {"version": 1, "action": "check_next", "plan": data["plan"], "activity": data["activity"], "next_event": {"kind": "employer_search", "url": lead()["url"]}}
        out = f.run(value)
        self.assertTrue(out["may_execute"])
        self.assertEqual(out["projected_search_attempts"], 2)
        self.assertEqual(len(data["activity"]), 2)
        with self.assertRaises(ValueError):
            f.run(value | {"activity": data["activity"] + [{"kind": "page", "url": lead()["url"], "status": "failed"}]})

    def test_report_cannot_add_uninspected_observation(self):
        data = stages()
        data["processed"]["jobs"][0]["observations"][0]["source_id"] = "forged"
        with self.assertRaises(ValueError):
            f.run(data)

    def test_report_reconciles_content_csv_activity_and_omissions(self):
        original = stages()
        for name in ("company", "observation", "csv", "activity", "omitted", "link"):
            data = copy.deepcopy(original)
            if name == "company":
                data["processed"]["jobs"][0]["company"] = "Invented Employer"
            elif name == "observation":
                data["processed"]["jobs"][0]["observations"][0]["description"] = "Invented data"
            elif name == "csv":
                data["processed"]["csv"] = "Fabricated CSV"
            elif name == "activity":
                data["activity"] = []
            elif name == "omitted":
                data["processed"]["jobs"] = []
            else:
                data["processed"]["jobs"][0]["source_url"] = "https://evil.example.com/"
            with self.subTest(tamper=name), self.assertRaises(ValueError):
                f.run(data)

    def test_processing_errors_remain_reportable_without_normalising_invalid_facts(self):
        data = stages()
        item = lead(facts={"countries": "invalid fact value"})
        data["triage"] = triage([item])
        data["processed"] = p.process({"version": 1, "now": NOW, "batches": [data["triage"]["processing_batch"]]})
        report = f.run(data)
        self.assertEqual(report["selected_ids"], [])
        self.assertEqual(len(data["processed"]["rejected"]), 1)

    def test_case_equivalent_facts_are_stable_across_fresh_processes(self):
        item = lead(source_text="English required. Apply now.", quote="Apply now.", facts={"languages": {"value": ["English", "english", "ENGLISH"], "quote": "English required.", "status": "confirmed"}})
        value = {"version": 1, "now": NOW, "batches": [triage([item])["processing_batch"]]}
        outputs = [subprocess.check_output([sys.executable, "-I", str(SCRIPTS / "process_jobs.py")], input=json.dumps(value), text=True) for _ in range(4)]
        self.assertEqual(len(set(outputs)), 1)

    def test_report_does_not_enable_paid_actions_or_unsafe_links(self):
        with self.assertRaises(ValueError):
            f.run(stages() | {"paid_calls": 1})
        data = stages()
        data["processed"]["jobs"][0]["application_url"] = "javascript:alert(1)"
        with self.assertRaises(ValueError):
            f.run(data)

    def test_finish_script_runs_alone_without_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "one.py"
            script.write_bytes((SCRIPTS / "finish_search.py").read_bytes())
            result = subprocess.run([sys.executable, "-I", str(script)], check=False, input=json.dumps(stages()), capture_output=True, text=True, cwd=temp, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["audit"]["within_bounds"])
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["one.py"])

    def test_two_hop_workflow_and_portal_reporting(self):
        plan = d.run({"version": 1, "action": "plan", "roles": ["Nurse"], "channels": ["niche_portals"], "max_queries": 2, "max_pages": 4, "capabilities": ["web_search", "public_fetch"]})
        expanded = d.run({"version": 1, "action": "expand", "roles": ["Nurse"], "capabilities": ["web_search", "public_fetch"], "remaining_queries": 1, "remaining_pages": 2,
                          "discovered_portals": [{"name": "Nurse Assoc", "url": "https://assoc.example.org/jobs", "category": "association"}]})
        portal_url = "https://assoc.example.org/jobs"
        item = lead(discovery_channel="niche_portal")
        filtered = d.run({"version": 1, "action": "triage", "now": NOW, "leads": [item],
                          "discovered_portals": [{"name": "Nurse Assoc", "url": portal_url, "scope": "Nursing roles", "category": "association",
                                                  "checked_at": NOW, "source_text": "Nurse Assoc open nursing roles board.", "quote": "open nursing roles board."}]})
        processed = p.process({"version": 1, "now": NOW, "requirements": {"titles": ["Nurse"]}, "batches": [filtered["processing_batch"]]})
        activity = [
            {"kind": "search", "step_id": "step-1", "executed_query": plan["steps"][0]["query"], "status": "completed"},
            {"kind": "page", "url": portal_url, "status": "completed"},
            {"kind": "search", "step_id": "expand-1", "executed_query": expanded["steps"][0]["query"], "status": "completed"},
            {"kind": "page", "url": item["url"], "status": "completed"},
        ]
        pf = f.run({"version": 1, "action": "check_next", "plan": plan, "expanded_plan": expanded, "activity": activity[:3], "next_event": {"kind": "page", "url": item["url"]}})
        self.assertTrue(pf["may_execute"])
        self.assertEqual(pf["projected_page_inspections"], 2)
        report = f.run({"version": 1, "plan": plan, "expanded_plan": expanded, "activity": activity, "triage": filtered, "processed": processed})
        self.assertTrue(report["audit"]["plan_complete"])
        self.assertIn("## Discovered niche portals", report["markdown"])
        self.assertEqual(len(report["discovered_portals"]), 1)
        # Uninspected portal must fail closed.
        with self.assertRaisesRegex(ValueError, "discovered portal has no completed source inspection"):
            f.run({"version": 1, "plan": plan, "expanded_plan": expanded, "activity": [a for a in activity if a.get("url") != portal_url], "triage": filtered, "processed": processed})
        # Combined Hop-1 + Hop-2 exceeding max_queries must fail closed.
        with self.assertRaisesRegex(ValueError, "bound exceeded"):
            f.run({"version": 1, "plan": plan, "expanded_plan": expanded, "activity": activity + [{"kind": "search", "step_id": "expand-1", "executed_query": "extra", "status": "completed"}], "triage": filtered, "processed": processed})


if __name__ == "__main__":
    unittest.main()
