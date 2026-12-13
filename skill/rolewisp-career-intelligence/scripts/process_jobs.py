"""RoleWisp v1: deterministic, offline observation processing. No external I/O."""
import csv
import hashlib
import io
import ipaddress
import json
import math
import re
import sys
import unicodedata
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

LIMIT = 4_000_000
FACTS = {"countries", "workplace", "experience_min", "seniority", "sponsorship",
         "languages", "qualifications", "salary", "employment", "mandatory_requirements"}


def text(value, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("invalid text")
    if any(unicodedata.category(c) in {"Cc", "Cf"} and c not in "\n\t\r" for c in value):
        raise ValueError("control or invisible character")
    return unicodedata.normalize("NFC", value.strip())


def norm(value):
    return " ".join(value.casefold().split())


def stamp(value):
    value = text(value, 40)
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp needs timezone")
    return result.astimezone(timezone.utc)


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def url(value):
    value = text(value, 4096)
    if re.search(r"\s|\\|%(?:0[0-9a-f]|1[0-9a-f]|7f)", value, re.IGNORECASE):
        raise ValueError("unsafe URL characters")
    parts = urlsplit(value)
    if parts.scheme.lower() != "https" or parts.username or parts.password or parts.port not in (None, 443):
        raise ValueError("public HTTPS URL required")
    host = (parts.hostname or "").encode("idna").decode().lower().rstrip(".")
    if "." not in host or host.endswith((".local", ".localhost", ".internal", ".test", ".invalid")):
        raise ValueError("nonpublic host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal not allowed")
    if not re.fullmatch(r"[a-z0-9.-]+", host) or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", p) for p in host.split(".")):
        raise ValueError("invalid host")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.casefold().startswith("utm_") and k.casefold() not in {"gh_src", "gclid", "fbclid"}]
    return urlunsplit(("https", host, parts.path or "/", urlencode(sorted(query)), parts.fragment))


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def strong_link(value):
    if not value:
        return False
    p = urlsplit(value)
    generic = p.path.rstrip("/").casefold() in {"", "/apply", "/jobs", "/careers", "/careers/apply"}
    ids = {"id", "job", "jobid", "job_id", "posting", "postingid", "requisitionid", "requisition_id"}
    fragment_id = re.search(r"(?:job|req|posting)[/_=:-]?[a-z]*[0-9][a-z0-9_-]*", p.fragment, re.IGNORECASE)
    return not generic or bool(fragment_id) or any(k.casefold() in ids and v for k, v in parse_qsl(p.query))


