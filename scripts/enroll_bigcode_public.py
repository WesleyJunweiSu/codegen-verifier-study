"""Bounded, column-projected enrollment; never execute task code or open labels."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time
import urllib.request

from bigcode_public import project_parquet, enroll, audit_public, METADATA_FIELDS, PUBLIC_FIELDS

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/bigcode-public-enrollment.json"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def git(*args):
    return subprocess.check_output(["git", "-c", "safe.directory=" + ROOT.as_posix(), *args], cwd=ROOT, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    run = ROOT / "runs" / config["run_id"]
    if not args.execute:
        print("Frozen public projection only; pass --execute after protocol commit.")
        return
    if (run / "summary.json").exists():
        raise RuntimeError("Completed enrollment exists; do not repeat or reshuffle")
    if (run / "manifest.json").exists():
        raise RuntimeError("Earlier attempt exists; inspect before resuming")
    protocol = json.loads((run / "protocol.json").read_text())
    for relative, wanted in protocol["source_sha256"].items():
        assert digest(ROOT / relative) == wanted, "Frozen source mismatch"
    assert list(METADATA_FIELDS) == config["metadata_columns"]
    assert list(PUBLIC_FIELDS) == config["development_public_columns"]
    import pyarrow
    assert pyarrow.__version__ == config["reader"]["pyarrow"]
    assert platform.python_version() == config["reader"]["python"]
    raw = ROOT / config["raw_cache"]
    cache = ROOT / config["development_cache"]
    for path in (raw, cache):
        assert git("check-ignore", path.relative_to(ROOT).as_posix()), "Expected Git-ignored data path"
    started = time.monotonic()
    phase = "download"
    manifest = {"schema_version": 1, "status": "running", "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "source_commit": git("rev-parse", "HEAD"), "config_sha256": digest(CONFIG),
                "python": platform.python_version(), "pyarrow": pyarrow.__version__,
                "dataset_revision": config["revision"], "data_version": config["version"],
                "requested_column_sets": [list(METADATA_FIELDS), list(PUBLIC_FIELDS)],
                "protected_columns_requested": False, "protected_columns_materialized": False,
                "raw_cache_contains_opaque_protected_bytes": True, "final_prompts_reviewed": False,
                "task_code_executed": False, "model_calls": 0, "gpu_seconds": 0, "paid_api_calls": 0,
                "downloaded_bytes": 0, "raw_cache": config["raw_cache"], "development_cache": config["development_cache"]}
    try:
        if not raw.exists():
            request = urllib.request.Request(config["url"], headers={"User-Agent": "codegen-verifier-study-public-projection"})
            with urllib.request.urlopen(request, timeout=config["limits"]["request_timeout_seconds"]) as response:
                body = response.read(config["limits"]["download_bytes"] + 1)
            manifest["downloaded_bytes"] = len(body)
            if len(body) != config["source_bytes"] or hashlib.sha256(body).hexdigest() != config["source_sha256"]:
                raise ValueError("Pinned file size or digest mismatch")
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_bytes(body)
            del body
        phase = "source_verification"
        assert raw.stat().st_size == config["source_bytes"] and digest(raw) == config["source_sha256"]
        manifest.update(source_bytes=raw.stat().st_size, source_sha256=digest(raw))
        if time.monotonic() - started > config["limits"]["wall_seconds"]:
            raise TimeoutError("Projection deadline")
        phase = "metadata_projection_and_enrollment"
        metadata = project_parquet(raw)
        enrollment = enroll(metadata, config["split_salt"], config["development_count"], config["expected_tasks"])
        assert len(enrollment["final_ids"]) == config["final_count"]
        enrollment.update(dataset=config["dataset"], revision=config["revision"], version=config["version"],
                          source_sha256=config["source_sha256"], prompt_variant=config["prompt_variant"],
                          policy_status="ID enrollment only; generation/trigger/scoring protocol still pending")
        save(run / "enrollment.json", enrollment)
        phase = "development_public_projection"
        public = project_parquet(raw, enrollment["development_ids"])
        assert {row["task_id"] for row in public} == set(enrollment["development_ids"])
        assert len(public) == config["development_count"]
        public.sort(key=lambda row: row["task_id"])
        encoded = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in public).encode("utf-8")
        cache.write_bytes(encoded)
        manifest["development_projection_sha256"] = hashlib.sha256(encoded).hexdigest()
        phase = "development_static_audit"
        audit = [audit_public(row) for row in public]
        save(run / "development-public-audit.json", audit)
        libraries = Counter(lib for row in enrollment["metadata"] for lib in row["libs"])
        development_libraries = Counter(lib for row in public for lib in row["libs"])
        summary = {"status": "complete_public_projection_and_ID_enrollment", "tasks": len(metadata),
                   "development_tasks": len(public), "final_tasks": len(enrollment["final_ids"]),
                   "prompt_variant": "Complete", "all_libraries": dict(sorted(libraries.items())),
                   "development_libraries": dict(sorted(development_libraries.items())),
                   "public_audit": audit, "task_outcomes_observed": 0, "model_calls": 0,
                   "claim_limit": "Metadata and static development prompts only; doctest text is not validated executable evidence or accuracy.",
                   "wall_seconds": time.monotonic() - started}
        assert summary["wall_seconds"] <= config["limits"]["wall_seconds"], "Projection deadline"
        save(run / "summary.json", summary)
        manifest["artifact_sha256"] = {name: digest(run / name) for name in ["enrollment.json", "development-public-audit.json", "summary.json"]}
        manifest["status"] = "complete"
        print(json.dumps({key: summary[key] for key in ["status", "tasks", "development_tasks", "final_tasks", "task_outcomes_observed", "wall_seconds"]}))
    except Exception as exc:
        manifest.update(status="failed", failure_phase=phase, error_type=type(exc).__name__)
        # Do not expose response bodies, dataset values, exception text or schema statistics.
        print("Public projection failed: " + type(exc).__name__ + " during " + phase)
        raise SystemExit(1) from None
    finally:
        manifest["wall_seconds"] = time.monotonic() - started
        save(run / "manifest.json", manifest)


if __name__ == "__main__":
    main()
