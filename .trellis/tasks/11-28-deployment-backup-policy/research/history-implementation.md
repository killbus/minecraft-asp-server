# Standalone historical verification implementation

Owned files: `scripts/legacy_backup.py`, `tests/test_legacy_backup.py`.
No current-core imports or calls were added. No host files, backups, locks,
settings, git state or current executable specs were changed by this worker.

## Interface

```text
python -B scripts/legacy_backup.py SNAPSHOT [--json]
    [--deployment-id UUID] [--instance-id ID]
```

`SNAPSHOT` is mandatory. Format is selected from unambiguous historical
markers; conflicting markers, current layout3, unknown layouts and incomplete
snapshots refuse. Exit 0 reports verified integrity; 1 reports verification
failure on stderr; argparse errors use 2. JSON output is a report, never
archived settings/provenance contents. Explicit identity expectations require
layout2; flat contains no identity evidence.

Python API: `verify_snapshot(path, *, deployment_id=None, instance_id=None)`
returns frozen `VerificationReport`; refusal raises `LegacyBackupError`.
The script is self-contained and uses only Python 3.11+ standard library.

## Integrity and safety

Flat accepts the historical Paper header, SHA256/two-space/`./` format,
ordinary COMPLETE, payload/settings bytes and paths containing spaces. It
enforces exact file coverage, explicitly stronger than historical
`sha256sum -c`, and reports absent deployment/retention provenance.

Layout2 preserves exact metadata fields/types, identity, generation/source,
directories, exact file/hash envelope, required captured-source hashes and
completion marker. Historical source content remains opaque hashed bytes;
no current schema, catalog, OWNER, paths or credentials are consulted.
The source map also must cover exactly the captured provenance files.

Both formats reject path traversal, Windows aliases/reserved names,
case aliases, duplicate/malformed manifest entries, links/reparse points,
hardlinked files and special files. Inspection covers empty directories and
markers too. Read-only opens verify stable file identity around hashing and
the whole tree is checked again for observed change. There is no lock,
restore, prune, copy, output-file or permission-changing capability. As with
any unlocked offline verifier, this is an integrity check of an offline copy,
not an authorization boundary against a concurrent privileged filesystem
adversary. No new claim of native compatibility/admission is made.

## Validation handoff

Static AST parsing of both files passed locally. Windows runtime tests remain
paused; this worker did not run unit/runtime tests or native services.

Main-session Linux check:

```text
python3 -B -m unittest tests.test_legacy_backup
```

Coverage includes valid flat/layout2 generations/offline observations,
tampered/missing/extra payloads, malformed/duplicate manifests and JSON,
metadata and source integrity, identity expectations, traversal, symlinks,
reparse attributes, hardlinks/FIFO, case aliases, observed tree change,
no filesystem writes, unavailable foreign-platform archived paths,
unresolved credentials, CLI status/JSON and standalone execution without
the core modules. Production-to-history imports are checked by AST too;
that assertion requires the parallel core worker's legacy-copier removal.
