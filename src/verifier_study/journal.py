"""Single implementation of the evidence-journal primitives used by every run.

Hash-bound historical scripts keep their own private copies of these helpers;
new scripts import from here instead of redefining them. Nothing in this module
calls a model, executes task code or reads hidden data.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    """Canonical JSON digest; identical to bigcode_budget.digest."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def rows(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line]


def save(path, value):
    """Atomic JSON write: temp file, fsync, replace. Never leaves a half file."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('wb') as stream:
        stream.write((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def append(path, value):
    with Path(path).open('ab') as stream:
        stream.write((json.dumps(value, ensure_ascii=False) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())


def rel(root, path):
    return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'safe.directory=' + Path(root).as_posix(), *args],
                                   cwd=root, text=True).strip()


def check_bindings(root, bindings, committed=False):
    """Every path must hash to its recorded value; optionally also at HEAD."""
    root = Path(root)
    for name, expected in bindings.items():
        if sha(root / name) != expected:
            raise ValueError('changed:' + name)
        if committed:
            raw = subprocess.check_output(['git', '-c', 'safe.directory=' + root.as_posix(),
                                           'show', 'HEAD:' + name], cwd=root)
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError('not_committed:' + name)


def file_bindings(root, directory, skip_dirs=('recovery-',), skip_files=()):
    """Deterministic {relative path: sha256} for every file under a run directory."""
    root, directory = Path(root), Path(directory)
    result = []
    for path in sorted(directory.rglob('*')):
        if not path.is_file():
            continue
        parts = path.relative_to(directory).parts
        if any(part.startswith(prefix) for part in parts[:-1] for prefix in skip_dirs):
            continue
        if path.name in skip_files or path.suffix == '.tmp':
            continue
        result.append({'path': rel(root, path), 'bytes': path.stat().st_size, 'sha256': sha(path)})
    return result


def pid_alive(pid):
    """Best-effort liveness; None when it cannot be determined on this host."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    try:
        if os.name == 'nt':
            import ctypes
            kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                # ERROR_ACCESS_DENIED means the process exists under another account.
                return ctypes.get_last_error() == 5
            kernel32.CloseHandle(handle)
            return True
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return None


def process_image(pid):
    """Executable name of a live process, or None when it cannot be read.

    Lets a caller tell a recorded helper PID from an unrelated process that
    reused the number after a reboot.
    """
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/FO', 'CSV', '/NH'],
                                 capture_output=True, text=True, timeout=30).stdout.strip()
            if not out.startswith('"'):
                return None
            return out.split('","', 1)[0].strip('"')
        return Path('/proc/%d/comm' % pid).read_text().strip()
    except Exception:
        return None