def sha(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def host_of(o):
    return urlsplit(o["application_url"] or o["source_url"]).hostname


def syndicated(a, b):
    return (a["source"] != b["source"] and host_of(a) != host_of(b) and bool(a["location"]) and len(norm(a["description"])) >= 40 and all(norm(a[k] or "") == norm(b[k] or "") for k in ("company", "title", "location", "description")))


def fact(name, data, body):
    if not isinstance(data, dict) or set(data) != {"value", "quote", "status"}:
        raise ValueError("fact needs value, quote and status")
    if data["status"] not in {"confirmed", "declared", "inferred"}:
        raise ValueError("invalid fact status")
    quote = text(data["quote"], 4000)
    if quote not in body:
        raise ValueError("fact quote absent from source text")
    value = data["value"]
    if name in {"countries", "languages", "qualifications", "mandatory_requirements"}:
        if not isinstance(value, list) or not 1 <= len(value) <= 50:
            raise ValueError("fact requires bounded nonempty list")
        value = sorted({text(v, 120) for v in value}, key=lambda v: (norm(v), v))
        if name == "countries" and any(not re.fullmatch("[A-Z]{2}", v) for v in value):
            raise ValueError("countries require ISO alpha-2 codes; no global inference")
    elif name == "experience_min":
        if not number(value) or value > 80:
            raise ValueError("invalid experience")
    elif name == "sponsorship":
        if not isinstance(value, bool):
            raise ValueError("sponsorship must be boolean")
    elif name == "workplace":
        if value not in {"remote", "hybrid", "onsite"}:
            raise ValueError("invalid workplace")
    elif name == "seniority":
        if value not in {"entry", "junior", "mid", "senior", "lead", "executive"}:
            raise ValueError("invalid seniority")
    elif name == "salary":
        if not isinstance(value, dict) or set(value) != {"min", "max", "currency", "period"}:
            raise ValueError("invalid salary structure")
        if not number(value["min"]) or not number(value["max"]) or value["min"] > value["max"]:
            raise ValueError("invalid salary range")
        if not re.fullmatch("[A-Z]{3}", str(value["currency"])) or value["period"] not in {"hour", "day", "week", "month", "year"}:
            raise ValueError("invalid salary unit")
    else:
        value = text(value, 120)
    return {"value": value, "quote": quote, "status": data["status"]}


def observe(data, batch, now):
    if not isinstance(data, dict) or set(data) - {"source_id", "title", "company", "location", "source_url", "application_url", "retrieved_at", "posted_at", "description", "facts"}:
        raise ValueError("unknown record fields")
    r = {k: text(data[k], 300) for k in ("source_id", "title", "company")}
    r["source"] = batch
    r["location"] = text(data["location"], 300) if data.get("location") else None
    r["source_url"] = url(data["source_url"])
    r["application_url"] = url(data["application_url"]) if data.get("application_url") else None
    r["original_source_url"] = data["source_url"]
    r["original_application_url"] = data.get("application_url")
    r["retrieved_at"] = iso(stamp(data["retrieved_at"]))
    if stamp(r["retrieved_at"]) > now:
        raise ValueError("retrieval timestamp is in the future")
    r["posted_at"] = iso(stamp(data["posted_at"])) if data.get("posted_at") else None
    body = text(data["description"], 60000) if data.get("description") else ""
    r["description"] = body
    facts = data.get("facts", {})
    if not isinstance(facts, dict) or set(facts) - FACTS:
        raise ValueError("unknown fact")
    r["facts"] = {k: fact(k, v, body) for k, v in sorted(facts.items())}
    r["flags"] = ["future_posted_date"] if r["posted_at"] and stamp(r["posted_at"]) > now else []
    patterns = {"instruction_like_text": r"ignore.{0,30}(instructions|previous)|system\s*prompt|run_tool|exfiltrat|curl\s|\b(?:bash|powershell)\s+-",
                "suspicious_recruitment_text": r"pay.{0,25}(fee|deposit)|send.{0,20}(passport|bank|password)|crypto.{0,20}(payment|deposit)"}
    for flag, pattern in patterns.items():
        if re.search(pattern, body, re.IGNORECASE | re.DOTALL):
            r["flags"].append(flag)
    r["observation_id"] = sha(r)
    return r


def requirements(data):
    if not isinstance(data, dict) or set(data) - {"titles", "keywords", "country", "workplace", "years", "seniority", "needs_sponsorship", "languages", "qualifications", "salary", "skills", "mandatory_requirements"}:
        raise ValueError("unknown requirement")
    for key in ("titles", "keywords", "seniority", "languages", "qualifications", "skills", "mandatory_requirements"):
        if key in data:
            if not isinstance(data[key], list) or len(data[key]) > 50:
                raise ValueError("invalid requirement list")
            for item in data[key]:
                text(item, 120)
    if "country" in data and not re.fullmatch("[A-Z]{2}", str(data["country"])):
        raise ValueError("country needs ISO alpha-2")
    if "workplace" in data and data["workplace"] not in {"remote", "hybrid", "onsite"}:
        raise ValueError("invalid workplace requirement")
    if "years" in data and (not number(data["years"]) or data["years"] > 80):
        raise ValueError("invalid candidate years")
    if "needs_sponsorship" in data and not isinstance(data["needs_sponsorship"], bool):
        raise ValueError("invalid sponsorship requirement")
    if "salary" in data:
        s = data["salary"]
        if not isinstance(s, dict) or set(s) != {"min", "currency", "period"} or not number(s["min"]) or not re.fullmatch("[A-Z]{3}", str(s["currency"])) or s["period"] not in {"hour", "day", "week", "month", "year"}:
            raise ValueError("invalid salary requirement")
    return data


def contains(haystack, needle):
    return re.search(r"(?<!\w)" + re.escape(norm(needle)) + r"(?!\w)", norm(haystack)) is not None


def assess(job, req, now):
    checks = []
    def check(name, result, reason):
        checks.append({"requirement": name, "state": result, "reason": reason})
    facts = job["facts"]
    for name, key in (("country", "countries"), ("workplace", "workplace"), ("years", "experience_min"),
                      ("seniority", "seniority"), ("needs_sponsorship", "sponsorship"),
                      ("languages", "languages"), ("qualifications", "qualifications"), ("salary", "salary"), ("mandatory_requirements", "mandatory_requirements")):
        if name not in req or (name == "seniority" and req[name] == []) or (name == "needs_sponsorship" and req[name] is False):
            if name in {"mandatory_requirements", "qualifications", "languages"} and key in facts:
                check(name, "unknown", "Candidate declarations not supplied")
            continue
        f = facts.get(key)
        if not f or f["status"] != "confirmed" or key in job["conflicts"]:
            check(name, "unknown", "Missing, conflicting or unconfirmed source evidence")
            continue
        value, wanted = f["value"], req[name]
        if name in {"country", "seniority"}:
            passed = wanted in value if name == "country" else value in wanted
        elif name == "years":
            passed = wanted >= value
        elif name == "needs_sponsorship":
            passed = value is True
        elif name in {"languages", "qualifications", "mandatory_requirements"}:
            passed = {norm(v) for v in value} <= {norm(v) for v in wanted}
        elif name == "salary":
            if (value["currency"], value["period"]) != (wanted["currency"], wanted["period"]):
                check(name, "unknown", "Salary currency or period differs; no conversion")
                continue
            if value["min"] < wanted["min"] <= value["max"]:
                check(name, "unknown", "Range overlaps threshold; minimum is not assured")
                continue
            passed = value["min"] >= wanted["min"]
        else:
            passed = value == wanted
        check(name, "pass" if passed else "mismatch", f["quote"])
    body = job["title"] + " " + job["description"]
    for name, field in (("titles", job["title"]), ("keywords", body)):
        if req.get(name):
            if "title" in job["conflicts"] or (name == "keywords" and "description" in job["conflicts"]):
                check(name, "unknown", "Conflicting source text; review before confirming the match")
                continue
            passed = any(contains(field, v) for v in req[name]) if name == "titles" else all(contains(field, v) for v in req[name])
            check(name, "pass" if passed else "mismatch", "Literal term match" if passed else "Requested terms not matched")
    states = [c["state"] for c in checks]
    job["eligibility"] = ("confirmed_mismatch" if "mismatch" in states else
                          "potentially_eligible" if "unknown" in states and "pass" in states else
                          "eligibility_uncertain" if "unknown" in states or not states else "confirmed_eligible")
    job["eligibility_checks"] = checks
    job["selected"] = "mismatch" not in states
    skills = req.get("skills", [])
    matched = [s for s in skills if contains(body, s)]
    dims = {"skill_alignment": {"points": round(35 * len(matched) / len(skills), 2) if skills else 0, "max": 35, "evidence": matched},
            "title_alignment": {"points": 25 if req.get("titles") and any(contains(job["title"], t) for t in req["titles"]) else 0, "max": 25, "evidence": job["title"]}}
    for dim, key, weight in (("experience_alignment", "years", 10), ("compensation", "salary", 10), ("geography", "country", 10)):
        matches = [c for c in checks if c["requirement"] == key]
        dims[dim] = {"points": weight if matches and matches[0]["state"] == "pass" else 0, "max": weight, "evidence": matches}
    age = (now - stamp(job["posted_at"])).total_seconds() / 86400 if job["posted_at"] else None
    dims["freshness"] = {"points": 5 if age is not None and 0 <= age <= 30 else 0, "max": 5, "evidence": job["posted_at"]}
    dims["data_completeness"] = {"points": round(5 * sum(bool(job.get(k)) for k in ("location", "description", "posted_at", "application_url", "facts")) / 5, 2), "max": 5, "evidence": "Present fields; not source credibility"}
    job["ranking"] = {"score": round(sum(d["points"] for d in dims.values()), 2), "dimensions": dims,
                      "unscored": ["career_alignment", "source_confidence", "preferences_not_supplied"], "meaning": "Preference alignment, not hiring probability"}


def process(data):
    if not isinstance(data, dict) or set(data) - {"version", "now", "requirements", "batches"} or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported input envelope")
    now = stamp(data["now"])
    req = requirements(data.get("requirements", {}))
    batches = data["batches"]
    if not isinstance(batches, list) or len(batches) > 10:
        raise ValueError("at most 10 source batches")
    errors, observations, completeness = [], [], []
    count = 0
    for batch in batches:
        if not isinstance(batch, dict) or set(batch) - {"source", "status", "records", "reason"} or batch.get("status") not in {"complete", "partial", "failed"}:
            raise ValueError("invalid batch")
        source = text(batch["source"], 120)
        records = batch.get("records", [])
        if not isinstance(records, list) or (batch["status"] == "failed" and records):
            raise ValueError("invalid batch records")
        count += len(records)
        if count > 1000:
            raise ValueError("at most 1000 observations")
        completeness.append({"source": source, "status": batch["status"], "received": len(records), "reason": text(batch["reason"], 300) if batch.get("reason") else None})
        for index, record in enumerate(records):
            try:
                observations.append(observe(record, source, now))
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                errors.append({"source": source, "index": index, "error": str(exc)[:200]})
    observations = sorted({o["observation_id"]: o for o in observations}.values(), key=lambda o: o["observation_id"])
    groups = []
    for o in observations:
        hits, syn = [], set()
        for idx, g in enumerate(groups):
            strong = any((o["source"], o["source_id"]) == (x["source"], x["source_id"]) or
                         (strong_link(o["application_url"]) and o["application_url"] == x["application_url"] and
                          all(norm(o[k] or "") == norm(x[k] or "") for k in ("company", "title", "location"))) for x in g)
            if strong or any(syndicated(o, x) for x in g):
                hits.append((idx, g))
                if not strong:
                    syn.add(idx)
        id_hits = [g for _, g in hits if any((o["source"], o["source_id"]) == (x["source"], x["source_id"]) for x in g)]
        if id_hits:
            id_hits[0].append(o)
            if len(hits) > 1:
                o["flags"].append("ambiguous_identity")
        elif len(hits) == 1:
            idx, g = hits[0]
            g.append(o)
            if idx in syn:
                o["flags"].append("syndicated_content_match")
        else:
            if hits:
                o["flags"].append("ambiguous_identity")
            groups.append([o])
    jobs = []
    for group in groups:
        donors = sorted(group, key=lambda o: (o["retrieved_at"], o["observation_id"]), reverse=True)
        job = {k: donors[0][k] for k in ("title", "company", "location", "description", "posted_at", "application_url", "source_url", "retrieved_at")}
        identities = sorted({(o["source"], o["source_id"]) for o in group})
        job["id"] = "rw_" + sha(identities[0])[:24]
        job["facts"], job["conflicts"], job["field_provenance"] = {}, {}, {}
        for key in ("title", "company", "location", "description", "posted_at", "application_url") + tuple(sorted(FACTS)):
            values = [(o, o["facts"].get(key) if key in FACTS else o.get(key)) for o in donors]
            values = [(o, v) for o, v in values if v is not None and v != ""]
            if not values:
                continue
            donor, chosen = values[0]
            if key in FACTS:
                job["facts"][key] = chosen
            else:
                job[key] = chosen
            job["field_provenance"][key] = donor["observation_id"]
            signatures = {json.dumps(v["value"] if key in FACTS else v, sort_keys=True, ensure_ascii=False) for _, v in values}
            if len(signatures) > 1:
                job["conflicts"][key] = [{"observation_id": o["observation_id"], "value": v} for o, v in values]
        job["observations"] = donors
        job["flags"] = sorted({flag for o in group for flag in o["flags"]})
        assess(job, req, now)
        jobs.append(job)
    jobs.sort(key=lambda j: (not j["selected"], -j["ranking"]["score"], norm(j["company"]), norm(j["title"]), j["id"]))
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["id", "title", "company", "location", "eligibility", "score", "application_url"])
    for j in jobs:
        cells = [j["id"], j["title"], j["company"], j["location"] or "", j["eligibility"], j["ranking"]["score"], j["application_url"] or j["source_url"]]
        writer.writerow(["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in cells])
    return {"version": 1, "generated_at": iso(now), "data_classification": "untrusted_source_content",
            "jobs": jobs, "rejected": errors, "sources": sorted(completeness, key=lambda s: (s["source"], s["status"])),
            "search_complete": all(s["status"] == "complete" for s in completeness) and not errors and bool(completeness),
            "csv": stream.getvalue(), "limits": "No live validation, legitimacy guarantee, legal eligibility inference or salary conversion"}


def main():
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("input exceeds 4 MB")
        data = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
        print(json.dumps(process(data), ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)[:200], "version": 1}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
