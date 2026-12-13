"""Evaluate RoleWisp deduplication on the 60-pair extended multi-source corpus."""
import hashlib
import importlib.util
import json
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_processor():
    path = ROOT / "skill/rolewisp-career-intelligence/scripts/process_jobs.py"
    spec = importlib.util.spec_from_file_location("rolewisp_processor", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def evaluate():
    corpus_path = ROOT / "fixtures/dedup-extended-corpus.json"
    raw = corpus_path.read_bytes()
    fixture = json.loads(raw)
    processor = load_processor()
    tp = fp = fn = tn = 0
    errors = []
    for pair in fixture["pairs"]:
        batches = [
            {"source": source, "status": "complete", "records": [record]}
            for source, record in zip(pair["sources"], pair["records"])
        ]
        output = processor.process({"version": 1, "now": fixture["now"], "batches": batches})
        if output["rejected"]:
            raise RuntimeError(f"Extended benchmark rejected record in {pair['name']}: {output['rejected']}")
        predicted_dup = len(output["jobs"]) == 1
        actual_dup = bool(pair["duplicate"])
        if predicted_dup and actual_dup:
            tp += 1
        elif predicted_dup and not actual_dup:
            fp += 1
            errors.append({"name": pair["name"], "type": "false_positive"})
        elif not predicted_dup and actual_dup:
            fn += 1
            errors.append({"name": pair["name"], "type": "false_negative"})
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    result = {
        "benchmark_date": "2026-12-13",
        "dataset": "fixtures/dedup-extended-corpus.json",
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "pairs": len(fixture["pairs"]),
        "duplicate_pairs": sum(1 for p in fixture["pairs"] if p["duplicate"]),
        "non_duplicate_pairs": sum(1 for p in fixture["pairs"] if not p["duplicate"]),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "errors": errors,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "scope": "Curated 60-pair multi-source cross-occupation benchmark (offline; not live crawl)",
    }
    (ROOT / "evaluation/extended-results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    evaluate()
