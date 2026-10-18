#!/usr/bin/env python3
"""Re-freeze a scoring release config after bound sources changed.

Copies the current release to a dated archive (never overwritten), then rewrites
``source_sha256`` from the working tree for the union of the old keys and the
keys the scorer requires. Everything else in the release (dataset, cache and
anchor bindings, limits, scope) is carried over unchanged, so the archive and
the new file differ only in source hashes and the ``refrozen`` record.

Usage:
    python -B scripts/refreeze_scoring_release.py configs/trace-content-scoring-release.json \
        --archive configs/trace-content-scoring-release-v1-20261017.json \
        --require scripts/trace_content_score.py:REQUIRED_SOURCES --reason "..."
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from verifier_study.journal import git, sha  # noqa: E402


def required_keys(spec: str) -> set[str]:
    if not spec:
        return set()
    module_path, _, attribute = spec.partition(":")
    module_name = Path(module_path).stem
    module = importlib.import_module(module_name)
    return set(getattr(module, attribute))


def refreeze(release_path: Path, archive_path: Path, required: set[str], reason: str) -> dict:
    release = json.loads(release_path.read_text(encoding="utf-8"))
    if archive_path.exists():
        raise FileExistsError(f"archive_exists:{archive_path}")
    shutil.copyfile(release_path, archive_path)
    old = release["source_sha256"]
    keys = sorted(set(old) | required)
    new = {}
    for key in keys:
        path = ROOT / key
        if not path.is_file():
            raise FileNotFoundError(key)
        new[key] = sha(path)
    changed = sorted(k for k in old if old[k] != new[k])
    added = sorted(k for k in keys if k not in old)
    release["source_sha256"] = new
    release["refrozen"] = {
        "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "archive": archive_path.resolve().relative_to(ROOT).as_posix(),
        "archive_sha256": sha(archive_path),
        "previous_head": git(ROOT, "rev-parse", "HEAD"),
        "changed": changed,
        "added": added,
        "reason": reason,
    }
    release_path.write_text(json.dumps(release, indent=2) + "\n", encoding="utf-8")
    return release["refrozen"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("release", type=Path)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--require", default="", help="module.py:ATTRIBUTE naming the scorer's required source set")
    parser.add_argument("--reason", required=True)
    args = parser.parse_args()
    record = refreeze(args.release, args.archive, required_keys(args.require), args.reason)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
