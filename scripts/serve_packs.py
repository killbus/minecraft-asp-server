#!/usr/bin/env python3
"""Serve published deployment ZIPs from public/packs at the fixed /packs/ URL."""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import shutil
import sys


REPOSITORY = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(REPOSITORY / "scripts"))

from resource_pack_assets import PREFIX, asset_name, open_regular, validate_store
from verify_runtime import VerificationError


def validate_directory(repository, directory=None):
    from safe_paths import validate_tree
    root = validate_store(repository, directory)
    validate_tree(root)
    return root


class PrefixedHandler(SimpleHTTPRequestHandler):
    prefix = "/packs/"

    # Stay on HTTP/1.0 so every download is one connection. The mux matches
    # "GET <prefix>" at offset 0 of a fresh connection; a kept-alive second
    # request starts later in the stream and would fall through to Geyser.
    protocol_version = "HTTP/1.0"

    def _serve(self, *, body):
        started = False
        try:
            if self.prefix != PREFIX or not self.path.startswith(PREFIX):
                raise VerificationError("unknown route")
            name = asset_name(self.path[len(PREFIX):])
            root = Path(self.directory)
            # Casefold aliases are refused on Linux too, keeping publication portable.
            from resource_pack_assets import _check_case
            _check_case(root, name)
            with open_regular(root / name) as (stream, _):
                metadata = os.fstat(stream.fileno())
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(metadata.st_size))
                self.send_header("Last-Modified", self.date_time_string(metadata.st_mtime))
                self.end_headers()
                started = True
                if body:
                    shutil.copyfileobj(stream, self.wfile, 1024 * 1024)
        except (OSError, ValueError, VerificationError):
            if started:
                self.close_connection = True
            else:
                self.send_error(404, "Not Found")

    def do_GET(self) -> None:
        self._serve(body=True)

    def do_HEAD(self) -> None:
        self._serve(body=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--directory")
    parser.add_argument("--prefix", default="/packs/")
    arguments = parser.parse_args()
    if arguments.prefix != PREFIX:
        parser.error("owned --prefix must equal /packs/")

    from verify_runtime import VerificationError
    try:
        arguments.directory = str(validate_directory(REPOSITORY, arguments.directory))
    except (VerificationError, OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    handler = partial(
        type("Handler", (PrefixedHandler,), {"prefix": arguments.prefix}),
        directory=arguments.directory,
    )
    with ThreadingHTTPServer((arguments.bind, arguments.port), handler) as server:
        print(
            f"serving {arguments.directory} at "
            f"http://{arguments.bind}:{arguments.port}{arguments.prefix}",
            flush=True,
        )
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
