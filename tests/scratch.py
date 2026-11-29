"""Scratch trees for tests, under the repository's gitignored ``.tmp/``."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / ".tmp"


def remove(path):
    """Remove *path*, tolerating Windows' delayed release of an emptied tree.

    A just-deleted entry can still be visible to ``rmdir`` for a few
    milliseconds under an indexer or a virus scanner. Retry instead of
    failing a test that already passed its assertions.
    """
    for attempt in range(6):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 5:
                print(f"warning: left scratch tree at {path}", file=sys.stderr)
                return
            time.sleep(0.05 * 2**attempt)


def mkdtemp(prefix="test-"):
    """Create a scratch directory that outlives one test, for module fixtures."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=SCRATCH))


def remove_strict(path):
    """Remove a local fixture, retrying only Windows delete-pending directories.

    Callers must first stop and join their own processes/threads. This is not a
    process cleanup fallback, and exhausted retries always fail the test.
    """
    target = Path(path).resolve()
    boundary = SCRATCH.resolve()
    if target == boundary or not target.is_relative_to(boundary):
        raise ValueError("strict cleanup requires a directory below workspace .tmp")
    for attempt in range(6):
        try:
            shutil.rmtree(target)
            return
        except FileNotFoundError:
            return
        except OSError as error:
            if os.name != "nt" or getattr(error, "winerror", None) != 145 or attempt == 5:
                raise
            time.sleep(0.05 * 2**attempt)


@contextmanager
def strict_directory(prefix="test-"):
    path = mkdtemp(prefix)
    try:
        yield path
    finally:
        remove_strict(path)


@contextmanager
def directory(prefix="test-"):
    """Yield a unique directory under ``.tmp/`` and remove it afterwards."""
    path = mkdtemp(prefix)
    try:
        yield path
    finally:
        remove(path)
