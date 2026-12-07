"""The pack server has to answer under /packs/, not at the root."""

import functools
import http.client
import os
import shutil
import subprocess
import sys
import threading
import unittest
from pathlib import Path

from scripts import serve_packs
from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
SH = shutil.which("sh")


class PrefixedServerTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("serve-packs-")) / "packs"
        self.root.mkdir()
        (self.root / "pack-a.zip").write_bytes(b"PK\x03\x04payload")
        (self.root.parent / "secret.txt").write_text("no", encoding="utf-8")

        handler = type("Handler", (serve_packs.PrefixedHandler,), {"prefix": "/packs/"})
        self.server = serve_packs.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(handler, directory=str(self.root)),
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()

    def test_the_prefix_is_stripped_before_the_file_lookup(self):
        status, body = self.request("/packs/pack-a.zip")
        self.assertEqual(200, status)
        self.assertEqual(b"PK\x03\x04payload", body)

    def test_the_root_is_not_served(self):
        status, _ = self.request("/pack-a.zip")
        self.assertEqual(404, status)

    def test_the_prefix_itself_refuses_directory_listing(self):
        status, body = self.request("/packs/")
        self.assertEqual(404, status)
        self.assertNotIn(b"pack-a.zip", body)

    def test_parent_segments_cannot_leave_the_pack_directory(self):
        status, body = self.request("/packs/../secret.txt")
        self.assertEqual(404, status)
        self.assertNotEqual(b"no", body)

    def test_head_uses_the_same_rule(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("HEAD", "/packs/pack-a.zip")
        response = connection.getresponse()
        self.assertEqual(200, response.status)
        self.assertEqual(str(len(b"PK\x03\x04payload")), response.getheader("Content-Length"))
        self.assertEqual("application/zip", response.getheader("Content-Type"))
        self.assertEqual(b"", response.read())

    def test_a_malformed_prefix_is_refused_at_startup(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "serve_packs.py"),
             "--prefix", "packs/", "--port", "0"],
            capture_output=True, text=True, check=False)

        self.assertEqual(2, result.returncode)
        self.assertIn("must equal /packs/", result.stderr)

    def test_requests_refuse_encoded_aliases_staging_and_other_file_types(self):
        (self.root / "secret.txt").write_bytes(b"private")
        (self.root / ".temporary.zip").write_bytes(b"partial")
        for name in ("pack%2Da.zip", "%2e%2e/secret.txt", "pack-a.zip?token=a",
                     "secret.txt", ".temporary.zip", "nested/pack-a.zip", "CON.zip"):
            with self.subTest(name=name):
                self.assertEqual(404, self.request("/packs/" + name)[0])

    def test_a_hardlink_planted_after_startup_is_refused(self):
        os.link(self.root / "pack-a.zip", self.root / "alias.zip")
        self.assertEqual(404, self.request("/packs/alias.zip")[0])
        self.assertEqual(404, self.request("/packs/pack-a.zip")[0])

    def test_a_symlink_planted_after_startup_is_refused(self):
        try:
            (self.root / "alias.zip").symlink_to(self.root / "pack-a.zip")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(404, self.request("/packs/alias.zip")[0])

    def test_a_replaced_root_symlink_is_refused(self):
        moved = self.root.with_name("original-packs")
        self.root.rename(moved)
        try:
            self.root.symlink_to(moved, target_is_directory=True)
        except OSError:
            moved.rename(self.root)
            self.skipTest("symlinks unavailable")
        self.assertEqual(404, self.request("/packs/pack-a.zip")[0])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX special files")
    def test_a_special_file_planted_after_startup_is_refused_without_blocking(self):
        os.mkfifo(self.root / "pipe.zip")
        self.assertEqual(404, self.request("/packs/pipe.zip")[0])


@unittest.skipIf(SH is None, "POSIX sh is not available")
class WrapperArgumentTests(unittest.TestCase):
    """The port is one command-line value, not a variable two processes read."""

    def setUp(self):
        self.directory = self.enterContext(scratch.directory("serve-packs-wrapper-"))
        scripts = self.directory / "scripts"
        scripts.mkdir()
        for name in ("serve-packs.sh", "python-env.sh", "python_environment.py"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        shutil.copyfile(ROOT / "requirements.txt", self.directory / "requirements.txt")
        (scripts / "serve_packs.py").write_text("import sys; print('\\n'.join(sys.argv[1:]))", encoding="utf-8")
        self.environment = dict(os.environ, ASP_PYTHON=sys.executable)

    def test_the_wrapper_passes_its_arguments_through(self):
        result = subprocess.run(
            [SH, (self.directory / "scripts" / "serve-packs.sh").as_posix(),
             "--port", "9123", "--prefix", "/custom-packs/"],
            cwd=self.directory, capture_output=True, text=True,
            env=self.environment, check=False)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(
            [
                "--port", "9123",
                "--prefix", "/custom-packs/",
            ],
            result.stdout.splitlines(),
        )

    def test_the_wrapper_does_not_invent_a_port(self):
        result = subprocess.run(
            [SH, (self.directory / "scripts" / "serve-packs.sh").as_posix()],
            cwd=self.directory, capture_output=True, text=True,
            env=self.environment, check=False)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
