"""Replay recorded public observations through unchanged isolated shipped scripts.

Live acquisition uses the host's web/browser tools. This runner performs no network
or external action. It creates review artifacts from the recorded acquisition.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "evaluation/public-e2e"
SCRIPTS = ROOT / "skill/rolewisp-career-intelligence/scripts"


def invoke(name, value, folder):
    script = folder / (name + ".py")
    script.write_bytes((SCRIPTS / script.name).read_bytes())
    completed = subprocess.run([sys.executable, "-I", str(script)], check=False,
                               input=json.dumps(value), capture_output=True, text=True, cwd=folder, timeout=20)
    if completed.returncode:
        raise RuntimeError(name + ": " + completed.stdout + completed.stderr)
    return json.loads(completed.stdout)


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def main():
    request = json.loads((INPUT / "plan-input.json").read_text())
    evidence = json.loads((INPUT / "observations.json").read_text())
    activity = json.loads((INPUT / "activity.json").read_text())
    scenarios = json.loads((INPUT / "scenarios.json").read_text())
    summary = {"mode": "offline replay of separately recorded public-page inspection", "live_read_date": "2026-12-12 Asia/Kolkata",
               "network_or_paid_calls_by_replay": 0, "scenarios": {}}
    with tempfile.TemporaryDirectory(prefix="rolewisp-e2e-") as temporary:
        folder = Path(temporary)
        plan = invoke("discover_opportunities", request, folder)
        preflights = []
        for index, event in enumerate(activity):
            preflights.append(invoke("finish_search", {"version": 1, "action": "check_next", "plan": plan, "activity": activity[:index], "next_event": event}, folder))
        save(INPUT / "preflight-replay.json", {"mode": "offline projections over recorded attempts, not live acquisition", "checks": preflights})
        triage = invoke("discover_opportunities", evidence, folder)
        save(INPUT / "plan.json", plan)
        save(INPUT / "triage.json", triage)
        for name, requirements in scenarios.items():
            output = INPUT / name
            output.mkdir(exist_ok=True)
            payload = {"version": 1, "now": evidence["now"], "requirements": requirements, "batches": [triage["processing_batch"]]}
            processed = invoke("process_jobs", payload, folder)
            report_input = {"version": 1, "plan": plan, "activity": activity, "triage": triage, "processed": processed, "paid_calls": 0}
            report = invoke("finish_search", report_input, folder)
            selected = [job for job in processed["jobs"] if job["selected"]]
            state = invoke("local_state", {"version": 1, "action": "snapshot", "now": evidence["now"], "jobs": selected}, folder)
            repeat = invoke("local_state", {"version": 1, "action": "snapshot", "now": evidence["now"], "state": state["state"], "jobs": selected}, folder)
            if processed["rejected"] or repeat["changes"]:
                raise RuntimeError("Unexpected record rejection or non-idempotent snapshot")
            save(output / "processing-input.json", payload)
            save(output / "processed.json", processed)
            save(output / "report-input.json", report_input)
            save(output / "report.json", report)
            save(output / "state.json", state)
            save(output / "repeat-state.json", repeat)
            (output / "results.md").write_text(report["markdown"])
            (output / "results.csv").write_text(report["csv"])
            summary["scenarios"][name] = {"observations": len(triage["processing_batch"]["records"]), "unique_jobs": len(processed["jobs"]),
                                          "selected": len(selected), "hard_mismatches": len(processed["jobs"]) - len(selected),
                                          "records_rejected": len(processed["rejected"]), "repeat_snapshot_changes": len(repeat["changes"]),
                                          "audit": report["audit"]}
        summary["triage_counts"] = triage["counts"]
        save(INPUT / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
