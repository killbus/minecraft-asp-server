# Pin SkinsRestorer 15.12.7 and Via 5.13.0 across instances

## Goal

Bring `main`, `trials`, and `mc263` onto exactly one reviewed plugin set:
SkinsRestorer `15.12.7` plus ViaVersion/ViaBackwards `5.13.0`. Disable
SkinsRestorer's self-updater so it cannot silently replace a hash-pinned JAR.

## Requirements

- R1: Every instance installs SkinsRestorer `15.12.7`
  (`d0e39d8bb2032e53a23ef9c9fc19bc2b8d0c08a130e28a77a9754089b4a1ccc3`).
- R2: Every instance installs ViaVersion `5.13.0`
  (`ee701c51831df6a3e448fcbd25524c44a91fda0f5ce43b05cc4fe384c44f0c6f`)
  and ViaBackwards `5.13.0`
  (`29bf2a19ea4cb32029694053646fb4f60cddf71987394c1fd6e48444854bc0bf`).
  The stable release is used, not the `5.13.1-SNAPSHOT`.
- R3: `plugins/SkinsRestorer/noautoupdate.txt` exists in all three instances
  and in the `baselines/paper-26-2-b135/config` bundle so future deployments
  inherit it. `baselines/paper-26-2-b135/config.lock.json` declares it.
- R4: Each instance's `runtime.lock.json` pins the three new artifacts with
  GitHub release `download_url` values and exact SHA-256 hashes. Stale
  `plugins/update/SkinsRestorer.jar` files are removed.
- R5: `verify_runtime.py` reports every artifact `OK` for all three instance
  directories.
- R6: Startup logs show the three new versions, no `Downloading update` for
  SkinsRestorer, and no new `ERROR`/`Exception` lines.
- R7: The tracked baseline, config lock, and operational documentation are
  updated and committed.

## Constraints

- Per-world/per-instance isolation stays unchanged: no world data, plugin
  databases, or existing config values are rewritten.
- Locks remain exact pins; no `latest` endpoint and no hash rewrite to fit a
  download.
- Production changes are preceded by a jar/lock backup and are reversible.
- Stable `5.13.0` is preferred over a same-day snapshot; the snapshot is only a
  fallback if the stable jar fails validation.

## Acceptance Criteria

- [ ] AC1: `verify_runtime.py` exits `0` for `main`, `trials`, and `mc263`
  after the change.
- [ ] AC2: Each instance stamp shows SkinsRestorer `15.12.7`, ViaVersion
  `5.13.0`, ViaBackwards `5.13.0`.
- [ ] AC3: `noautoupdate.txt` is present in all three plugin data folders and
  in the baseline config bundle; the config manifest lists it.
- [ ] AC4: No `plugins/update/SkinsRestorer.jar` remains in any instance.
- [ ] AC5: The three instances start cleanly; `mc263` is returned to running,
  `main`/`trials` return to their pre-change stopped state.
- [ ] AC6: Repository tests covering runtime/config manifests pass, and the
  change is committed with the task archive.

## Notes

- `mc263` was already auto-updated to SkinsRestorer `15.12.7` on 2026-12-13,
  but its deployment-local `profiles/paper-26-3-b273/runtime.lock.json` still
  pinned `15.12.6`. The next launcher preflight would have refused to start.
- SkinsRestorer has no YAML auto-update switch. The supported sentinel is
  `noautoupdate.txt` (legacy `noupdate.txt`). It stops downloads but still
  performs the remote version check; `advanced.noConnections` would suppress
  the check too but also break Mojang skin lookups.
