#!/usr/bin/env python3
"""Serve server/packs at /packs/ over plain HTTP.

The shared mux forwards a request path unchanged, so a client asking for
/packs/pack-a.zip reaches this process with that same path.  Serving
server/packs with ``python -m http.server`` would then look for
server/packs/packs/pack-a.zip.  This handler removes the URL prefix before
the standard static handler runs, and answers 404 for every other path.

No secrets live under server/packs; the directory is public, regenerable
content and is excluded from the server snapshots.
"""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys


REPOSITORY = Path(__file__).absolute().parents[1]


def validate_directory(repository, directory=None):
    """Shared catalog assets must live outside every instance and private source."""
    from instance_context import checked_path, load_deployment, overlaps
    from verify_runtime import VerificationError

    deployment = load_deployment(repository)
    if deployment.catalog_path is not None and directory is None:
        raise VerificationError("catalog pack serving requires an explicit shared --directory")
    raw = Path(directory) if directory is not None else Path("server/packs")
    selected = checked_path(raw if raw.is_absolute() else Path(repository) / raw)
    if not selected.is_dir():
        raise VerificationError(f"pack directory does not exist: {selected}")
    if deployment.catalog_path is not None:
        protected = next(iter(deployment.instances.values())).protected_paths
        for path in protected:
            if overlaps(selected, path):
                raise VerificationError(f"shared pack directory overlaps instance/source/control data: {selected}")
    for path in selected.rglob("*"):
        checked_path(path, directory=path.is_dir())
    return selected


class PrefixedHandler(SimpleHTTPRequestHandler):
    prefix = "/packs/"

    # Stay on HTTP/1.0 so every download is one connection. The mux matches
    # "GET <prefix>" at offset 0 of a fresh connection; a kept-alive second
    # request starts later in the stream and would fall through to Geyser.
    protocol_version = "HTTP/1.0"

    def _strip_prefix(self) -> bool:
        if not self.path.startswith(self.prefix):
            self.send_error(404, "Not Found")
            return False
        self.path = "/" + self.path[len(self.prefix):]
        return True

    def do_GET(self) -> None:
        if self._strip_prefix():
            super().do_GET()

    def do_HEAD(self) -> None:
        if self._strip_prefix():
            super().do_HEAD()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--directory")
    parser.add_argument("--prefix", default="/packs/")
    arguments = parser.parse_args()
    if not (arguments.prefix.startswith("/") and arguments.prefix.endswith("/")):
        parser.error("--prefix must start and end with '/'")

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
