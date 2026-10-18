#!/usr/bin/env python3
"""Run one command while the host is kept from sleeping; pass its exit code through.

Usage: python -B scripts/keep_awake.py -- <command...>

The October18 iid pool session was lost to a laptop sleep: the 4 h clock kept
running while the GPU did nothing. On Windows this holds a system power request
(SetThreadExecutionState ES_CONTINUOUS | ES_SYSTEM_REQUIRED) for the life of the
child, which blocks idle sleep but not a lid close or a manual sleep. Elsewhere
the command simply runs. No retry, no restart, nothing written.
"""
from __future__ import annotations

import ctypes
import platform
import subprocess
import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def hold(flags):
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
    kernel32.SetThreadExecutionState.restype = ctypes.c_uint32
    if kernel32.SetThreadExecutionState(flags) == 0:
        raise OSError('SetThreadExecutionState failed: %d' % ctypes.get_last_error())


def main(argv):
    if argv[:1] == ['--']:
        argv = argv[1:]
    if not argv:
        raise SystemExit(__doc__)
    windows = platform.system() == 'Windows'
    if windows:
        hold(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        print('keep_awake: idle sleep blocked until the command exits (lid close and manual sleep still stop it)', flush=True)
    else:
        print('keep_awake: not Windows, running without a power request', flush=True)
    try:
        code = subprocess.call(argv)
    finally:
        if windows:
            hold(ES_CONTINUOUS)
    raise SystemExit(code)


if __name__ == '__main__':
    main(sys.argv[1:])
