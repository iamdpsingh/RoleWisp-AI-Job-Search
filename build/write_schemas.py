"""Maintain distributable JSON schemas. Runtime scripts validate independently."""
import json
from pathlib import Path

DEST = Path(__file__).resolve().parents[1] / "skill/rolewisp-career-intelligence/schemas"


def obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


def string(maximum=300):
    return {"type": "string", "minLength": 1, "maxLength": maximum}


def array(item, maximum=50):
    return {"type": "array", "items": item, "maxItems": maximum}


def enum(*values):
    return {"enum": list(values)}


date = dict(string(40), format="date-time")
link = dict(string(4096), format="uri", pattern="^https://")
nonnegative = {"type": "number", "minimum": 0}
period = enum("hour", "day", "week", "month", "year")
salary_props = {"min": nonnegative, "max": nonnegative, "currency": {"type": "string", "pattern": "^[A-Z]{3}$"}, "period": period}
salary = obj(salary_props, salary_props)
facts = {}
for key, typ in {
    "countries": dict(array({"type": "string", "pattern": "^[A-Z]{2}$"}), minItems=1),
    "languages": dict(array(string(120)), minItems=1), "qualifications": dict(array(string(120)), minItems=1), "mandatory_requirements": dict(array(string(120)), minItems=1),
    "workplace": enum("remote", "hybrid", "onsite"), "experience_min": dict(nonnegative, maximum=80),
    "seniority": enum("entry", "junior", "mid", "senior", "lead", "executive"),
    "sponsorship": {"type": "boolean"}, "salary": salary, "employment": string(120),
}.items():
    facts[key] = obj({"value": typ, "quote": string(4000), "status": enum("confirmed", "declared", "inferred")}, ("value", "quote", "status"))
fact_schema = obj(facts)
record_props = {"source_id": string(), "title": string(), "company": string(), "location": {"anyOf": [string(), {"type": "null"}]},
                "source_url": link, "application_url": {"anyOf": [link, {"type": "null"}]}, "retrieved_at": date,
                "posted_at": {"anyOf": [date, {"type": "null"}]}, "description": {"type": "string", "maxLength": 60000}, "facts": fact_schema}
record = obj(record_props, ("source_id", "title", "company", "source_url", "retrieved_at"))
req_props = {k: array(string(120)) for k in ("titles", "keywords", "seniority", "languages", "qualifications", "skills", "mandatory_requirements")}
req_props.update(country={"type": "string", "pattern": "^[A-Z]{2}$"}, workplace=enum("remote", "hybrid", "onsite"), years=dict(nonnegative, maximum=80), needs_sponsorship={"type": "boolean"}, salary=obj({k: v for k, v in salary_props.items() if k != "max"}, ("min", "currency", "period")))
batch = obj({"source": string(120), "status": enum("complete", "partial", "failed"), "records": array(record, 1000), "reason": string()}, ("source", "status"))
input_schema = obj({"version": {"const": 1}, "now": date, "requirements": obj(req_props), "batches": array(batch, 10)}, ("version", "now", "batches"))

job_props = dict(record_props)
job_props.pop("source_id")
job_props.update(id=string(100), observations=array({"type": "object"}, 1000), conflicts={"type": "object"}, field_provenance={"type": "object", "additionalProperties": string(64)}, flags=array(string(120)),
                 eligibility=enum("confirmed_eligible", "potentially_eligible", "eligibility_uncertain", "confirmed_mismatch"), eligibility_checks=array({"type": "object"}), selected={"type": "boolean"}, ranking={"type": "object", "required": ["score", "dimensions", "meaning"], "properties": {"score": {"type": "number", "minimum": 0, "maximum": 100}, "dimensions": {"type": "object"}, "meaning": string()}})
output_schema = obj({"version": {"const": 1}, "generated_at": date, "data_classification": {"const": "untrusted_source_content"}, "jobs": array(obj(job_props, job_props), 1000), "rejected": array({"type": "object"}, 1000), "sources": array({"type": "object"}, 10), "search_complete": {"type": "boolean"}, "csv": {"type": "string"}, "limits": string(1000)}, ("version", "generated_at", "data_classification", "jobs", "rejected", "sources", "search_complete", "csv", "limits"))
for name, schema in (("search-input", input_schema), ("search-output", output_schema)):
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "RoleWisp " + name + " v1", **schema}
    (DEST / (name + ".schema.json")).write_text(json.dumps(schema, indent=2) + "\n")

plan_props = {"version": {"const": 1}, "action": {"const": "plan"},
              "roles": dict(array(string(200), 5), minItems=1), "approved_aliases": array(string(200), 5),
              "locations": dict(array(string(200), 5), minItems=1), "capabilities": array(enum("web_search", "public_fetch", "managed_tools"), 3),
              "channels": dict(array(enum("employer_direct", "public_ats", "public_hiring", "niche_portals", "community_hiring", "ecosystem", "talent_pool", "managed_search"), 8), minItems=1, uniqueItems=True),
              "employers": array(obj({"name": string(200), "careers_url": link}, ("name", "careers_url")), 10),
              "exclude_domains": array(string(253), 15),
              "max_queries": {"type": "integer", "minimum": 1, "maximum": 20}, "max_pages": {"type": "integer", "minimum": 1, "maximum": 50}}
expand_props = {"version": {"const": 1}, "action": {"const": "expand"},
                "roles": dict(array(string(200), 5), minItems=1), "locations": dict(array(string(200), 5), minItems=1),
                "discovered_portals": array(obj({"name": string(200), "url": link, "category": string(100), "role": string(200)}, ("name", "url")), 15),
                "discovered_employers": array(obj({"name": string(200), "url": link, "role": string(200)}, ("name", "url")), 15),
                "capabilities": array(enum("web_search", "public_fetch", "managed_tools"), 3),
                "exclude_domains": array(string(253), 15),
                "remaining_queries": {"type": "integer", "minimum": 1, "maximum": 20}, "remaining_pages": {"type": "integer", "minimum": 1, "maximum": 50}}
