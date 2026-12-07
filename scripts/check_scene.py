"""Read-only server and entry-contract preflight before any scene sidecar starts."""

import argparse
import sys
from pathlib import Path

from instance_context import parse_endpoint, resolve_context
from instance_process import ProcessSafetyError
from verify_runtime import VerificationError

REPOSITORY = Path(__file__).absolute().parents[1]

WORLD_RETIRED = ("--world is retired; one instance now owns exactly one native save "
                 "(per-world per-instance). Select a whole instance instead: --instance ID")


def validate_entry(context, java_target=None, signalling_target=None, proxy_protocol=False,
                   custom_haproxy=False):
    if not context.managed:
        return
    # A custom HAProxy file cannot be semantically proven by the generated-scene
    # arguments; require the validated generator in catalog mode for this release.
    if custom_haproxy:
        raise VerificationError("catalog scenes require generated HAProxy configuration")
    if java_target is not None or signalling_target is not None:
        if java_target is None or signalling_target is None or not proxy_protocol:
            raise VerificationError("catalog shared entry requires both backend targets and --proxy-protocol")
        if parse_endpoint(java_target, "scene Java target", local=True) != context.entry.java_target:
            raise VerificationError("scene Java target differs from catalog entry.java_target")
        if parse_endpoint(signalling_target, "scene signalling target", local=True) != context.entry.signalling_target:
            raise VerificationError("scene signalling target differs from catalog entry.signalling_target")


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    for argument in arguments:
        if argument == "--world" or argument.startswith("--world="):
            print(f"[scene] ERROR: {WORLD_RETIRED}", file=sys.stderr)
            return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance")
    parser.add_argument("--java-target")
    parser.add_argument("--signalling-target")
    parser.add_argument("--proxy-protocol", action="store_true")
    parser.add_argument("--custom-haproxy", action="store_true")
    parser.add_argument("--packs-directory", type=Path)
    arguments = parser.parse_args(arguments)
    try:
        context = resolve_context(REPOSITORY, arguments.instance)
        validate_entry(context, arguments.java_target, arguments.signalling_target,
                       arguments.proxy_protocol, arguments.custom_haproxy)
        if arguments.packs_directory is not None:
            from serve_packs import validate_directory
            validate_directory(REPOSITORY, arguments.packs_directory)
        from instance_lifecycle import preflight
        preflight(context)
        print("[scene] preflight passed")
    except (VerificationError, ProcessSafetyError, OSError, ValueError) as error:
        print(f"[scene] ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
