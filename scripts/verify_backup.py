#!/usr/bin/env python3
"""Read-only integrity check of one current layout6 selected-instance snapshot."""

import argparse
import json
from pathlib import Path
import sys

from backup_recovery import digest, validate_provenance
from instance_backup import verify_snapshot, _read_provenance, _native_properties
from verify_runtime import VerificationError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    try:
        metadata = verify_snapshot(args.snapshot)
        files = _read_provenance(args.snapshot, metadata["source_sha256"])
        if any(digest(payload) != metadata["source_sha256"][name] for name, payload in files.items()):
            raise VerificationError("snapshot provenance changed before summary")
        result = {"verified": True, "layout_version": 6,
                  **validate_provenance(files, metadata["implementation_revision"],
                                        native_properties=_native_properties(args.snapshot / "data"),
                                        generation=metadata["generation"])}
    except (VerificationError, OSError, ValueError, KeyError, TypeError):
        # Internal validators may identify a path, URL or raw malformed key.
        # Keep all sensitive archive content out of both CLI output channels.
        result = {"verified": False, "error": "snapshot integrity or layout6 contract verification failed",
                  "historical_tool": "legacy_backup.py"}
        if args.as_json:
            print(json.dumps(result, sort_keys=True))
        else:
            print("Snapshot verification refused. Current format is layout6; historical formats use legacy_backup.py.",
                  file=sys.stderr)
        return 1
    if args.as_json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(f"Verified layout6 snapshot: {result['deployment_id']} / {result['instance_id']}")
        print(f"Coverage: selected instance; full catalog describes {result['catalog_instance_count']} instances.")
        print(f"Runtime artifacts required: {result['runtime_artifact_count']}; captured local packs: {result['local_pack_asset_count']}.")
        for item in result["inputs"]:
            environment = f" ({item['environment']})" if item["environment"] is not None else ""
            print(f"Input {item['name']}: {item['kind']}{environment}")
        for name, requirement in result["external_assets"].items():
            print(f"External requirement {name}: {requirement['status']}")
        print("Integrity verification does not establish external availability or restored-host readiness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
