"""Neutral filesystem guards remain independent of historical backup formats."""

import os
import sys
import unittest
from pathlib import Path

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from safe_paths import checked_path, validate_tree
from verify_runtime import VerificationError


class SafePathTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("safe-path-"))

    def test_literal_spaces_and_nonexistent_paths_do_not_create_directories(self):
        destination = self.root / "other disk/backups"
        self.assertEqual(destination, checked_path(destination))
        self.assertFalse(destination.exists())

    def test_file_cannot_be_directory_or_path_parent(self):
        file = self.root / "file"
        file.write_bytes(b"keep")
        for path in (file, file / "nested"):
            with self.assertRaisesRegex(VerificationError, "not a directory"):
                checked_path(path)
        self.assertEqual(file, checked_path(file, directory=False))
        self.assertEqual(b"keep", file.read_bytes())

    def test_parent_segments_do_not_hide_symlinks_and_tree_refuses_nested_link(self):
        outside = self.root / "outside"
        outside.mkdir()
        link = self.root / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"symlinks unavailable: {error}")
        for path in (link, link / ".." / "safe"):
            with self.assertRaisesRegex(VerificationError, "links|junctions"):
                checked_path(path)
        with self.assertRaisesRegex(VerificationError, "links|junctions"):
            validate_tree(self.root)

    @unittest.skipUnless(os.name == "nt", "Windows path aliases")
    def test_windows_aliases_and_reserved_names_refuse(self):
        for name in ("COM1", "lpt2.txt", "bad:stream", "trailing.", "trailing "):
            with self.subTest(name=name), self.assertRaises(VerificationError):
                checked_path(self.root / name)


if __name__ == "__main__":
    unittest.main()
