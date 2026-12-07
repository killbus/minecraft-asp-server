"""Strict cleanup cannot silently hide failed or out-of-workspace deletion."""

import os
import unittest
from unittest.mock import patch

from tests import scratch


class StrictScratchTests(unittest.TestCase):
    def test_workspace_boundary_refuses_before_delete(self):
        with patch.object(scratch.shutil, "rmtree") as remove:
            for path in (scratch.ROOT, scratch.SCRATCH, scratch.SCRATCH / ".." / "outside"):
                with self.assertRaises(ValueError):
                    scratch.remove_strict(path)
        remove.assert_not_called()

    def test_other_cleanup_error_is_not_retried_or_hidden(self):
        with patch.object(scratch.shutil, "rmtree", side_effect=PermissionError("denied")) as remove, \
                patch.object(scratch.time, "sleep") as sleep, \
                self.assertRaises(PermissionError):
                scratch.remove_strict(scratch.SCRATCH / "fixture")
        remove.assert_called_once()
        sleep.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows delete-pending error")
    def test_persistent_not_empty_fails_after_bounded_retries(self):
        import ctypes
        with patch.object(scratch.shutil, "rmtree", side_effect=ctypes.WinError(145)) as remove, \
                patch.object(scratch.time, "sleep") as sleep, \
                self.assertRaises(OSError) as failure:
                scratch.remove_strict(scratch.SCRATCH / "fixture")
        self.assertEqual(145, failure.exception.winerror)
        self.assertEqual(6, remove.call_count)
        self.assertEqual(5, sleep.call_count)

    @unittest.skipUnless(os.name == "nt", "Windows delete-pending error")
    def test_transient_not_empty_completes_after_retry(self):
        import ctypes
        with patch.object(scratch.shutil, "rmtree", side_effect=[ctypes.WinError(145), None]) as remove, \
                patch.object(scratch.time, "sleep"):
            scratch.remove_strict(scratch.SCRATCH / "fixture")
        self.assertEqual(2, remove.call_count)


if __name__ == "__main__":
    unittest.main()
