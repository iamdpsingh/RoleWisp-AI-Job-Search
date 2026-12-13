# Contributing to RoleWisp

Contributions that strengthen test coverage, improve documentation clarity, or refine general-purpose public job discovery are welcome, provided every change preserves RoleWisp's strict safety and deterministic boundaries.

## Setup

```sh
python3 -m pip install -r development-requirements.txt
python3 -m pip install ruff
```

## Non-Negotiable Skill Constraints

Before modifying anything under [skill/rolewisp-career-intelligence](skill/rolewisp-career-intelligence/SKILL.md):

1. Keep the skill **occupation-general and board-neutral** (never hardcode a single industry or job board as mandatory).
2. Keep every runtime script in `scripts/` standalone, **standard-library-only** (within `ALLOWED_IMPORTS` in [build/package.py](build/package.py)), and **strictly `< 20,000` bytes**.
3. Keep all I/O strictly **JSON on `stdin` -> JSON on `stdout`**. No `open()`, `os`, `subprocess`, `urllib.request`, `socket`, or environment reads inside runtime scripts.
4. Preserve conservative eligibility: missing facts stay `unknown`, mismatches stay visible with `selected: false`, and failed reads stay in `activity`.
5. Never bundle personal paths, secrets, unverified provider IDs, or private data.
6. Update JSON schemas via [build/write_schemas.py](build/write_schemas.py) whenever input/output contracts change, and add matching unit/contract tests under `tests/`.
7. Do **not** edit [fixtures/dedup-pairs.json](fixtures/dedup-pairs.json) without an explicit benchmark version update and rationale.

## Required Checks Before Opening a PR

Run all checks from the repository root:

```sh
ruff check .
python3 -m unittest discover -s tests -v
python3 build/verify.py
```

All tests must pass with zero skipped assertions, zero Ruff warnings, and deterministic ZIP verification. See [AGENTS.md](AGENTS.md) for AI-agent contributor rules.
