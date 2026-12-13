"""Validate an allowlisted skill and create a reproducible local candidate ZIP."""
import ast
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill/rolewisp-career-intelligence"
VERSION = "1.0.0"
DATE = "2026-12-13"
ALLOWED_IMPORTS = {"copy", "csv", "hashlib", "io", "ipaddress", "json", "math", "re", "sys", "unicodedata", "datetime", "urllib.parse", "decimal"}
SECRET = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk_live_|sk-proj-)[A-Za-z0-9_\-]{16,}|\bAKIA[A-Z0-9]{16}\b")
LOCAL_PATH = re.compile(r"(?:/Users/|/Volumes/|/var/folders/|C:\\Users\\)")
UNVERIFIED_PROVIDER = re.compile(r"\b(?:indeed|ycombinator):")


def build():
    paths = sorted(p for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    if any(p.is_symlink() for p in SKILL.rglob("*")):
        raise ValueError("symlink in skill")
    if len(paths) > 100:
        raise ValueError("agent-upload file bound exceeded")
    text = (SKILL / "SKILL.md").read_text()
    header = yaml.safe_load(text.split("---", 2)[1])
    name = header["name"]
    if name != SKILL.name or not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
        raise ValueError("invalid name")
    if not isinstance(header["description"], str) or not 1 <= len(header["description"]) <= 1024:
        raise ValueError("invalid description")
    if any(not isinstance(v, str) for v in header.get("metadata", {}).values()):
        raise ValueError("metadata values must be strings")
    manifest = []
    total_characters = 0
    for path in paths:
        relative = path.relative_to(SKILL).as_posix()
        if path.suffix not in {".md", ".json", ".py", ".txt"} or any(part.startswith(".") for part in path.relative_to(SKILL).parts):
            raise ValueError("unsupported or private file: " + relative)
        raw = path.read_bytes()
        content = raw.decode("utf-8")
        total_characters += len(content)
        if SECRET.search(content):
            raise ValueError("possible secret in " + relative)
        if LOCAL_PATH.search(content):
            raise ValueError("local personal path in " + relative)
        if UNVERIFIED_PROVIDER.search(content):
            raise ValueError("unverified provider id in " + relative)
        if path.suffix == ".py":
            if len(raw) >= 20000:
                raise ValueError("script logic bound exceeded")
            tree = ast.parse(content)
            compile(tree, relative, "exec")
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(n.name not in ALLOWED_IMPORTS for n in node.names):
                    raise ValueError("unexpected script dependency")
                if isinstance(node, ast.ImportFrom) and (node.module not in ALLOWED_IMPORTS or node.level):
                    raise ValueError("sibling or unexpected dependency")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec", "open", "compile", "__import__", "input"}:
                    raise ValueError("unexpected execution or filesystem capability")
        if path.suffix == ".json":
            json.loads(content)
        if path.suffix == ".md":
            for target in re.findall(r"\]\(([^)]+)\)", content):
                if "://" in target or target.startswith("#"):
                    continue
                resolved = (path.parent / target.split("#")[0]).resolve()
                if not resolved.is_relative_to(SKILL.resolve()) or not resolved.is_file():
                    raise ValueError("missing or unsafe reference: " + target)
        manifest.append({"path": relative, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    if total_characters > 6_000_000:
        raise ValueError("text delivery bound exceeded")
    output = ROOT / "release" / ("rolewisp-agensi-" + VERSION + ".zip")
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for entry in manifest:
            info = zipfile.ZipInfo(entry["path"], date_time=(2026, 12, 13, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            archive.writestr(info, (SKILL / entry["path"]).read_bytes(), compresslevel=9)
    if output.stat().st_size > 5_000_000:
        raise ValueError("agent-upload size exceeded")
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or "SKILL.md" not in archive.namelist():
            raise ValueError("invalid archive")
    result = {"product": "RoleWisp Agensi Edition", "version": VERSION, "build_date": DATE,
              "build_timestamp_policy": "Fixed ZIP timestamps and sorted UTF-8 files for deterministic rebuilds",
              "package": output.name, "bytes": output.stat().st_size, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
              "text_characters": total_characters, "file_count": len(manifest), "files": manifest,
              "release_recommendation": "ready for owner Agensi Step 3 upload and 8-point security scan",
              "supported_capabilities": ["provider-neutral two-hop public discovery planning (Hop 1 + role-pinned Hop 2 expand)", "niche portal and community hiring channels with optional domain exclusions", "public activity preflight and audited reporting", "vacancy/signal/talent-pool triage and discovered portal verification", "public email application routes", "structured fact handoff", "offline evidence processing", "conservative deduplication", "explicit eligibility and mandatory requirement gates", "explainable ranking", "JSON CSV and Markdown", "quote ledger checks", "optional job and portal state", "literal claim attribution, gap mapping, draft metric review, interview briefs, and sample-disclosed career summaries"],
              "verified_live_integrations": [], "selected_agensi_data_tools": [],
              "delivery_mode": "Public-web core. No selected managed data-tool dependency. Native host web/browser tools required.",
              "checks": {"syntax": "passed", "local_links": "passed", "size_file_types": "passed", "dependency_boundary": "passed", "agensi_eight_point_preflight": "passed", "secret_patterns_detected": 0, "local_paths_detected": 0},
              "tests": "See release/verification.json and tests/; offline only",
              "benchmark": "See evaluation/results.json; passes 100% precision and 100% recall on the frozen 25-pair set; representative real-world dedup evaluation remains open",
              "public_workflow_test": "Codex web/browser (4 vacancies, 5 fictional profiles in evaluation/public-e2e) and Google Antigravity live two-hop search_web/HTTP run (2 specialist portals, 1 vacancy, 9 retained access limits in evaluation/antigravity-live). Not a managed-tool or market-coverage test.",
              "known_limitations": ["No authenticated managed-source schemas or live managed-tool tests", "Google Antigravity Chrome DevTools browser was unavailable on host (plain HTTP reader blocked on 4 WAF sites); Claude Code, Claude desktop and Cursor not executed", "Representative real-world dedup evaluation not yet run (25-pair frozen synthetic corpus passes)", "No marketplace review", "No universal sandbox guarantee", "Source usage rights unresolved"]}
    (ROOT / "release/manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))


if __name__ == "__main__":
    try:
        build()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(str(exc))
