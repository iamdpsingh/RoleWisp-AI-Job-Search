# Changelog

## 1.0.0 — 13 December 2026

- Packaged standalone public release (`RoleWisp-AI-Job-Search`) and Agensi Step 3 upload archive (`release/rolewisp-agensi-1.0.0.zip`).
- Added explicit 8-point Agensi security preflight check in `build/package.py` and `tests/test_contracts.py` (`87` tests passing, zero Ruff lint issues).
- Polished `SKILL.md` and `NOTICE.txt` for clean public distribution while preserving all conservative eligibility, provenance, and safety boundaries.

## 0.7.0 — 13 December 2026

- Implemented `gap_map`, `review_draft` (claim attribution + unattributed metric scan), and `interview_brief` in `candidate_evidence.py`, keeping default `audit_claims` backward-compatible.
- Implemented sample-disclosed `career_summary` analytics in `local_state.py`.
- Added optional per-target `role` pinning in `discover_opportunities.py` `expand()`.
- Added `schemas/candidate-and-state.schema.json`, `references/application-and-interview.md`, schema/link-audit tests, and synchronized schemas.

## 0.6.0 — 13 December 2026

- Added `niche_portals` and `community_hiring` channels plus optional `exclude_domains` (`-site:`) filtering in `discover_opportunities.py`.
- Added two-hop `action="expand"` planning, `discovery_channel` lead provenance, and `discovered_portals` verification and reporting under a shared query/page budget.
- Added optional `portals` persistence and `portal_changes` diffing to `local_state.py`.
- Added `references/low-visibility-playbook.md` and executed a bounded live two-hop public discovery run in Google Antigravity (`evaluation/antigravity-live/`).

## 0.5.0 — 13 December 2026

- Added strict cross-host, cross-source exact-content syndicated deduplication (`syndicated_content_match`) in `process_jobs.py`.
- Achieved 100% precision and 100% recall on the frozen 25-pair synthetic corpus (`fixtures/dedup-pairs.json`).

## 0.4.0 — 12 December 2026

- Added model-neutral host capability requirements, safe script handoff guidance, and cross-agent setup instructions (`references/agent-portability.md`).

## 0.1.0-rc.1 – 0.3.0-rc.1 — 11–12 December 2026

- Built the six standalone stdlib-only JSON processors, Draft 2020-12 schemas, source-neutral discovery workflow, Codex public E2E replay (`evaluation/public-e2e/`), cost ledger, and claim attribution engine.
