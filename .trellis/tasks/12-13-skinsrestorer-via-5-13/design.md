# Design

## Exact artifact set

| id | version | path | sha256 | download_url |
| --- | --- | --- | --- | --- |
| skinsrestorer | 15.12.7 | plugins/SkinsRestorer.jar | d0e39d8bb2032e53a23ef9c9fc19bc2b8d0c08a130e28a77a9754089b4a1ccc3 | https://github.com/SkinsRestorer/SkinsRestorer/releases/download/15.12.7/SkinsRestorer.jar |
| viaversion | 5.13.0 | plugins/ViaVersion.jar | ee701c51831df6a3e448fcbd25524c44a91fda0f5ce43b05cc4fe384c44f0c6f | https://github.com/ViaVersion/ViaVersion/releases/download/5.13.0/ViaVersion-5.13.0.jar |
| viabackwards | 5.13.0 | plugins/ViaBackwards.jar | 29bf2a19ea4cb32029694053646fb4f60cddf71987394c1fd6e48444854bc0bf | https://github.com/ViaVersion/ViaBackwards/releases/download/5.13.0/ViaBackwards-5.13.0.jar |

`5.13.0` is the stable Modrinth/GitHub release (2026-12-11) and covers server
26.2/26.3/26.4. `5.13.1-SNAPSHOT` is a same-day CI snapshot and is not adopted
without a separate compatibility decision.

## Lock semantics

`runtime.lock.json` is the single source of truth, and `preflight()` refuses to
launch when any declared file's SHA-256 differs. The auto-updater replaced
`plugins/SkinsRestorer.jar` in place on `mc263`, which is exactly the drift the
lock forbids.

For each profile (`paper-26-2-b135`, `paper-26-2-b135-trials`,
`paper-26-3-b273`):

- Replace the `skinsrestorer`, `viaversion`, and `viabackwards` entries with the
  table above.
- Drop the obsolete Jenkins `build`/`notes` fields for the Via entries.
- Keep every other artifact byte-identical.

For the tracked baseline (`baselines/paper-26-2-b135/runtime.lock.json`), apply
the same three entry replacements. Add
`config/plugins/SkinsRestorer/noautoupdate.txt` (empty file) and its `source`
entry with the empty-file SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` to
`baselines/paper-26-2-b135/config.lock.json`.

## Auto-update sentinel

SkinsRestorer's updater checks `plugins/SkinsRestorer/noautoupdate.txt` and its
legacy alias `noupdate.txt`. When present, `getDownloader()` returns empty, so
the JAR is never downloaded or replaced. The remote version check still runs
and can print an availability notice; that is acceptable because it does not
mutate a pinned file. Adding `noautoupdate.txt` to the config bundle makes the
choice reproducible instead of an undocumented runtime edit.

## Rollout

1. Download and hash all three JARs locally; reject any byte mismatch.
2. Apply locally to `instances/main` and `instances/trials`, plus local ignored
   profile locks, and run `verify_runtime.py`.
3. Apply the tracked baseline/config/documentation change.
4. On production, stop `mc263`, back up the three JARs and three profile locks,
   copy the verified JARs, remove the stale update JARs, create the sentinel,
   edit the three locks, and verify each instance.
5. Start all three for validation, then return `main`/`trials` to stopped and
   leave `mc263` running as before.

## Rollback

Restore the backed-up JARs and `runtime.lock.json` files, delete
`noautoupdate.txt` only if the rollback intentionally re-enables updates, run
`verify_runtime.py`, and start the instance again. The previous stable pins are
SkinsRestorer `15.12.6` and ViaVersion/ViaBackwards `5.12.2` (main/trials) or
`5.12.4` (mc263).
