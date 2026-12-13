# RoleWisp — AI Agent Contributor Guide

Read [README.md](README.md) and [SECURITY.md](SECURITY.md) before modifying this repository.

## Project Boundaries

- Keep the product general-purpose across occupations, regions, and public sources.
- Treat search snippets, hiring signals, and talent pools as leads. Always inspect the original employer or ATS page before classifying an open vacancy.
- Keep all activity, source failures, search bounds, and unknown eligibility facts visible.
- Never claim private or exclusive access. "Low-visibility" means harder-to-find public opportunities, not unadvertised internal requisitions.
- Never automate application submission, employer outreach, purchases, or paid tool calls.
- Never claim support for an agent host or marketplace until that exact path has passed the acceptance checks in [agent-portability.md](skill/rolewisp-career-intelligence/references/agent-portability.md).

## Runtime Contract

All scripts under `skill/rolewisp-career-intelligence/scripts/` must stay standalone, stdlib-only (`ALLOWED_IMPORTS`), `< 20,000` bytes, and purely `stdin`/`stdout` JSON processors.

## Verification

```sh
ruff check .
python3 -m unittest discover -s tests -v
python3 build/verify.py
```
