# RoleWisp Usage Guide

This guide walks through concrete script invocations and typical agent workflows for RoleWisp v1.0.0.

## Prerequisites

- **Python 3.10+** (standard library only for all runtime scripts)
- An AI coding agent or CLI host able to run Python subprocesses via stdin/stdout JSON and read public web pages (for live discovery).

> Never interpolate untrusted web or job-description text directly into shell commands. Always pipe JSON via `stdin` or a temporary JSON file.

---

## End-to-End CLI Walkthrough

### 1. Plan Hop 1 Discovery (`discover_opportunities.py`)

Plan searches while optionally filtering out saturated mega-boards (`exclude_domains`):

```sh
python3 skill/rolewisp-career-intelligence/scripts/discover_opportunities.py <<'EOF'
{
  "version": 1,
  "action": "plan",
  "roles": ["Environmental Engineer"],
  "location": "United States",
  "workplace": "hybrid",
  "exclude_domains": ["indeed.com", "linkedin.com", "glassdoor.com", "ziprecruiter.com"],
  "max_queries": 8,
  "max_pages": 16
}
EOF
```

### 2. Guard Each Search/Page Read (`finish_search.py check_next`)

Before executing a web query or inspecting a URL, validate the next step against your shared cap:

```sh
python3 skill/rolewisp-career-intelligence/scripts/finish_search.py <<'EOF'
{
  "version": 1,
  "action": "check_next",
  "plan": { "max_queries": 8, "max_pages": 16, "queries": [] },
  "activity": [],
  "next_event": {
    "kind": "search",
    "query": "environmental engineer careers \"specialist\"",
    "channel": "niche_portals"
  }
}
EOF
```

### 3. Expand Into Discovered Specialist Portals (Hop 2)

Once Hop 1 surfaces a niche portal (e.g., `ecojobs.com`) or direct employer careers hub, drill down with optional per-target `role` pinning:

```sh
python3 skill/rolewisp-career-intelligence/scripts/discover_opportunities.py <<'EOF'
{
  "version": 1,
  "action": "expand",
  "plan": { "roles": ["Environmental Engineer"], "location": "United States", "max_queries": 8, "max_pages": 16 },
  "used_queries": 4,
  "targets": [
    { "domain": "ecojobs.com", "kind": "niche_portal", "role": "Environmental Engineer" },
    { "domain": "ctbuh.org", "kind": "niche_portal", "role": "Structural Engineer" }
  ]
}
EOF
```

### 4. Triage Inspected Pages (`discover_opportunities.py triage`)

Classify every inspected URL (`source_backed_vacancy`, `hiring_signal`, `talent_pool`, `closed`, `unverified_lead`) and register `discovered_portals`. Only `source_backed_vacancy` entries flow into `processing_batch`.

### 5. Process, Dedup & Rank (`process_jobs.py`)

Run deterministic dedup, hard-gate evaluation, and ranking on the bundled example envelope:

```sh
python3 skill/rolewisp-career-intelligence/scripts/process_jobs.py < skill/rolewisp-career-intelligence/examples/search-input.json
```

### 6. Reconcile & Export Final Report (`finish_search.py`)

Pass `plan`, `expanded_plan` (if Hop 2 ran), `activity`, `triage`, and `processed` into `finish_search.py` to emit the audited Markdown report, structured JSON, and formula-escaped RFC 4180 CSV.

---

## Candidate Prep & Local Analytics

### Map Posting Requirements & Review Drafts (`candidate_evidence.py`)

- `audit_claims`: Attributes bullet points strictly to `evidence_id` entries.
- `gap_map`: Compares posting requirements against declared local evidence.
- `review_draft`: Scans draft cover letter / resume text for unattributed numbers, percentages, currencies, and multipliers alongside claim attribution.
- `interview_brief`: Builds evidence-grounded STAR talking points, honest gap responses, and clarifying questions for the interviewer.

### Save Snapshots & Summarize Trends (`local_state.py`)

- `snapshot`: Saves jobs and optional `discovered_portals` to a private user-approved file and reports changes on subsequent runs.
- `event`: Logs explicit user-confirmed pipeline actions (`reviewed`, `applied`, `interviewing`, `rejected`, `withdrawn`, `offer`).
- `career_summary`: Produces sample-disclosed counts across pipeline stages, recurring gaps, and portal coverage.
- `delete_all`: Clears saved state explicitly on confirmed user request.

---

## Schemas & Examples

- [discovery-input.schema.json](../skill/rolewisp-career-intelligence/schemas/discovery-input.schema.json)
- [search-input.schema.json](../skill/rolewisp-career-intelligence/schemas/search-input.schema.json)
- [search-output.schema.json](../skill/rolewisp-career-intelligence/schemas/search-output.schema.json)
- [candidate-and-state.schema.json](../skill/rolewisp-career-intelligence/schemas/candidate-and-state.schema.json)
- [examples/search-input.json](../skill/rolewisp-career-intelligence/examples/search-input.json)
