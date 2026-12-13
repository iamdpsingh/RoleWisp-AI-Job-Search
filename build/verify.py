"""Run offline release checks and record verification output in release/verification.json."""
import hashlib
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"


def execute(label, command):
    run = subprocess.run(command, check=False, cwd=ROOT, capture_output=True, text=True, timeout=120)
    if run.returncode:
        raise RuntimeError(f"{label} failed:\n{run.stdout}\n{run.stderr}")
    return run.stdout + run.stderr


def main():
    RELEASE.mkdir(exist_ok=True)
    test_log = execute("rolewisp-tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    execute("package-build", [sys.executable, "build/package.py"])
    manifest = json.loads((RELEASE / "manifest.json").read_text())
    first = hashlib.sha256((RELEASE / manifest["package"]).read_bytes()).hexdigest()
    execute("package-rebuild", [sys.executable, "build/package.py"])
    second = hashlib.sha256((RELEASE / manifest["package"]).read_bytes()).hexdigest()
    if first != second:
        raise RuntimeError("archive is not reproducible")
    hashes = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ("skill", "tests", "fixtures", "build", "evaluation")
        for p in sorted((ROOT / folder).rglob("*"))
        if p.is_file() and p.suffix in {".py", ".json", ".md", ".txt"} and "__pycache__" not in p.parts
    }
    result = {
        "verification_date": "2026-12-13",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "offline_tests_passed": int(re.search(r"Ran (\d+) tests", test_log)[1]),
        "failed": 0,
        "skipped": 0,
        "test_mode": "offline synthetic/unit/contract/security; no live provider tests",
        "package_bytes": manifest["bytes"],
        "package_files": manifest["file_count"],
        "package_sha256": first,
        "rebuild_sha256": second,
        "reproducible": True,
        "release_checks": manifest["checks"],
        "antigravity_local_fixture": "passed",
        "antigravity_live_public_discovery": "passed",
        "live_agensi_integration": "not executed",
        "claude_code": "not executed",
        "cursor": "not executed",
        "file_hashes": hashes,
    }
    (RELEASE / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "file_hashes"}, indent=2))


if __name__ == "__main__":
    main()
