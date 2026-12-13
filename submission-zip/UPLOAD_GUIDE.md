# RoleWisp v1.0.0 Upload & Install Bundle

This directory contains the reproducible distribution archive ready for direct upload in Agensi (**Step 3: List your first skill**) or manual extraction into local Agent Skills folders.

## Contents

- `rolewisp-agensi-1.0.0.zip` — `61,526` bytes, **23 UTF-8 files**, `SKILL.md` at archive root.
- `SHA256SUMS.txt` — expected SHA-256 (`0734e7199c5e06e7f687d2706e82ec2f7a0defe73f4fd846bc028457e21e2450`).

## Agensi Step 3 Upload

1. Select `rolewisp-agensi-1.0.0.zip` in the Agensi Creator skill uploader.
2. Leave managed Agensi data tools unselected (`[]`); RoleWisp uses the host agent's native web and browser tools.
3. Verify the uploaded archive against `SHA256SUMS.txt`:
   ```sh
   shasum -a 256 -c SHA256SUMS.txt
   ```
4. Review the automated 8-point security scan results before publishing.

## Manual Host Installation

- **Google Antigravity**: extract `rolewisp-agensi-1.0.0.zip` into `.agents/skills/rolewisp-career-intelligence/`.
- **Claude Code**: extract into `.claude/skills/rolewisp-career-intelligence/`.
- **Codex / Cursor**: extract into your workspace skills directory and inspect [agent-portability.md](../skill/rolewisp-career-intelligence/references/agent-portability.md).
