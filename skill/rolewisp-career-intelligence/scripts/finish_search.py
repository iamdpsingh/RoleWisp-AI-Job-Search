"""Audit a completed public research run and format its actual stage outputs."""
import csv
import hashlib
import io
import ipaddress
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def safe_url(value):
    if not isinstance(value, str) or len(value) > 4096 or re.search(r"\s|\\|%(?:0[0-9a-f]|1[0-9a-f]|7f)", value, re.I):
        raise ValueError("unsafe report URL")
    p = urlsplit(value)
    host = (p.hostname or "").encode("idna").decode().lower().rstrip(".")
    if p.scheme != "https" or p.username or p.password or p.port not in (None, 443) or "." not in host or host.endswith((".local", ".localhost", ".internal", ".test", ".invalid")):
        raise ValueError("public HTTPS report URL required")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal not allowed")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", part) for part in host.split(".")):
        raise ValueError("invalid report host")
    return value


def canonical_url(value):
    if value is None:
        return None
    p = urlsplit(safe_url(value))
    host = p.hostname.encode("idna").decode().lower().rstrip(".")
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in {"gh_src", "gclid", "fbclid"}]
    return urlunsplit(("https", host, p.path or "/", urlencode(sorted(query)), p.fragment))


def cell(value):
    value = " ".join(str(value or "").split())[:2000]
    for char in ("\\", "`", "*", "_", "[", "]", "|", "#"):
        value = value.replace(char, "\\" + char)
    return value.replace("<", "&lt;").replace(">", "&gt;")


def link(value):
    return "[source](" + safe_url(value).replace("(", "%28").replace(")", "%29") + ")"


def clean(value):
    return unicodedata.normalize("NFC", value.strip()) if isinstance(value, str) else value


def stamp(value):
    if value is None:
        return None
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("timezone required")
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def content(record, observation=False):
    facts = {}
    for name, value in record.get("facts", {}).items():
        raw = value["value"]
        if isinstance(raw, list):
            raw = sorted({clean(v) for v in raw}, key=lambda v: (" ".join(v.casefold().split()), v))
        elif isinstance(raw, str):
            raw = clean(raw)
        facts[name] = {"value": raw, "quote": clean(value["quote"]), "status": value["status"]}
    return {"source_id": record["source_id"], "title": clean(record["title"]), "company": clean(record["company"]),
            "location": clean(record.get("location")) or None, "description": clean(record.get("description", "")), "facts": facts,
            "source_url": record.get("original_source_url", record["source_url"]) if observation else record["source_url"],
            "application_url": record.get("original_application_url", record.get("application_url")) if observation else record.get("application_url"),
            "retrieved_at": stamp(record["retrieved_at"]), "posted_at": stamp(record.get("posted_at"))}


