"""Literal candidate claim attribution, gap mapping, draft review, and interview briefs."""
import json
import math
import re
import sys

CLAIM_KINDS = {"achievement", "metric", "employer", "date", "qualification", "skill", "other"}
METRIC_RE = re.compile(r"(?:[\$€£₹]\s*\d[\d,.]*(?:[kmb])?|\b\d+(?:\.\d+)?(?:%|\+|x\b|[kmb]\b)|\b\d{1,2}\+?\s+(?:years?|months?|people|engineers|nurses|clients|projects|teams?)\b)", re.I)


def bounded(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("invalid text")
    return value


def norm(value):
    return " ".join(value.casefold().split())


def has_term(haystack, needle):
    return re.search(r"(?<!\w)" + re.escape(norm(needle)) + r"(?!\w)", norm(haystack)) is not None


def load_evidence(items):
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError("at most 200 evidence items")
    evidence = {}
    for item in items:
        if not isinstance(item, dict) or set(item) - {"id", "text", "source", "status", "verification_note"}:
            raise ValueError("invalid evidence item")
        key = bounded(item["id"], 120)
        if key in evidence or item["status"] not in {"declared", "verified", "inferred"}:
            raise ValueError("duplicate evidence ID or invalid status")
        body = bounded(item["text"], 10000)
        source = bounded(item["source"], 300)
        if item["status"] == "verified" and not item.get("verification_note"):
            raise ValueError("verified evidence needs an explicit verification note")
        evidence[key] = {"id": key, "text": body, "source": source, "status": item["status"],
                         "verification_note": bounded(item["verification_note"], 1000) if item.get("verification_note") else None}
    return evidence


def audit_claims(data, evidence):
    claims = data.get("claims", [])
    if not isinstance(claims, list) or len(claims) > 200:
        raise ValueError("at most 200 claims")
    results = []
    for claim in claims:
        statement = bounded(claim["text"], 4000)
        source = evidence.get(claim["evidence_id"])
        supported = bool(source and source["status"] != "inferred" and statement in source["text"])
        results.append({"text": statement, "evidence_id": claim["evidence_id"], "supported_literal_claim": supported,
                        "basis": source["status"] if source else "missing", "warning": "Literal attribution only; review context, subject, dates and entailment."})
    return {"version": 1, "evidence": list(evidence.values()), "claims": results,
            "all_claims_attributed": all(c["supported_literal_claim"] for c in results),
            "privacy": "Keep this result local. Send no candidate documents to job providers."}


def gap_map(data, evidence):
    job = data["job"]
    if not isinstance(job, dict) or set(job) - {"id", "title", "company", "description", "facts", "required_terms"}:
        raise ValueError("invalid job object")
    title, company = bounded(job["title"], 300), bounded(job["company"], 300)
    if job.get("description") is not None:
        bounded(job["description"], 60000)
    facts = job.get("facts", {})
    if not isinstance(facts, dict):
        raise ValueError("invalid job facts")
    terms = job.get("required_terms", [])
    if not isinstance(terms, list) or len(terms) > 50:
        raise ValueError("at most 50 required terms")
    cand = data.get("candidate", {})
    if not isinstance(cand, dict) or set(cand) - {"years", "languages", "qualifications", "mandatory_requirements", "country", "workplace", "seniority"}:
        raise ValueError("invalid candidate object")
    non_inf = [ev for ev in evidence.values() if ev["status"] != "inferred"]
    inf = [ev for ev in evidence.values() if ev["status"] == "inferred"]
    items = []

    def add(cat, req, status, ev_ids, reason):
        items.append({"category": cat, "requirement": req, "status": status, "evidence_ids": ev_ids, "reason": reason})

    for key in ("qualifications", "languages", "mandatory_requirements"):
        if key in facts:
            vals = facts[key].get("value", []) if isinstance(facts[key], dict) else []
            c_list = {norm(bounded(v, 120)) for v in cand.get(key, [])} if isinstance(cand.get(key), list) else None
            for v in vals:
                req = bounded(v, 120)
                ev_ok = [ev["id"] for ev in non_inf if has_term(ev["text"], req)]
                cand_ok = c_list is not None and norm(req) in c_list
                if cand_ok or ev_ok:
                    add(key, req, "covered", ev_ok, "Matched candidate declaration or non-inferred evidence")
                elif any(has_term(ev["text"], req) for ev in inf):
                    add(key, req, "inferred_only", [ev["id"] for ev in inf if has_term(ev["text"], req)], "Only inferred evidence matched; requires direct confirmation")
                elif c_list is not None or non_inf:
                    add(key, req, "gap", [], "Not found in declared capabilities or non-inferred candidate evidence")
                else:
                    add(key, req, "unknown", [], "No candidate declaration or evidence supplied")
    if "experience_min" in facts and isinstance(facts["experience_min"], dict):
        req_y = facts["experience_min"].get("value")
        if "years" in cand:
            y = cand["years"]
            if not isinstance(y, (int, float)) or isinstance(y, bool) or not math.isfinite(y) or y < 0:
                raise ValueError("invalid candidate years")
            add("experience_min", f"{req_y}+ years", "covered" if y >= req_y else "gap", [], f"Candidate years {y} vs {req_y}")
        else:
            add("experience_min", f"{req_y}+ years", "unknown", [], "Candidate experience years not supplied")
    if "countries" in facts and isinstance(facts["countries"], dict):
        allowed = facts["countries"].get("value", [])
        if "country" in cand:
            c_code = bounded(cand["country"], 10)
            add("countries", ",".join(allowed), "covered" if c_code in allowed else "gap", [], f"Candidate country {c_code}")
        else:
            add("countries", ",".join(allowed), "unknown", [], "Candidate country not supplied")
    if "workplace" in facts and isinstance(facts["workplace"], dict):
        wp = bounded(facts["workplace"].get("value", ""), 30)
        if "workplace" in cand:
            add("workplace", wp, "covered" if cand["workplace"] == wp else "gap", [], f"Candidate workplace {cand['workplace']}")
        else:
            add("workplace", wp, "unknown", [], "Candidate workplace preference not supplied")
    if "seniority" in facts and isinstance(facts["seniority"], dict):
        sen = bounded(facts["seniority"].get("value", ""), 30)
        if isinstance(cand.get("seniority"), list) and cand["seniority"]:
            add("seniority", sen, "covered" if sen in cand["seniority"] else "gap", [], f"Candidate seniority {cand['seniority']}")
        else:
            add("seniority", sen, "unknown", [], "Candidate seniority not supplied")
    for raw_t in terms:
        t = bounded(raw_t, 120)
        ev_ok = [ev["id"] for ev in non_inf if has_term(ev["text"], t)]
        if ev_ok:
            add("required_term", t, "covered", ev_ok, "Matched non-inferred candidate evidence")
        elif any(has_term(ev["text"], t) for ev in inf):
            add("required_term", t, "inferred_only", [ev["id"] for ev in inf if has_term(ev["text"], t)], "Matched inferred evidence only")
        else:
            add("required_term", t, "gap", [], "Not found in non-inferred candidate evidence")
    counts = {k: sum(it["status"] == k for it in items) for k in ("covered", "inferred_only", "gap", "unknown")}
    total = len(items)
    summary = {"total": total, **counts, "coverage_ratio": round(counts["covered"] / total, 4) if total else None}
    return {"version": 1, "action": "gap_map", "job_ref": {"id": bounded(job["id"], 100) if job.get("id") else None, "title": title, "company": company},
            "items": items, "summary": summary,
            "disclaimer": "Literal evidence mapping only; does not authenticate credentials, establish legal work rights, or predict hiring probability.",
            "privacy": "Keep this result local. Send no candidate documents to job providers."}


def review_draft(data, evidence):
    draft = bounded(data["draft_text"], 40000)
    claims = data.get("claims", [])
    if not isinstance(claims, list) or len(claims) > 200:
        raise ValueError("at most 200 claims")
    results = []
    for claim in claims:
        kind = claim.get("kind", "other")
        if kind not in CLAIM_KINDS:
            raise ValueError("invalid claim kind")
        stmt = bounded(claim["text"], 4000)
        src = evidence.get(claim["evidence_id"])
        supported = bool(src and src["status"] != "inferred" and stmt in src["text"])
        in_draft = stmt in draft
        results.append({"text": stmt, "evidence_id": claim["evidence_id"], "kind": kind, "in_draft": in_draft,
                        "supported_literal_claim": supported, "basis": src["status"] if src else "missing"})
    ev_blob = norm(" ".join(ev["text"] for ev in evidence.values() if ev["status"] != "inferred"))
    unattributed = sorted({m.strip() for m in METRIC_RE.findall(draft) if norm(m) not in ev_blob})
    all_ok = all(c["supported_literal_claim"] for c in results)
    ready = all(c["supported_literal_claim"] and c["in_draft"] for c in results) and not unattributed
    return {"version": 1, "action": "review_draft", "claims": results, "unattributed_numbers": unattributed,
            "all_claims_attributed": all_ok, "ready_for_user_review": ready,
            "warning": "Literal draft audit only; user must review context, tone, dates and accuracy before sending. Nothing is submitted automatically.",
            "privacy": "Keep this result local. Send no candidate documents to job providers."}


def interview_brief(data, evidence):
    mapped = gap_map(data, evidence)
    facts = data["job"].get("facts", {})
    strengths, gaps, unknowns = [], [], []
    for it in mapped["items"]:
        if it["status"] == "covered":
            quotes = [evidence[eid]["text"][:300] for eid in it["evidence_ids"] if eid in evidence]
            strengths.append({"category": it["category"], "requirement": it["requirement"], "evidence_ids": it["evidence_ids"],
                              "quotes": quotes, "prompt": "Prepare a concrete STAR example grounded strictly in the cited evidence."})
        elif it["status"] in {"gap", "inferred_only"}:
            gaps.append({"category": it["category"], "requirement": it["requirement"], "status": it["status"],
                         "prompt": "Do not invent this credential or metric. Acknowledge the gap honestly and discuss verified adjacent experience or a realistic ramp plan."})
        else:
            unknowns.append({"field": it["category"], "question": f"Confirm candidate alignment for {it['category']} ({it['requirement']})."})
    missing_questions = {
        "countries": "Which work countries or regions are eligible for this role?",
        "workplace": "Is the role onsite, hybrid, or remote, and are there attendance expectations?",
        "salary": "What is the compensation range, currency, and pay period?",
        "sponsorship": "Is visa or work-authorisation sponsorship available if required?",
        "experience_min": "What minimum years of relevant experience are required?",
        "qualifications": "Are specific licences, degrees, or certifications mandatory?",
    }
    for key, q in missing_questions.items():
        if key not in facts:
            unknowns.append({"field": key, "question": q})
    return {"version": 1, "action": "interview_brief", "job_ref": mapped["job_ref"], "summary": mapped["summary"],
            "strengths_to_prepare": strengths, "gaps_to_address": gaps, "unknowns_to_ask_employer": unknowns,
            "disclaimer": "Built solely from supplied job facts and candidate evidence. Never fabricate achievements, metrics, or unverified company claims.",
            "privacy": "Keep this result local. Send no candidate documents to job providers."}


def run(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported version")
    evidence = load_evidence(data["evidence"])
    action = data.get("action", "audit_claims")
    if action == "audit_claims":
        return audit_claims(data, evidence)
    if action == "gap_map":
        return gap_map(data, evidence)
    if action == "review_draft":
        return review_draft(data, evidence)
    if action == "interview_brief":
        return interview_brief(data, evidence)
    raise ValueError("unknown action")


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(2000001)
        if len(raw) > 2000000:
            raise ValueError("input too large")
        result = run(json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON"))))
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)[:200]}))
        sys.exit(2)
