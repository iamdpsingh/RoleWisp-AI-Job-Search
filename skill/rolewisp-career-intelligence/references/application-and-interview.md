# Application, interview, and career intelligence

Use these local, standard-library actions when the user wants evidence-grounded
application prep, draft checking, interview preparation, or sample-bounded career
summaries. Keep all candidate documents local. Never send CVs to job providers or
submit applications automatically.

Schema: [../schemas/candidate-and-state.schema.json](../schemas/candidate-and-state.schema.json).

## 1. Requirement-to-evidence gap map (`candidate_evidence.py`, `action=gap_map`)

- **Input**: `version=1`, `action="gap_map"`, `evidence` (up to 200 items with
  `id`, `text`, `source`, `status` in `declared`/`verified`/`inferred`, plus
  `verification_note` when `verified`), `job` (`title`, `company`, optional `id`,
  `description`, `facts`, `required_terms`), and optional `candidate` declarations.
- **Behaviour**: Maps posting facts (`qualifications`, `languages`,
  `mandatory_requirements`, `experience_min`, `countries`, `workplace`, `seniority`)
  and `required_terms` to `covered`, `inferred_only`, `gap`, or `unknown`.
- **Rule**: `inferred` evidence never passes as `covered`. Missing declarations
  for experience, country, workplace, or seniority stay `unknown`.

## 2. Independent draft audit (`candidate_evidence.py`, `action=review_draft`)

- **Input**: `version=1`, `action="review_draft"`, `evidence`, `draft_text` (up to
  40,000 characters), and `claims` (`text`, `evidence_id`, optional `kind`).
- **Behaviour**:
  - Checks that every claim appears literally in `draft_text` (`in_draft`) and in
    a `declared` or `verified` item (`supported_literal_claim`).
  - Scans `draft_text` for explicit numeric/currency/percentage/team-size metrics and
    reports any metric absent from non-inferred evidence in `unattributed_numbers`.
- **Rule**: Only set `ready_for_user_review=true` when every claim is attributed,
  present in `draft_text`, and `unattributed_numbers` is empty. User review is always
  required before any external submission.

## 3. Evidence-backed interview brief (`candidate_evidence.py`, `action=interview_brief`)

- **Input**: Same envelope as `gap_map` with `action="interview_brief"`.
- **Behaviour**: Produces:
  - `strengths_to_prepare`: `covered` requirements paired with cited evidence quotes
    and STAR preparation prompts.
  - `gaps_to_address`: `gap` and `inferred_only` items with honest framing guidance.
  - `unknowns_to_ask_employer`: clarification questions for missing job facts
    (`countries`, `workplace`, `salary`, `sponsorship`, `experience_min`,
    `qualifications`) and unverified candidate alignments.
- **Rule**: Never fabricate achievements, metrics, or unverified company claims.

## 4. Sample-disclosed career summary (`local_state.py`, `action=career_summary`)

- **Input**: `version=1`, `action="career_summary"`, `now` (timezone-aware ISO
  timestamp), optional `state`, and optional `jobs` (up to 1,000 processed jobs).
- **Behaviour**: Summarises `sample` size, `eligibility_breakdown`, `pipeline_funnel`,
  `recurring_requirements`, `recurring_gaps` (mismatches and unknowns), and
  `portal_inventory`.
- **Rule**: Every report must keep the returned `disclosure` visible: small search
  samples are not a labour-market census, salary benchmark, or hiring forecast.

## Explicit limits

- No PDF or LaTeX compilation, ATS layout rendering, or automated portal submission
  is bundled in this release.
- Literal substring checks do not replace human review of dates, context, or ownership.
