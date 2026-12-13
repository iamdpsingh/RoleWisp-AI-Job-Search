"""Reproduce pair identity comparison against the actual local reference functions."""
import argparse
import hashlib
import importlib.util
import json
import platform
import statistics
import subprocess
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def metrics(predictions, pairs):
    tp = sum(p and x["duplicate"] for p, x in zip(predictions, pairs))
    fp = sum(p and not x["duplicate"] for p, x in zip(predictions, pairs))
    fn = sum(not p and x["duplicate"] for p, x in zip(predictions, pairs))
    return {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "errors": [x["name"] for p, x in zip(predictions, pairs) if p != x["duplicate"]]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai-repo", required=True, type=Path)
    parser.add_argument("--vindex-repo", required=True, type=Path)
    args = parser.parse_args()
    raw = (ROOT / "fixtures/dedup-pairs.json").read_bytes()
    fixture = json.loads(raw)
    pairs = fixture["pairs"]
    ai = load("reference_ai_key", args.ai_repo / "tools/job_key.py")
    processor = load("rolewisp_processor", ROOT / "skill/rolewisp-career-intelligence/scripts/process_jobs.py")
    ai_pred, rw_pred = [], []
    for case in pairs:
        a, b = case["records"]
        ai_pred.append(ai.make_key(a["company"], a["title"], a["application_url"]) == ai.make_key(b["company"], b["title"], b["application_url"]))
        batches = [{"source": source, "status": "complete", "records": [record]} for source, record in zip(case["sources"], case["records"])]
        output = processor.process({"version": 1, "now": fixture["now"], "batches": batches})
        if output["rejected"]:
            raise RuntimeError("Benchmark unexpectedly rejected a labelled record")
        rw_pred.append(len(output["jobs"]) == 1)
    # Run the actual V-Index identity function in its own installed dependency env.
    code = '''import json,sys
from vindex.ingest import identity
from vindex.schemas import JobInput
data=json.load(sys.stdin)
pred=[]
for case in data["pairs"]:
    keys=[]
    for source,r in zip(case["sources"],case["records"]):
        job=JobInput(external_id=r["source_id"],title=r["title"],company=r["company"],description=r["description"],location=r.get("location", ""),source_url=r["source_url"],application_url=r["application_url"])
        keys.append(identity(job))
    pred.append(keys[0]==keys[1])
print(json.dumps(pred))
'''
    import os
    env = dict(os.environ, PYTHONPATH=str(args.vindex_repo.resolve() / "backend"))
    process = subprocess.run([str(args.vindex_repo.resolve() / ".venv/bin/python"), "-c", code], check=False, input=raw, capture_output=True, env=env, timeout=60)
    if process.returncode:
        raise RuntimeError(process.stderr.decode()[-2000:])
    v_pred = json.loads(process.stdout)
    sample = json.loads((ROOT / "skill/rolewisp-career-intelligence/examples/search-input.json").read_text())
    synthetic = sample["batches"][0]["records"][0]
    results = {}
    for count in (100, 1000):
        records = [dict(synthetic, source_id=str(i), application_url=f"https://careers.example.com/posting/perf-{i}") for i in range(count)]
        data = {"version": 1, "now": fixture["now"], "requirements": sample["requirements"], "batches": [{"source": "perf-fixture", "status": "complete", "records": records}]}
        durations = []
        baseline = None
        for _ in range(3):
            start = time.perf_counter()
            out = processor.process(data)
            durations.append(time.perf_counter() - start)
            encoded = json.dumps(out, sort_keys=True).encode()
            if baseline is None:
                baseline = encoded
            elif baseline != encoded:
                raise RuntimeError("nondeterministic processing")
        tracemalloc.start()
        processor.process(data)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        results[str(count)] = {"runs": 3, "median_seconds": statistics.median(durations), "peak_python_bytes": peak, "identical_outputs": True}
    revisions = {name: subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip() for name, path in (("ai_job_search", args.ai_repo), ("vindex", args.vindex_repo))}
    output = {"dataset_sha256": hashlib.sha256(raw).hexdigest(), "pairs": len(pairs), "observations": len(pairs) * 2,
              "duplicate_pairs": sum(x["duplicate"] for x in pairs), "references": revisions,
              "ai_job_search_identity": metrics(ai_pred, pairs), "vindex_identity": metrics(v_pred, pairs),
              "rolewisp_identity": metrics(rw_pred, pairs), "offline_processing": results,
              "python": platform.python_version(), "platform": platform.platform(),
              "scope": "Synthetic pair-level identity, not complete source pipelines, model quality or live tools"}
    (ROOT / "evaluation/results.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
