"""Snapshot selected public reference files at exact commits into the repository.

Reads configs/upstream-sources.json, fetches each repository read-only (blobless
shallow clone into a scratch directory), copies the listed files byte-for-byte to
docs/research-agent/upstream/<id>/<upstream path>, and rewrites
docs/research-agent/upstream-lock.json with commit, date, bytes and SHA256.

Nothing is installed or executed. Existing pins keep their commit unless
--refresh names the source id; new files for an already-pinned source are taken
at that source's pinned commit so a snapshot never silently moves.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fnmatch
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from verifier_study.journal import read  # noqa: E402

MANIFEST = ROOT / 'configs/upstream-sources.json'
LOCK = ROOT / 'docs/research-agent/upstream-lock.json'
TARGET = ROOT / 'docs/research-agent/upstream'


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, stderr=subprocess.STDOUT).strip()


def fetch(repo, commit, scratch):
    url = 'https://github.com/' + repo
    directory = Path(scratch) / repo.replace('/', '__')
    git('clone', '--quiet', '--depth', '1', '--filter=blob:none', '--no-checkout', url, str(directory))
    head = git('rev-parse', 'HEAD', cwd=directory)
    if commit and commit != head:
        git('fetch', '--quiet', '--depth', '1', 'origin', commit, cwd=directory)
        head = commit
    default_branch = None
    for line in git('ls-remote', '--symref', url, 'HEAD').splitlines():
        if line.startswith('ref:'):
            default_branch = line.split()[1].replace('refs/heads/', '')
    date = git('log', '-1', '--format=%cI', head, cwd=directory)
    tree = git('ls-tree', '-r', '--name-only', head, cwd=directory).splitlines()
    return directory, head, date, default_branch, tree


def snapshot(source, scratch):
    directory, head, date, branch, tree = fetch(source['repo'], source.get('pinned_commit'), scratch)
    wanted = list(source.get('files', []))
    for pattern in source.get('globs', []):
        wanted.extend(sorted(p for p in tree if fnmatch.fnmatch(p, pattern)))
    missing = [p for p in wanted if p not in tree]
    files, seen = [], set()
    for path in wanted:
        if path in missing or path in seen:
            continue
        seen.add(path)
        raw = subprocess.check_output(['git', 'show', head + ':' + path], cwd=directory)
        local = TARGET / source['id'] / path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(raw)
        files.append({'upstream_path': path, 'local_path': local.relative_to(ROOT).as_posix(),
                      'url': 'https://github.com/%s/blob/%s/%s' % (source['repo'], head, path),
                      'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
    return {'id': source['id'], 'repo': source['repo'], 'url': 'https://github.com/' + source['repo'],
            'commit': head, 'commit_date': date, 'default_branch_at_fetch': branch,
            'reported_root_license': source.get('reported_root_license'), 'role': source.get('role'),
            'verification': 'source_snapshot_only_not_executed', 'files': files,
            'requested_but_absent': missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only', nargs='*', help='source ids to (re)snapshot; default all')
    parser.add_argument('--refresh', nargs='*', default=[], help='source ids allowed to move to current HEAD')
    args = parser.parse_args()
    manifest = read(MANIFEST)
    lock = read(LOCK) if LOCK.exists() else {'schema_version': 1, 'sources': []}
    existing = {s['id']: s for s in lock.get('sources', [])}
    selected = [s for s in manifest['sources'] if not args.only or s['id'] in args.only]
    results = dict(existing)
    with tempfile.TemporaryDirectory(prefix='upstream-pin-') as scratch:
        for source in selected:
            if source['id'] in existing and source['id'] not in args.refresh:
                source = dict(source, pinned_commit=existing[source['id']]['commit'])
            entry = snapshot(source, scratch)
            results[source['id']] = entry
            print(json.dumps({'id': entry['id'], 'commit': entry['commit'][:12], 'files': len(entry['files']),
                              'absent': entry['requested_but_absent']}), flush=True)
        leads = []
        for lead in manifest.get('sha_only_leads', []):
            try:
                head = git('ls-remote', 'https://github.com/' + lead['repo'], 'HEAD').split()[0]
            except subprocess.CalledProcessError:
                head = 'NOT_VERIFIED'
            leads.append({**lead, 'head_at_check': head})
    lock = {'schema_version': 1, 'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
            'purpose': lock.get('purpose', 'Pinned reference texts for original project adaptations; no upstream runtime installed or executed.'),
            'manifest': MANIFEST.relative_to(ROOT).as_posix(),
            'sources': [results[s['id']] for s in manifest['sources'] if s['id'] in results],
            'sha_only_leads': leads}
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    print('lock written:', LOCK.relative_to(ROOT).as_posix(), 'sources:', len(lock['sources']))


if __name__ == '__main__':
    main()