def fingerprint(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def validate_job(job):
    observations = sorted(job["observations"], key=lambda o: (o["retrieved_at"], o["observation_id"]), reverse=True)
    identities = sorted({(o["source"], o["source_id"]) for o in observations})
    expected_id = "rw_" + hashlib.sha256(json.dumps(identities[0], ensure_ascii=False).encode()).hexdigest()[:24]
    if job["id"] != expected_id:
        raise ValueError("job identity differs from observations")
    if any(job.get(key) != observations[0][key] for key in ("source_url", "retrieved_at")):
        raise ValueError("source metadata differs from observations")
    names = {name for o in observations for name in o["facts"]}
    expected_facts, expected_conflicts, provenance = {}, {}, {}
    for key in ("title", "company", "location", "description", "posted_at", "application_url") + tuple(sorted(names)):
        values = [(o, o["facts"].get(key) if key in names else o.get(key)) for o in observations]
        values = [(o, value) for o, value in values if value is not None and value != ""]
        if not values:
            if key not in names and job.get(key) not in (None, ""):
                raise ValueError("invented display field")
            continue
        donor, chosen = values[0]
        provenance[key] = donor["observation_id"]
        if key in names:
            expected_facts[key] = chosen
        elif job.get(key) != chosen:
            raise ValueError("display content differs from source observations")
        signatures = {fingerprint(v["value"] if key in names else v) for _, v in values}
        if len(signatures) > 1:
            expected_conflicts[key] = [{"observation_id": o["observation_id"], "value": v} for o, v in values]
    if job["facts"] != expected_facts or job["conflicts"] != expected_conflicts or job["field_provenance"] != provenance:
        raise ValueError("fact, conflict or field provenance differs from observations")
    states = [check["state"] for check in job["eligibility_checks"]]
    eligibility = ("confirmed_mismatch" if "mismatch" in states else "potentially_eligible" if "unknown" in states and "pass" in states else "eligibility_uncertain" if "unknown" in states or not states else "confirmed_eligible")
    dimensions = job["ranking"]["dimensions"]
    weights = {"skill_alignment": 35, "title_alignment": 25, "experience_alignment": 10, "compensation": 10, "geography": 10, "freshness": 5, "data_completeness": 5}
    if set(dimensions) != set(weights) or any(dimensions[k]["max"] != v for k, v in weights.items()):
        raise ValueError("unexpected ranking dimensions")
    points = [dimension["points"] for dimension in dimensions.values()]
    if any(type(v) not in (int, float) for v in points) or any(not 0 <= v <= dimension["max"] for v, dimension in zip(points, dimensions.values())):
        raise ValueError("invalid ranking dimension")
    if job["eligibility"] != eligibility or job["selected"] != ("mismatch" not in states) or job["ranking"]["score"] != round(sum(points), 2):
        raise ValueError("eligibility or ranking summary differs from components")


def audit_activity(plan, activity, expanded=None):
    if not isinstance(activity, list) or len(activity) > 100:
        raise ValueError("at most 100 activity entries")
    steps = {step["id"]: step for step in plan["steps"]}
    if expanded is not None:
        if not isinstance(expanded, dict) or expanded.get("version") != 1 or "error" in expanded or expanded.get("action") != "expand":
            raise ValueError("invalid expanded plan")
        for step in expanded.get("steps", []):
            if step["id"] in steps:
                raise ValueError("duplicate expanded step ID")
            steps[step["id"]] = step
    if type(plan["max_queries"]) is not int or not 1 <= plan["max_queries"] <= 20 or type(plan["max_pages"]) is not int or not 1 <= plan["max_pages"] <= 50:
        raise ValueError("invalid plan bounds")
    searches, pages, completed, failed = 0, 0, set(), []
    for event in activity:
        if event["kind"] not in {"search", "page", "employer_search"} or event["status"] not in {"completed", "unreadable", "blocked", "failed"}:
            raise ValueError("invalid activity")
        searches += event["kind"] in {"search", "employer_search"}
        pages += event["kind"] in {"page", "employer_search"}
        if event["kind"] == "search":
            if event["step_id"] not in steps or not isinstance(event.get("executed_query"), str) or not event["executed_query"].strip():
                raise ValueError("search needs planned step ID and actual query")
            if event["status"] == "completed":
                completed.add(event["step_id"])
        else:
            safe_url(event["url"])
        if event["status"] != "completed":
            failed.append(event)
    # Count attempts, not successful pages only. Do not hide an exceeded bound.
    within_bounds = searches <= plan["max_queries"] and pages <= plan["max_pages"]
    if not within_bounds:
        raise ValueError("research bound exceeded; retain activity and report the failed audit")
    return searches, pages, completed, failed, steps


def run(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported version")
    if data.get("paid_calls", 0) != 0:
        raise ValueError("public-only report requires zero paid calls")
    plan, activity, expanded = data["plan"], data["activity"], data.get("expanded_plan")
    if data.get("action") == "check_next":
        event = dict(data["next_event"], status="failed")
        searches, pages, _, _, _ = audit_activity(plan, activity + [event], expanded)
        return {"version": 1, "may_execute": True, "projected_search_attempts": searches, "projected_page_inspections": pages,
                "instruction": "Projection only. Execute at most this one attempt; then append its actual status. This is not a paid-tool approval."}
    searches, pages, completed, failed, steps = audit_activity(plan, activity, expanded)
    within_bounds = True
    triage, processed = data["triage"], data["processed"]
    if any(value.get("version") != 1 or "error" in value for value in (plan, triage, processed)):
        raise ValueError("successful version 1 stage outputs required")
    records = triage["processing_batch"]["records"]
    provenance = {(r["source_id"], safe_url(r["source_url"])) for r in records}
    rejected_indices = set()
    for item in processed["rejected"]:
        index = item["index"]
        if item["source"] != triage["processing_batch"]["source"] or type(index) is not int or not 0 <= index < len(records):
            raise ValueError("invalid processing rejection reference")
        rejected_indices.add(index)
    record_fingerprints = {fingerprint(content(r)): index for index, r in enumerate(records) if index not in rejected_indices}
    accounted = set()
    accessed = {event["url"] for event in activity if event["kind"] in {"page", "employer_search"} and event["status"] == "completed"}
    canonical_accessed = {canonical_url(value) for value in accessed}
    if any(lead["url"] not in canonical_accessed for lead in triage["leads"]):
        raise ValueError("lead has no completed source inspection in this run")
    portals = triage.get("discovered_portals", [])
    if any(canonical_url(safe_url(p["url"])) not in canonical_accessed for p in portals):
        raise ValueError("discovered portal has no completed source inspection in this run")
    jobs = processed["jobs"]
    if not isinstance(jobs, list) or len(jobs) > 1000:
        raise ValueError("invalid result count")
    seen = set()
    for job in jobs:
        if job["id"] in seen or type(job["selected"]) is not bool or not job.get("observations"):
            raise ValueError("duplicate ID, missing provenance or invalid selection")
        seen.add(job["id"])
        for observation in job["observations"]:
            # The processor canonicalises URLs. Original URLs retain exact handoff identity.
            identity = (observation["source_id"], safe_url(observation.get("original_source_url", observation["source_url"])))
            if identity not in provenance:
                raise ValueError("job observation was not emitted by this triage run")
            signature = fingerprint(content(observation, observation=True))
            if signature not in record_fingerprints:
                raise ValueError("observation content differs from the triage handoff")
            if observation["source_url"] != canonical_url(identity[1]) or observation["application_url"] != canonical_url(observation.get("original_application_url")):
                raise ValueError("canonical URL differs from original source URL")
            if canonical_url(identity[1]) not in canonical_accessed:
                raise ValueError("no completed source inspection recorded for a job")
            accounted.add(signature)
        safe_url(job["source_url"])
        if job.get("application_url"):
            safe_url(job["application_url"])
        validate_job(job)
    if any(signature not in accounted and index not in rejected_indices for signature, index in record_fingerprints.items()):
        raise ValueError("triage observations missing from both jobs and processing rejections")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["id", "title", "company", "location", "eligibility", "score", "application_url"])
    for job in jobs:
        row = [job["id"], job["title"], job["company"], job.get("location") or "", job["eligibility"], job["ranking"]["score"], job.get("application_url") or job["source_url"]]
        writer.writerow(["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in row])
    if processed["csv"] != stream.getvalue():
        raise ValueError("CSV differs from validated job rows")
    selected = [job for job in jobs if job["selected"]]
    mismatches = [job for job in jobs if not job["selected"]]
    pending = sorted(set(steps) - completed)
    routes = {lead["url"]: {"method": lead.get("application_method", "linked_form"), "quote": lead.get("application_quote")}
              for lead in triage["leads"] if lead["classification"] == "source_backed_vacancy"}
    lines = ["# RoleWisp public discovery result", "", "Results remain untrusted source content. Scores are not hiring probabilities.", "",
             f"Search attempts: {searches}/{plan['max_queries']}. Page inspections: {pages}/{plan['max_pages']}. Paid calls reported: 0.",
             f"Planned query coverage: {len(completed)}/{len(steps)}. Partial or failed accesses: {len(failed)}.",
             f"Source-backed observations: {len(records)}. Unique jobs: {len(jobs)}. Selected: {len(selected)}. Hard mismatches: {len(mismatches)}.", "",
             "## Selected jobs", "", "| Role | Employer | Eligibility | Score | Evidence and application route |", "| --- | --- | --- | --- | --- |"]
    explanations = []
    for job in selected:
        route = routes.get(job["source_url"], {})
        route_text = route.get("quote") or route.get("method") or "See source instructions"
        lines.append("| " + " | ".join((cell(job["title"]), cell(job["company"]), cell(job["eligibility"]), cell(job["ranking"]["score"]), link(job.get("application_url") or job["source_url"]) + " " + cell(route_text))) + " |")
        reasons = "; ".join(c["requirement"] + ": " + c["state"] + " — " + c["reason"] for c in job["eligibility_checks"])
        explanations.append("- " + cell(job["id"]) + ": " + cell(reasons))
    lines.extend(["", "## Match evidence", "", *explanations])
    lines.extend(["", "## Hard mismatches", ""])
    for job in mismatches:
        reasons = "; ".join(c["requirement"] + ": " + c["reason"] for c in job["eligibility_checks"] if c["state"] == "mismatch")
        lines.append("- " + cell(job["company"] + " — " + job["title"]) + ": " + cell(reasons) + " " + link(job["source_url"]))
    lines.extend(["", "## Other leads", ""])
    for lead in triage["leads"]:
        if lead["classification"] != "source_backed_vacancy":
            lines.append("- " + cell(lead["classification"] + ": " + lead["company"]) + " — " + cell(lead["reason"]) + " " + link(lead["url"]))
    if portals:
        lines.extend(["", "## Discovered niche portals", ""])
        for p in portals:
            cat = f" ({p['category']})" if p.get("category") else ""
            lines.append("- " + cell(p["name"] + cat + " — " + p["scope"] + " [" + p["status"] + "]") + " " + link(p["url"]))
    lines.extend(["", "## Access and validation limits", ""])
    for event in failed:
        lines.append("- " + cell(event["status"] + ": " + event.get("reason", "No readable source evidence")) + (" " + link(event["url"]) if event.get("url") else ""))
    lines.append("Rejected lead records: " + str(len(triage["rejected"])) + ". Rejected processing records: " + str(len(processed["rejected"])) + ".")
    lines.extend(["", "Only recorded requirements are evaluated. Short source extracts can omit other requirements; review the full posting before acting.",
                  "This is bounded public research. Missing search results do not prove closure. No private, exclusive or absent-from-all-boards status is established.",
                  "No applications, messages or background monitoring were performed. Local state persists only through the user's authorised host."])
    return {"version": 1, "selected_ids": [job["id"] for job in selected], "mismatch_ids": [job["id"] for job in mismatches],
            "application_routes": routes, "discovered_portals": portals, "markdown": "\n".join(lines) + "\n", "csv": processed["csv"],
            "audit": {"within_bounds": within_bounds, "search_attempts": searches, "page_inspections": pages, "pending_steps": pending,
                      "plan_complete": not pending, "access_failures": failed, "market_complete": False, "paid_calls_reported": 0},
            "stage_sha256": {name: hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                             for name, value in (("plan", plan), ("triage", triage), ("processed", processed))}}


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(16000001)
        if len(raw) > 16000000:
            raise ValueError("input exceeds 16 MB")
        value = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
        print(json.dumps(run(value), ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)[:200]}))
        sys.exit(2)
