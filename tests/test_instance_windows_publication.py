"""Native reader/publication races; no Minecraft or lifecycle fixture bypass."""

import ctypes
import json
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from instance_process import atomic_json
from tests import scratch


@unittest.skipUnless(os.name == "nt", "Windows file sharing semantics")
class WindowsPublicationTests(unittest.TestCase):
    def setUp(self):
        import instance_process_windows
        self.windows = instance_process_windows
        self.root = self.enterContext(scratch.strict_directory("publication-"))
        self.target = self.root / "state.json"
        atomic_json(self.target, {"generation": "original"})
        self.original = self.target.read_bytes()

    def test_released_real_reader_allows_same_staged_atomic_publication(self):
        reader = self.target.open("rb")
        self.addCleanup(reader.close)
        denied = threading.Event()
        observed = []

        def release_reader():
            if denied.wait(3):
                observed.append(reader.read())
            reader.close()

        releaser = threading.Thread(target=release_reader)
        releaser.start()
        staged = []
        original_move = self.windows.MoveFileExW

        def move(source, destination, flags):
            staged.append((source, destination, flags, Path(source).read_bytes()))
            result = original_move(source, destination, flags)
            if not result:
                denied.set()
            return result

        try:
            with patch.object(self.windows, "MoveFileExW", side_effect=move):
                atomic_json(self.target, {"generation": "replacement"})
        finally:
            denied.set()
            releaser.join(4)
        self.assertFalse(releaser.is_alive())
        self.assertEqual([self.original], observed)
        self.assertGreaterEqual(len(staged), 2)
        self.assertTrue(all(item == staged[0] for item in staged))
        self.assertEqual(0x1 | 0x8, staged[0][2])
        self.assertEqual({"generation": "replacement"}, json.loads(self.target.read_bytes()))
        self.assertEqual([self.target], list(self.root.iterdir()))

    def test_persistent_real_reader_fails_bounded_and_keeps_original(self):
        started = time.monotonic()
        with self.target.open("rb") as reader:
            with self.assertRaises(OSError) as failure:
                atomic_json(self.target, {"generation": "replacement"})
            self.assertIn(failure.exception.winerror, (5, 32))
            self.assertEqual(self.original, reader.read())
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(self.original, self.target.read_bytes())
        self.assertEqual([self.target], list(self.root.iterdir()))

    def test_other_native_error_fails_immediately(self):
        def invalid_parameter(*args):
            ctypes.set_last_error(87)
            return 0

        with patch.object(self.windows, "MoveFileExW", side_effect=invalid_parameter) as move, \
                patch.object(self.windows.time, "sleep") as sleep:
            with self.assertRaises(OSError) as failure:
                atomic_json(self.target, {"generation": "replacement"})
        self.assertEqual(87, failure.exception.winerror)
        move.assert_called_once()
        sleep.assert_not_called()
        self.assertEqual(self.original, self.target.read_bytes())

    def test_persistent_reader_preserves_staged_source_for_the_caller(self):
        source = self.root / "staged.json"
        replacement = b'{"generation":"replacement"}'
        source.write_bytes(replacement)
        with self.target.open("rb"):
            with self.assertRaises(OSError) as failure:
                self.windows.durable_replace(source, self.target)
        self.assertIn(failure.exception.winerror, (5, 32))
        self.assertEqual(replacement, source.read_bytes())
        self.assertEqual(self.original, self.target.read_bytes())

    def test_sharing_violation_retries_without_changing_replace_arguments(self):
        original_move = self.windows.MoveFileExW
        calls = []

        def move(*arguments):
            calls.append(arguments)
            if len(calls) == 1:
                ctypes.set_last_error(32)
                return 0
            return original_move(*arguments)

        with patch.object(self.windows, "MoveFileExW", side_effect=move):
            atomic_json(self.target, {"generation": "replacement"})
        self.assertEqual(2, len(calls))
        self.assertEqual(calls[0], calls[1])
        self.assertEqual({"generation": "replacement"}, json.loads(self.target.read_bytes()))


if __name__ == "__main__":
    unittest.main()