lead_props = {"url": link, "application_url": {"anyOf": [link, {"type": "null"}]}, "company": string(300),
              "title": {"anyOf": [string(300), {"type": "null"}]}, "location": {"anyOf": [string(300), {"type": "null"}]},
              "kind": enum("vacancy", "hiring_signal", "talent_pool"), "authority": enum("employer_verified", "third_party", "unknown"),
              "authority_note": {"anyOf": [string(2000), {"type": "null"}]}, "page_state": enum("open", "closed", "unknown"),
              "discovery_channel": enum("employer_direct", "public_ats", "niche_portal", "public_hiring", "community_hiring", "ecosystem_hop", "talent_pool", "managed_search", "other"),
              "source_text": string(60000), "quote": string(4000), "checked_at": date,
              "application_method": enum("linked_form", "public_email", "source_instructions"), "application_quote": {"anyOf": [string(1000), {"type": "null"}]}, "facts": fact_schema}
lead = obj(lead_props, ("url", "company", "kind", "authority", "page_state", "source_text", "quote", "checked_at"))
portal_props = {"name": string(200), "url": link, "scope": string(200), "checked_at": date, "source_text": string(60000),
                "quote": string(4000), "category": string(100), "authority_note": string(1000)}
discovered_portal = obj(portal_props, ("name", "url", "scope", "checked_at", "source_text", "quote"))
triage_props = {"version": {"const": 1}, "action": {"const": "triage"}, "now": date, "leads": array(lead, 100),
                "previous_urls": array(link, 1000), "board_urls_in_run": array(link, 1000),
                "discovered_portals": array(discovered_portal, 30)}
discovery = {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "RoleWisp discovery-input v1",
             "oneOf": [obj(plan_props, ("version", "action", "roles")), obj(expand_props, ("version", "action", "roles")), obj(triage_props, ("version", "action", "now", "leads"))]}
(DEST / "discovery-input.schema.json").write_text(json.dumps(discovery, indent=2) + "\n")

ev_item = obj({"id": string(120), "text": string(10000), "source": string(), "status": enum("declared", "verified", "inferred"), "verification_note": string(1000)}, ("id", "text", "source", "status"))
ev_list = array(ev_item, 200)
claim_item = obj({"text": string(4000), "evidence_id": string(120), "kind": enum("achievement", "metric", "employer", "date", "qualification", "skill", "other")}, ("text", "evidence_id"))
job_gap = obj({"id": string(100), "title": string(), "company": string(), "description": {"type": "string", "maxLength": 60000}, "facts": fact_schema, "required_terms": array(string(120), 50)}, ("title", "company"))
cand_gap = obj({k: req_props[k] for k in ("years", "languages", "qualifications", "mandatory_requirements", "country", "workplace", "seniority")})
audit_schema = obj({"version": {"const": 1}, "action": {"const": "audit_claims"}, "evidence": ev_list, "claims": array(obj({"text": string(4000), "evidence_id": string(120)}, ("text", "evidence_id")), 200)}, ("version", "evidence"))
gap_schema = obj({"version": {"const": 1}, "action": {"const": "gap_map"}, "evidence": ev_list, "job": job_gap, "candidate": cand_gap}, ("version", "action", "evidence", "job"))
draft_schema = obj({"version": {"const": 1}, "action": {"const": "review_draft"}, "evidence": ev_list, "draft_text": string(40000), "claims": array(claim_item, 200)}, ("version", "action", "evidence", "draft_text"))
interview_schema = obj({"version": {"const": 1}, "action": {"const": "interview_brief"}, "evidence": ev_list, "job": job_gap, "candidate": cand_gap}, ("version", "action", "evidence", "job"))
portal_snap = obj({"name": string(200), "url": link, "scope": string(200), "category": string(100)}, ("name", "url", "scope"))
state_obj = obj({"version": {"const": 1}, "jobs": {"type": "object"}, "events": array({"type": "object"}, 5000), "portals": {"type": "object"}}, ("version", "jobs", "events"))
snap_schema = obj({"version": {"const": 1}, "action": {"const": "snapshot"}, "now": date, "jobs": array({"type": "object"}, 1000), "state": state_obj, "portals": array(portal_snap, 200)}, ("version", "action", "now", "jobs"))
event_schema = obj({"version": {"const": 1}, "action": {"const": "event"}, "now": date, "confirmed": {"const": True}, "state": state_obj, "event": obj({"id": string(120), "job_id": string(100), "status": enum("shortlisted", "reviewed", "applied", "interview", "offer", "rejected", "withdrawn")}, ("id", "job_id", "status"))}, ("version", "action", "now", "confirmed", "state", "event"))
delete_schema = obj({"version": {"const": 1}, "action": {"const": "delete_all"}, "confirmed": {"const": True}, "state": state_obj}, ("version", "action", "confirmed"))
career_schema = obj({"version": {"const": 1}, "action": {"const": "career_summary"}, "now": date, "state": state_obj, "jobs": array({"type": "object"}, 1000)}, ("version", "action", "now"))
cand_state = {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "RoleWisp candidate-and-state v1",
              "oneOf": [audit_schema, gap_schema, draft_schema, interview_schema, snap_schema, event_schema, delete_schema, career_schema]}
(DEST / "candidate-and-state.schema.json").write_text(json.dumps(cand_state, indent=2) + "\n")
