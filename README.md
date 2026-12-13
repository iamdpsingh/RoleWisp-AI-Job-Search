# RoleWisp — AI Job Search & Career Intelligence Skill

**RoleWisp (`rolewisp-career-intelligence` v1.0.0)** is a general-purpose, zero-backend, standard-library-only Agent Skill for discovering public and low-visibility job opportunities beyond mainstream mega-boards, verifying employer sources with strict provenance, evaluating hard eligibility gates without guessing missing facts, mapping CV/evidence gaps, auditing draft claims, generating interview briefs, and comparing saved search snapshots.

- **Works for any occupation or region** (engineering, accounting, nursing, environmental, operations, research, remote or on-site).
- **Hunts beyond mega-boards in two bounded hops**: Hop 1 skips saturated aggregators (`exclude_domains`), targets employer career pages, public ATS boards, specialist portals (`niche_portals`), and community hiring posts (`community_hiring`); Hop 2 drills directly into newly discovered specialist portals with optional per-target `role` pinning.
- **Zero backend, zero network inside scripts**: Your host agent does web research via its native search/browser tools; RoleWisp's six self-contained Python scripts (`< 20 KB` each, Python 3.10+ stdlib only) handle deterministic planning, dedup, eligibility gating, ranking, CSV/JSON/Markdown exports, local state, and candidate claim auditing via stdin/stdout.
- **Honest by design**: Keeps `unknown` country/work-right gates visible, separates `source_backed_vacancy` from `hiring_signal` and `talent_pool`, retains all search/WAF/browser failures in the final audit, and never submits applications or contacts employers automatically.

---

## Architecture Overview

```mermaid
flowchart LR
    U["User Request & Constraints"] --> P1["discover_opportunities.py<br/>action: plan (Hop 1)"]
    P1 --> G["finish_search.py<br/>action: check_next"]
    G --> W["Host Web / Browser Tools<br/>Search & Inspect Originals"]
    W -->|"Discovered portals & employers"| P2["discover_opportunities.py<br/>action: expand (Hop 2)"]
    P2 --> G
    W --> T["discover_opportunities.py<br/>action: triage"]
    T -->|"source_backed_vacancy only"| PJ["process_jobs.py<br/>Dedup, Eligibility Gates & Rank"]
    T -->|"signals, pools, portals, limits"| FS["finish_search.py<br/>Audit Reconciliation & Exports"]
    PJ --> FS
    FS --> OUT["Markdown Report + JSON + CSV"]
    OUT --> LS["local_state.py<br/>snapshot / event / career_summary"]
    PJ --> CE["candidate_evidence.py<br/>audit_claims / gap_map / review_draft / interview_brief"]
```

For full design details, schemas, and data contracts, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/USAGE_GUIDE.md](docs/USAGE_GUIDE.md).

---

## Why RoleWisp?

| Dimension | Typical Job Aggregators / Prompt Wrappers | RoleWisp (`rolewisp-career-intelligence`) |
| --- | --- | --- |
| **Discovery scope** | Repeats mainstream mega-board results | Optional `exclude_domains`, Hop-1 `niche_portals` + `community_hiring`, Hop-2 role-pinned portal expansion |
| **Source verification** | Recommends search snippets or stale mirror links | Requires original employer/ATS inspection before classifying `source_backed_vacancy` |
| **Noise separation** | Mixes open roles with "join our talent network" & blog news | Strictly separates `source_backed_vacancy`, `hiring_signal`, `talent_pool`, `closed`, and `unverified_lead` |
| **Work rights & remote rules** | Assumes `"Remote"` means open worldwide | Enforces explicit `pass` / `fail` / `unknown` gates (`country`, `workplace`, `years`, `languages`, `licences`, `mandatory_requirements`) |
| **Deduplication** | Drops overlapping observations or keeps identical cross-posts | Deterministic identity merge + strict cross-host `syndicated_content_match` while retaining every source observation |
| **Safety & isolation** | Third-party API keys, opaque servers, or auto-apply bots | Zero hosted backend, zero script network/file/env access, prompt-injection isolation, never auto-applies |

---

## Quickstart (60 Seconds)

Prerequisites: **Python 3.10+** (verified on Python 3.13.4).

### 1. Run a sample job-processing pass offline

```sh
python3 skill/rolewisp-career-intelligence/scripts/process_jobs.py < skill/rolewisp-career-intelligence/examples/search-input.json
```

