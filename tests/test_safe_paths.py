"""Bounded unaliased source reading preserves file identity before consuming bytes."""

import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import ROOT
import safe_paths
from verify_runtime import VerificationError


class SafeReadTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("safe-read-"))
        self.path = self.root / "source.txt"
        self.path.write_bytes(b"original")

    def test_optional_source_distinguishes_missing_empty_and_unreadable(self):
        self.assertIsNone(safe_paths.read_optional_regular(self.root / "missing.txt", limit=None, label="source"))
        self.path.write_bytes(b"")
        self.assertEqual(b"", safe_paths.read_optional_regular(self.path, limit=None, label="source"))
        original = Path.lstat

        def denied(path):
            if path == self.path:
                raise PermissionError("fixture")
            return original(path)

        with patch.object(Path, "lstat", denied), self.assertRaises(VerificationError):
            safe_paths.read_optional_regular(self.path, limit=None, label="source")

    def test_opened_replacement_is_rejected_before_reading_any_bytes(self):
        incoming = self.root / "replacement.txt"
        incoming.write_bytes(b"replacement")
        original_open, original_fdopen = os.open, os.fdopen

        def substitute(path, flags):
            os.replace(incoming, self.path)
            return original_open(path, flags)

        class UnreadableStream:
            def __init__(self, descriptor, mode):
                self.stream = original_fdopen(descriptor, mode)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.stream.close()

            def fileno(self):
                return self.stream.fileno()

            def read(self, *args):
                raise AssertionError("replacement content must never be read")

        with patch.object(safe_paths.os, "open", substitute), \
                patch.object(safe_paths.os, "fdopen", UnreadableStream), \
                self.assertRaisesRegex(VerificationError, "changed while opening"):
            safe_paths.read_regular_bytes(self.path, limit=1024)

    @unittest.skipUnless(os.name == "posix", "FIFO opening is POSIX-only")
    def test_fifo_substitution_cannot_block_the_bounded_read(self):
        original_open = os.open

        def substitute(path, flags):
            self.assertTrue(flags & os.O_NONBLOCK)
            self.assertTrue(flags & os.O_NOFOLLOW)
            self.path.unlink()
            os.mkfifo(self.path)
            return original_open(path, flags)

        with patch.object(safe_paths.os, "open", substitute), \
                self.assertRaisesRegex(VerificationError, "changed while opening"):
            safe_paths.read_regular_bytes(self.path, limit=1024)


if __name__ == "__main__":
    unittest.main()
