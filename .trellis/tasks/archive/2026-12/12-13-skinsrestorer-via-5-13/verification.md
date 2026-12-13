# Verification

Date: 2026-12-13

## Artifact pins

| Artifact | Version | SHA-256 |
| --- | --- | --- |
| `plugins/SkinsRestorer.jar` | 15.12.7 | `d0e39d8bb2032e53a23ef9c9fc19bc2b8d0c08a130e28a77a9754089b4a1ccc3` |
| `plugins/ViaVersion.jar` | 5.13.0 | `ee701c51831df6a3e448fcbd25524c44a91fda0f5ce43b05cc4fe384c44f0c6f` |
| `plugins/ViaBackwards.jar` | 5.13.0 | `29bf2a19ea4cb32029694053646fb4f60cddf71987394c1fd6e48444854bc0bf` |
| `plugins/SkinsRestorer/noautoupdate.txt` | empty | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

The local `instances/main/plugins/update/SkinsRestorer.jar` already matched the
15.12.7 hash and was reused; both Via JARs were downloaded from their GitHub
release assets and hashed before use.

## Repository changes

- `baselines/paper-26-2-b135/runtime.lock.json` now pins the three artifacts
  with GitHub release URLs and the hashes above.
- `baselines/paper-26-2-b135/config/plugins/SkinsRestorer/noautoupdate.txt`
  is an empty source file declared by `config.lock.json`.
- `docs/ASP-SOP.md` names SkinsRestorer 15.12.7 and Via 5.13.0.
- `.trellis/spec/backend/plugin-integration.md` records the self-updater
  sentinel requirement for hash-pinned plugins.

Baseline config check: manifest and tree agree, every template hash matches, and
the sentinel is declared.

## Local instances

- `instances/main` and `instances/trials` received all three verified JARs.
- `instances/main/plugins/update/SkinsRestorer.jar` was removed.
- `noautoupdate.txt` exists in both plugin data folders.
- Both deployment-local profile locks were updated to the exact pins.
- `verify_runtime.py` for `trials` exits 0. For `main` every declared artifact
  is `OK`, but the command exits 1 because the local instance carries a
  pre-existing `plugins/GriefPrevention-16.18.7.jar` that its stale local
  profile lock does not declare; that drift predates this task and was left
  untouched.

## Production rollout

Host: `root@minecraft-server.lan`, repository `/root/srv/minecraft-asp-server`.

The host was already fully stopped at the start of the change (`mc263` had shut
down at 13:36), not running as the dispatch note expected, so no live stop was
needed.

Backup: `/mnt/HD2/Documents/minecraft-asp-server/plugin-upgrade-backup-20261213-skins-via/`
contains the three prior JARs per instance plus the three prior
`runtime.lock.json` files.

All three instances received the verified JARs, `noautoupdate.txt`, and the
updated deployment-local locks. Stale `plugins/update/SkinsRestorer.jar` files
were removed. `verify_runtime.py` exits 0 for `main`, `trials`, and `mc263`
before startup and again after the startup checks.

Residual: the deployment-local `profiles/paper-26-3-b273/runtime.lock.json`
still carries stale Jenkins `build` metadata (`1517` for ViaVersion, `831` for
ViaBackwards) even though both entries now point at the GitHub 5.13.0 release
assets. The optional fields do not affect verification, but they should be
dropped on the next production lock edit to match the baseline and the design.

## Startup evidence

Required version lines appeared on all three instances:

```text
[ViaVersion] Loading server plugin ViaVersion v5.13.0
[ViaBackwards] Loading server plugin ViaBackwards v5.13.0
[SkinsRestorer] Loading server plugin SkinsRestorer v15.12.7
[SkinsRestorer] The updater is disabled using noautoupdate.txt
Done (27.058s)! For help, type "help"
```

No `Downloading update`, `Downloaded update`, `[Server thread/ERROR]`, or
`Exception` lines appeared in the three new startup logs. `main` and `trials`
were stopped again after validation; `mc263` remains running as PID `35202`.

## Tests

```text
python -m unittest tests.test_verify_runtime tests.test_install_runtime \
  tests.test_apply_config tests.test_instance_context -v
Ran 115 tests ... OK
```

## Rollback

Restore the backed-up JARs and lock files, remove the sentinel only if updates
should be re-enabled, re-run `verify_runtime.py`, then start the instance. Prior
pins are SkinsRestorer 15.12.6 and Via 5.12.2 (main/trials) or 5.12.4 (mc263).

For `mc263`, the pre-change runtime already held SkinsRestorer 15.12.7 while its
lock still pinned 15.12.6 - the stale pair this task corrected. The backup
therefore pairs a 15.12.7 JAR with a 15.12.6 lock; restoring both returns to a
known-inconsistent state and preflight will refuse. To roll `mc263` back
operationally, either restore a 15.12.6 JAR from upstream or keep the 15.12.7
JAR and re-pin the lock.

## Follow-up cleanup (2026-12-14)

- Deployment-local profile bundles `paper-26-2-b135`,
  `paper-26-2-b135-trials`, and `paper-26-3-b273` now contain
  `config/plugins/SkinsRestorer/noautoupdate.txt` and declare it in their
  `config.lock.json` manifests.
- `profiles/paper-26-3-b273/runtime.lock.json` no longer carries the obsolete
  ViaVersion/ViaBackwards Jenkins `build` fields.
- The mc263 rollback backup now also holds `SkinsRestorer-15.12.6.jar`
  (`a85b4a370f988741c9a38f4d0498262edacbf3220314790ac1c127461996359c`), so it
  pairs with the backed-up 15.12.6 lock.
- `verify_runtime.py` stays exit `0` for `main`, `trials`, and `mc263` after the
  profile and lock edits.