### 2. Install development dependencies and run all 91 tests

```sh
python3 -m pip install -r development-requirements.txt
python3 -m unittest discover -s tests -v
```

### 3. Build and verify the deterministic Agensi/Skill upload archive

```sh
python3 build/package.py
python3 build/verify.py
```

### 4. Replay recorded public discovery scenarios offline

```sh
python3 evaluation/run_public_e2e.py
```

---

## Installation by Platform

### Agensi Marketplace (Step 3 Upload)

Upload the ready-to-submit archive [submission-zip/rolewisp-agensi-1.0.0.zip](submission-zip/rolewisp-agensi-1.0.0.zip) (also published on the [v1.0.0 GitHub Release](https://github.com/iamdpsingh/RoleWisp-AI-Job-Search/releases/tag/v1.0.0) and [release/rolewisp-agensi-1.0.0.zip](release/rolewisp-agensi-1.0.0.zip)) directly in Agensi Creator **Step 3 (*List your first skill*)** — see [submission-zip/UPLOAD_GUIDE.md](submission-zip/UPLOAD_GUIDE.md):

- Root `SKILL.md` inside the ZIP with valid YAML frontmatter (`name`, `description`, string `metadata`).
- **23 UTF-8 files** (`61,526` bytes compressed), zero binaries, zero symlinks, zero hidden files.
- **Zero** runtime third-party dependencies (`ALLOWED_IMPORTS` stdlib-only allowlist).
- Passes all local 8-point security preflight checks (`tests/test_contracts.py` & `build/package.py`).

### Google Antigravity

Copy [skill/rolewisp-career-intelligence](skill/rolewisp-career-intelligence/SKILL.md)'s parent folder into `.agents/skills/rolewisp-career-intelligence/` inside your workspace:

```sh
mkdir -p .agents/skills
cp -R skill/rolewisp-career-intelligence .agents/skills/rolewisp-career-intelligence
```

### Claude Code, Claude Desktop, OpenAI Codex & Cursor

See [agent-portability.md](skill/rolewisp-career-intelligence/references/agent-portability.md) for host-specific folder placement (`.claude/skills/rolewisp-career-intelligence/`, Codex workspace skills, ZIP import) and runtime rules.

### Honest Compatibility Matrix

| Host / Platform | Status | Evidence & Notes |
| --- | --- | --- |
| **OpenAI Codex** | Verified (public web + browser) | 4 real public vacancies, 5 fictional candidate scenarios ([evaluation/public-e2e](evaluation/public-e2e/accounting-experienced/results.md)) |
| **Google Antigravity** | Verified (two-hop `search_web` + HTTP + isolated `python3 -I`) | 2 verified specialist portals, 1 vacancy, 9 retained access limits ([evaluation/antigravity-live](evaluation/antigravity-live/results.md)); Chrome DevTools browser fallback unavailable during host test |
| **Agensi Marketplace** | Packaged & 8-point preflight verified (`1.0.0`) | Ready for Step 3 upload (`release/manifest.json`); live platform delivery pending post-upload verification |
| **Claude Code / Desktop & Cursor** | Packaged / Pending host verification | Uses standard Agent Skills structure & cross-model rules; live session run not yet executed |

---

## Starter Prompts

Copy any prompt below into your AI agent once RoleWisp is loaded:

1. **Obscure-Portal Hunt (Two-Hop Discovery)**
   > Use RoleWisp to find low-visibility public openings for `[target role]` in `[city/country/remote]`. Exclude major aggregators (`indeed.com`, `linkedin.com`, `glassdoor.com`, `ziprecruiter.com`) in Hop 1, discover 2 specialist portals or direct employer career pages, expand in Hop 2 within the shared budget, and return only verified `source_backed_vacancy` roles separately from `hiring_signal`, `talent_pool`, and failed reads.
2. **Remote Country-Strict Search**
   > Use RoleWisp to compare remote `[occupation]` openings accessible from `[country]`. Keep country eligibility `unknown` whenever an employer posting does not explicitly confirm remote work authorization in `[country]`.
3. **CV Requirement Gap Map & Draft Review**
   > Keep my CV text local. Using `candidate_evidence.py`, run `gap_map` against this posting and `review_draft` on my cover letter bullets so any unsupported claim or unattributed metric is flagged.
4. **Evidence-Grounded Interview Brief**
   > Build an `interview_brief` for `[company & role]` mapping only my verified CV evidence to posting requirements, plus honest gap-mitigation prompts and employer clarification questions.
5. **Repeat Search Comparison & Career Analytics**
   > Compare today's shortlisted vacancies and discovered specialist portals against my previous private snapshot using `local_state.py`, and generate a sample-disclosed `career_summary`.

---

## Capability Modules & Script Inventory

All six scripts live under [skill/rolewisp-career-intelligence/scripts](skill/rolewisp-career-intelligence/scripts/process_jobs.py), run via stdin/stdout JSON on Python 3.10+, remain strictly `< 20,000` bytes each, and perform zero network, filesystem, environment, or subprocess calls:

| Script | Responsibility | Supported Actions / Features |
| --- | --- | --- |
| [discover_opportunities.py](skill/rolewisp-career-intelligence/scripts/discover_opportunities.py) | Bounded public search planning & triage | `plan` (Hop 1 + `niche_portals`, `community_hiring`, `exclude_domains`), `expand` (Hop 2 with optional `role` pinning), `triage` (classifies leads + verifies `discovered_portals`) |
| [process_jobs.py](skill/rolewisp-career-intelligence/scripts/process_jobs.py) | Evidence normalization, dedup, gates & ranking | Validates envelopes, merges strong IDs + strict cross-host `syndicated_content_match`, evaluates hard gates (`pass`/`fail`/`unknown`), scores explicit preferences |
| [finish_search.py](skill/rolewisp-career-intelligence/scripts/finish_search.py) | Preflight ledger & audited report builder | `check_next` (enforces Hop-1 + Hop-2 query/page cap) and final reconciliation returning Markdown report + JSON + formula-escaped RFC 4180 CSV |
| [candidate_evidence.py](skill/rolewisp-career-intelligence/scripts/candidate_evidence.py) | Local application & interview prep | `audit_claims` (literal quote attribution), `gap_map` (requirement coverage), `review_draft` (unattributed metric scan), `interview_brief` (STAR strengths + clarifications) |
| [local_state.py](skill/rolewisp-career-intelligence/scripts/local_state.py) | Private snapshot & analytics engine | `snapshot` (diffs jobs + optional portals), `event` (manual status transitions), `delete_all`, `career_summary` (sample-disclosed analytics) |
| [control_cost.py](skill/rolewisp-career-intelligence/scripts/control_cost.py) | Optional paid-tool quote/receipt ledger | `plan`, `reserve`, `settle` using canonical SHA-256 request binding for future metered integrations |

---

## Benchmarks & Evidence

- **Deduplication Benchmarks**:
  - **Frozen 25-pair benchmark ([evaluation/results.json](evaluation/results.json))**: Evaluated against [fixtures/dedup-pairs.json](fixtures/dedup-pairs.json) — **100% precision** / **100% recall** (`13 TP / 0 FP / 0 FN` via `syndicated_content_match`), ~`0.4s` median / ~`6.56 MB` peak traced allocations for 1,000 observations.
  - **Extended 60-pair multi-source benchmark ([evaluation/extended-results.json](evaluation/extended-results.json))**: Evaluated against [fixtures/dedup-extended-corpus.json](fixtures/dedup-extended-corpus.json) covering 10 occupations and 6+ ATS/portal patterns — **100% precision** / **100% recall** (`30 TP / 0 FP / 0 FN / 30 TN`).
  - *Honest disclosure*: Both benchmarks are curated offline suites; large-scale live crawl evaluation remains open.
- **Public End-to-End Replays**:
  - Codex live acquisition + 5 candidate scenarios: [evaluation/public-e2e/accounting-experienced/results.md](evaluation/public-e2e/accounting-experienced/results.md)
  - Google Antigravity live two-hop specialist-portal run: [evaluation/antigravity-live/results.md](evaluation/antigravity-live/results.md)
- **Automated Test Suite**: `91` offline unit, schema-contract, cross-host portability, injection-safety, two-hop replay, link-resolution, and 8-point security preflight tests passing ([tests/](tests/test_core.py)).

---

## Security, Privacy & Honest Limitations

- Read [SECURITY.md](SECURITY.md) for our threat model, 8-point Agensi security compliance checks, and prompt-injection defenses.
- RoleWisp never renders PDFs/LaTeX, never bypasses logins/CAPTCHAs/paywalls, never sends emails or submits applications, and never runs background monitoring.
- Copyright notice and distribution terms: see [NOTICE.txt](NOTICE.txt).
