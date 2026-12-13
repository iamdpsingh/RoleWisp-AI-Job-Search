# RoleWisp Architecture

RoleWisp separates **untrusted live web acquisition** (performed by the host AI agent's native search or browser tools) from **deterministic local verification and processing** (performed by six self-contained Python 3.10+ standard-library scripts communicating strictly via JSON on stdin and stdout).

## Design Principles

1. **Zero Backend & Zero Network in Scripts**: None of the shipped `.py` scripts open sockets, read environment variables, touch the filesystem, execute subprocesses, or import non-stdlib libraries.
2. **Untrusted Content Boundary**: Scraped job descriptions and candidate notes are treated purely as data (`observations`), scanned for suspicious instruction-injection markers, escaped cleanly in Markdown (`cell()`), and formula-neutralized (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed) in CSV exports.
3. **Never Upgrade Absence to Confirmation**: Missing remote-country rules, visa sponsorship, or clearance facts remain explicit `unknown` hard gates rather than optimistic passes.
4. **Honest Bounded Accounting**: Hop-1 and Hop-2 queries share one explicit budget enforced by `finish_search.py`. Failed HTTP requests, bot-protected pages, and JS shells stay visible in the final audit.

---

## Two-Hop Low-Visibility Discovery Flow

```text
User Goals & Optional Mega-Board Exclusions (exclude_domains)
   │
   ▼
[1] discover_opportunities.py (action: "plan")
   │  Generates Hop-1 queries across:
   │   - employer career sites
   │   - public ATS boards
   │   - niche_portals (specialist boards)
   │   - community_hiring (association/forum/newsletter threads)
   │   - public signals & directories
   ▼
[2] finish_search.py (action: "check_next")  ──► Host search_web / HTTP / browser
   │  Pre-flights every search & page read against shared max_queries / max_pages
   │
   ├──► Newly found specialist portals or direct employer career hubs
   │         │
   │         ▼
   │    [3] discover_opportunities.py (action: "expand")
   │         Generates Hop-2 site-scoped queries with optional per-target `role`
   │         pinning within the remaining budget -> finish_search.py check_next
   ▼
[4] discover_opportunities.py (action: "triage")
      Validates `discovered_portals` (rejecting non-public/mega-board/uninspected URLs)
      Separates leads into:
        - `source_backed_vacancy`  ──► enters process_jobs.py
        - `hiring_signal`
        - `talent_pool`
        - `closed`
        - `unverified_lead`
```

---

## Deterministic Processing Pipeline (`process_jobs.py`)

1. **Envelope & Record Validation**: Verifies schema version (`1`), ISO-8601 timezone-aware timestamps, and public HTTP(S) URLs (blocking private/loopback/link-local IP literals). Rejects invalid records into `rejected[]` with exact failure reasons while preserving valid records.
2. **Conservative + Cross-Host Syndicated Deduplication**:
   - **Strong identity merge**: Matches records sharing identical `source + source_id`, normalized `application_url` (when qualified beyond a root homepage), or matching `(employer, title, url)` rules.
   - **Strict syndicated merge (`syndicated_content_match`)**: Cross-source, cross-host records with identical normalized title, company, non-empty location, and normalized description (`>= 40` chars) merge into one unique job while retaining *all* `observations[]` and conflict flags.
3. **Hard-Gate Evaluation (`pass` / `fail` / `unknown`)**:
   - Evaluates `country`, `workplace`, `years`, `languages`, `licences`, and `mandatory_requirements`.
   - Any explicit `fail` marks `selected: false` (`hard_mismatches`). Any `unknown` gate keeps eligible candidates strictly in `potentially_eligible` and lists missing evidence explicitly.
4. **Explainable Ranking**: Sorts selected candidates deterministically using explicit preference weights and lexical tie-breakers across Python runs.

---

## Reconciliation & Verification (`finish_search.py`)

Before emitting final Markdown, JSON, and formula-escaped CSV artifacts, `finish_search.py` audits consistency across the entire run:

- Verifies Hop-1 + Hop-2 (`expanded_plan`) counts never exceed `max_queries` or `max_pages`.
- Verifies every `source_backed_vacancy` and every `discovered_portals` entry has a completed page inspection in `activity[]`.
- Reconciles `triage` counts, `rejected` records, and `process_jobs` totals so no job or failure can be silently omitted.

---

## Local Candidate & State Extensions

- **`candidate_evidence.py`**:
  - `audit_claims`: Checks every claim string against declared local `evidence[]` quotes.
  - `gap_map`: Maps posting requirements against evidence (`covered`, `partial`, `missing`).
  - `review_draft`: Combines claim attribution with regex detection of unattributed metrics (`%`, currencies, headcounts, multipliers) in draft cover letters or resume bullets.
  - `interview_brief`: Emits evidence-grounded STAR talking points, honest gap prompts, and employer clarification questions.
- **`local_state.py`**:
  - `snapshot`: Computes deterministic diffs across repeat user-run searches (`new_jobs`, `changed_jobs`, `missing_jobs`, and `portal_changes`) without assuming missing postings are closed.
  - `event`: Logs explicit user-confirmed application state transitions.
  - `career_summary`: Produces sample-disclosed analytics across pipeline counts, recurring requirements, frequent gaps, and discovered portals.

---

## Related Skill References

- [contracts.md](../skill/rolewisp-career-intelligence/references/contracts.md)
- [discovery.md](../skill/rolewisp-career-intelligence/references/discovery.md)
- [low-visibility-playbook.md](../skill/rolewisp-career-intelligence/references/low-visibility-playbook.md)
- [application-and-interview.md](../skill/rolewisp-career-intelligence/references/application-and-interview.md)
- [local-and-candidate.md](../skill/rolewisp-career-intelligence/references/local-and-candidate.md)
- [workflow.md](../skill/rolewisp-career-intelligence/references/workflow.md)
