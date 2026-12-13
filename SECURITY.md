# Security Policy

## Runtime Isolation & Threat Model

RoleWisp is built on a strict separation between **agent web acquisition** and **local Python processing**:

1. **Stdlib-Only Allowlist**: Every script in `skill/rolewisp-career-intelligence/scripts/` may import only from the static allowlist in `build/package.py`:
   `copy`, `csv`, `hashlib`, `io`, `ipaddress`, `json`, `math`, `re`, `sys`, `unicodedata`, `datetime`, `urllib.parse`, `decimal`.
2. **Zero External I/O inside Scripts**: AST verification in `tests/test_contracts.py` and `build/package.py` forbids `eval`, `exec`, `open`, `compile`, `__import__`, `input`, relative imports, network clients, environment readers, and subprocess calls inside all shipped scripts.
3. **20 KB Logic Bound**: Each runtime script is strictly below `20,000` bytes so human reviewers and automated security scanners can audit the entire runtime quickly.
4. **Prompt-Injection Defense**: Unverified text fetched from job boards or ATS pages is retained purely as passive `observations` data, scanned for suspicious instruction markers, Markdown-escaped on render, and CSV formula-neutralized (`=`, `+`, `-`, `@`, `\t`, `\r`).
5. **Private Network & SSRF Guard**: `process_jobs.py`, `discover_opportunities.py`, and `finish_search.py` reject private, loopback, link-local, non-HTTP(S), and credential-bearing URLs (`user:pass@host`).
6. **Zero Auto-Apply / Zero Credential Access**: RoleWisp never logs into portals, bypasses CAPTCHAs/paywalls, sends emails, submits job applications, or reads host credentials.

---

## Agensi 8-Point Preflight Checklist

Before every release build (`python3 build/package.py`), `tests/test_contracts.py` (`test_agensi_eight_point_security_preflight`) and `build/package.py` verify all of the following on `skill/rolewisp-career-intelligence/`:

1. Root `SKILL.md` exists with valid YAML frontmatter (`name` matches directory slug, `description` <= 1,024 chars, string `metadata` values).
2. Text-only UTF-8 file allowlist (`.md`, `.json`, `.py`, `.txt`), `<= 100` files, `<= 6,000,000` chars, compressed ZIP `<= 5 MB`, zero symlinks, zero hidden files.
3. All `.py` files pass AST compilation, stdlib allowlist, forbidden-builtin checks, and `< 20,000` bytes.
4. All `.json` files parse cleanly and match Draft 2020-12 JSON Schemas.
5. Zero recognized secret/key patterns (`PRIVATE KEY`, `ghp_`, `github_pat_`, `sk_live_`, `sk-proj-`, `AKIA`).
6. Zero local personal filesystem paths (`/Users/`, `/Volumes/`, `/var/folders/`, `C:\Users\`).
7. Zero unverified literal platform tool IDs embedded inside the skill bundle.
8. Every local Markdown link resolves strictly inside the skill root.

---

## Reporting a Vulnerability

If you discover a security bug, bypass, or unintended path traversal:

1. **Do not** open a public issue with sensitive credentials, CVs, or exploit payloads.
2. Prepare a minimal redacted reproduction payload (no personal data, receipts, or keys) noting your Python version, RoleWisp version, and script name.
3. Report via GitHub Security Advisories on this repository (**Security -> Advisories -> Report a vulnerability**).
