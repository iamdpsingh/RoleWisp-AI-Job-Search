# Local state and candidate evidence

All scripts take version=1 JSON and return JSON. They accept no file paths.
Use a user-approved private result location. Do not place candidate data in Git.
If persistence is unavailable, return the state as a result and disclose that it
will not be recalled automatically. Do not set up a background job implicitly.

local_state.py:
- snapshot: now, jobs (processor output jobs), optional state and optional portals
  (up to 200 validated `{name, url, scope, category?}` portals). Returns revised
  state, added/changed fields, optional portal_changes, and not_observed IDs. Absence
  does not mean closure.
- event: now, state, confirmed=true and event {id,job_id,status}. Status can be
  shortlisted, reviewed, applied, interview, offer, rejected or withdrawn. An
  event records the user's statement; it does not perform the external action.
- delete_all: confirmed=true, optional state. Returns empty state. The agent must
  carry out the user's requested replacement/deletion of their selected artifact.
- career_summary: now, optional state, optional jobs (processed jobs). Returns
  sample counts, eligibility breakdown, pipeline funnel, recurring requirements,
  recurring gaps (mismatches/unknowns), portal inventory and sample-only disclosure.

State holds up to 2,000 job summaries, 200 portals and 5,000 status events. It retains
no full description or CV. An exact repeated event ID is idempotent. Changed payloads
for the same event ID fail. Never claim a user applied merely because a draft exists.

candidate_evidence.py: see [application-and-interview.md](application-and-interview.md).
Supports `audit_claims` (default), `gap_map`, `review_draft` (literal claims plus
unattributed metric scan) and `interview_brief`. Evidence item
{id,text,source,status,verification_note?}. Status is declared, verified or inferred.
Verified requires a note that describes actual verification. The script does not
independently authenticate that note. Only declared/verified evidence passes literal
claim attribution or requirement coverage. Review context and ownership even when a
literal claim passes. Do not use a substring to strip a negation.

Application, interview and career workflow: use `gap_map` to map posting requirements
to evidence and label gaps; draft only supported claims; run `review_draft` as an
independent check before user review; use `interview_brief` for STAR prep and employer
questions; use `career_summary` with explicit sample-size disclosure. PDF/LaTeX
rendering, ATS parse verification and automatic submissions are not included.
