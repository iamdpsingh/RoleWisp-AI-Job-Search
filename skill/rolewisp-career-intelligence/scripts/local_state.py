"""Optional JSON snapshot and application history. No storage or background work."""
import copy
import json
import sys
from datetime import datetime, timezone

STATUSES = {"shortlisted", "reviewed", "applied", "interview", "offer", "rejected", "withdrawn"}


def portal_text(value, maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError("invalid portal field")
    return value.strip()


def run(data):
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported version")
    state = copy.deepcopy(data.get("state", {"version": 1, "jobs": {}, "events": []}))
    if state.get("version") != 1 or not isinstance(state["jobs"], dict) or not isinstance(state["events"], list) or len(state["jobs"]) > 2000 or len(state["events"]) > 5000:
        raise ValueError("invalid state")
    if "portals" in state and (not isinstance(state["portals"], dict) or len(state["portals"]) > 200):
        raise ValueError("invalid portal state")
    action = data["action"]
    if action == "delete_all":
        if data.get("confirmed") is not True:
            raise ValueError("explicit deletion request required")
        cleared = {"version": 1, "jobs": {}, "events": []}
        if "portals" in state:
            cleared["portals"] = {}
        return {"version": 1, "state": cleared, "instruction": "Agent must replace or delete the user-selected result artifact; this script writes no files."}
    now = datetime.fromisoformat(data["now"].replace("Z", "+00:00"))
    if now.tzinfo is None:
        raise ValueError("timezone required")
    now = now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if action == "snapshot":
        incoming = data["jobs"]
        if not isinstance(incoming, list) or len(incoming) > 1000:
            raise ValueError("invalid snapshot size")
        seen, changes = set(), []
        for job in incoming:
            key = job["id"]
            if not isinstance(key, str) or not key.startswith("rw_") or len(key) > 100 or key in seen:
                raise ValueError("invalid or duplicate job ID")
            seen.add(key)
            # Save only minimised structured fields, never descriptions or candidate documents.
            record = {k: job.get(k) for k in ("title", "company", "location", "application_url", "posted_at", "eligibility")}
            before = state["jobs"].get(key)
            changed = [k for k, v in record.items() if before is not None and before["record"].get(k) != v]
            if before is None or changed:
                changes.append({"id": key, "kind": "added" if before is None else "changed", "fields": changed})
            state["jobs"][key] = {"record": record, "first_seen": before["first_seen"] if before else now, "last_seen": now,
                                  "status": before.get("status") if before else None}
        absent = sorted(set(state["jobs"]) - seen)
        if len(state["jobs"]) > 2000:
            raise ValueError("state capacity reached; export and prune explicitly")
        out = {"version": 1, "state": state, "changes": sorted(changes, key=lambda c: c["id"]),
               "not_observed": absent, "warning": "Not observed does not mean closed. No background monitoring occurs."}
        portals_in = data.get("portals")
        if portals_in is not None or "portals" in state:
            if portals_in is not None and (not isinstance(portals_in, list) or len(portals_in) > 200):
                raise ValueError("at most 200 portals")
            state.setdefault("portals", {})
            p_seen, p_changes = set(), []
            for p in (portals_in or []):
                if not isinstance(p, dict) or not {"name", "url", "scope"} <= set(p) or set(p) - {"name", "url", "scope", "category"}:
                    raise ValueError("invalid portal entry")
                url = portal_text(p["url"], 4096)
                if not url.startswith("https://") or url in p_seen:
                    raise ValueError("invalid or duplicate portal URL")
                p_seen.add(url)
                prec = {"name": portal_text(p["name"]), "scope": portal_text(p["scope"]),
                        "category": portal_text(p["category"], 100) if p.get("category") else None}
                before_p = state["portals"].get(url)
                diff_p = [k for k, v in prec.items() if before_p is not None and before_p["record"].get(k) != v]
                if before_p is None or diff_p:
                    p_changes.append({"url": url, "kind": "added" if before_p is None else "changed", "fields": diff_p})
                state["portals"][url] = {"record": prec, "first_seen": before_p["first_seen"] if before_p else now, "last_seen": now}
            if len(state["portals"]) > 200:
                raise ValueError("portal state capacity reached")
            out["portal_changes"] = sorted(p_changes, key=lambda c: c["url"])
        return out
    if action == "event":
        event = data["event"]
        key, status, event_id = event["job_id"], event["status"], event["id"]
        if data.get("confirmed") is not True or key not in state["jobs"] or status not in STATUSES:
            raise ValueError("explicit request, known job and supported status required")
        if not isinstance(event_id, str) or not 1 <= len(event_id) <= 120:
            raise ValueError("invalid event ID")
        value = {"id": event_id, "job_id": key, "status": status, "at": now}
        old = [e for e in state["events"] if e["id"] == event_id]
        if old and any((e["job_id"], e["status"]) != (key, status) for e in old):
            raise ValueError("event ID already used")
        if not old:
            if len(state["events"]) >= 5000:
                raise ValueError("event capacity reached")
            state["events"].append(value)
            state["jobs"][key]["status"] = status
        return {"version": 1, "state": state}
    if action == "career_summary":
        jobs_in = data.get("jobs", [])
        if not isinstance(jobs_in, list) or len(jobs_in) > 1000:
            raise ValueError("invalid jobs sample")
        elig, reqs, mismatches, unknowns = {}, {k: {} for k in ("qualifications", "languages", "mandatory_requirements", "workplace")}, {}, {}
        for j in jobs_in:
            if not isinstance(j, dict):
                raise ValueError("invalid job entry")
            ev = j.get("eligibility")
            if ev:
                elig[ev] = elig.get(ev, 0) + 1
            facts = j.get("facts", {})
            for k in ("qualifications", "languages", "mandatory_requirements"):
                if isinstance(facts.get(k), dict):
                    for term in facts[k].get("value", []):
                        reqs[k][term] = reqs[k].get(term, 0) + 1
            if isinstance(facts.get("workplace"), dict) and facts["workplace"].get("value"):
                wp = facts["workplace"]["value"]
                reqs["workplace"][wp] = reqs["workplace"].get(wp, 0) + 1
            for chk in j.get("eligibility_checks", []):
                r_name, st = chk.get("requirement"), chk.get("state")
                if r_name and st == "mismatch":
                    mismatches[r_name] = mismatches.get(r_name, 0) + 1
                elif r_name and st == "unknown":
                    unknowns[r_name] = unknowns.get(r_name, 0) + 1
        if not jobs_in:
            for item in state["jobs"].values():
                ev = item["record"].get("eligibility")
                if ev:
                    elig[ev] = elig.get(ev, 0) + 1
        job_statuses, event_statuses, portal_cats = {}, {}, {}
        for item in state["jobs"].values():
            st = item.get("status") or "untracked"
            job_statuses[st] = job_statuses.get(st, 0) + 1
        for ev in state["events"]:
            st = ev.get("status", "unknown")
            event_statuses[st] = event_statuses.get(st, 0) + 1
        for p in state.get("portals", {}).values():
            cat = p["record"].get("category") or "uncategorized"
            portal_cats[cat] = portal_cats.get(cat, 0) + 1
        def top(counts, field):
            return [{field: k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
        return {
            "version": 1, "action": "career_summary",
            "sample": {"tracked_jobs": len(state["jobs"]), "tracked_portals": len(state.get("portals", {})),
                       "tracked_events": len(state["events"]), "analyzed_jobs": len(jobs_in), "generated_at": now},
            "eligibility_breakdown": dict(sorted(elig.items())),
            "pipeline_funnel": {"job_statuses": dict(sorted(job_statuses.items())), "events_by_status": dict(sorted(event_statuses.items()))},
            "recurring_requirements": {k: top(v, "term") for k, v in reqs.items()},
            "recurring_gaps": {"mismatches": top(mismatches, "requirement"), "unknowns": top(unknowns, "requirement")},
            "portal_inventory": dict(sorted(portal_cats.items())),
            "disclosure": "Sample-only summary of supplied RoleWisp artifacts. Not a labour-market census, salary benchmark, or hiring forecast.",
        }
    raise ValueError("unknown action")


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(4000001)
        if len(raw) > 4000000:
            raise ValueError("input too large")
        result = run(json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON"))))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)[:200]}))
        sys.exit(2)
