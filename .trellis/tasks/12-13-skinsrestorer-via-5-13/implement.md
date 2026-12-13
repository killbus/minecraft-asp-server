# Implementation

## 1. Artifact preparation (local)

- [x] Download the three exact JARs into `.tmp/sr-via-5-13/`.
- [x] Verify SHA-256 equals the design table; abort on mismatch.
- [x] Reuse the already-downloaded `instances/main/plugins/update/SkinsRestorer.jar`
  if its hash matches `d0e39d8b...`.

## 2. Local instances

- [x] Replace `instances/main/plugins/{SkinsRestorer,ViaVersion,ViaBackwards}.jar`.
- [x] Replace `instances/trials/plugins/{SkinsRestorer,ViaVersion,ViaBackwards}.jar`.
- [x] Remove `instances/main/plugins/update/SkinsRestorer.jar`.
- [x] Create `instances/{main,trials}/plugins/SkinsRestorer/noautoupdate.txt`.
- [x] Update `profiles/paper-26-2-b135/runtime.lock.json` and
  `profiles/paper-26-2-b135-trials/runtime.lock.json`.
- [x] Run `verify_runtime.py` for both; all entries must be `OK`.

## 3. Tracked baseline

- [x] Update `baselines/paper-26-2-b135/runtime.lock.json`.
- [x] Add `baselines/paper-26-2-b135/config/plugins/SkinsRestorer/noautoupdate.txt`.
- [x] Add its `source` entry to `baselines/paper-26-2-b135/config.lock.json`.
- [x] Update the relevant runtime/plugin documentation version references.

## 4. Production

- [x] Stop `mc263` (`scripts/serverctl.py run` process / `frpc` scene down as
  appropriate) and confirm no Paper process holds the instance lease.
- [x] Back up the three instances' JARs and the three `runtime.lock.json` files
  under `/mnt/HD2/Documents/minecraft-asp-server/`.
- [x] Copy the verified JARs to `main`, `trials`, and `mc263`.
- [x] Remove `plugins/update/SkinsRestorer.jar` where present.
- [x] Create `plugins/SkinsRestorer/noautoupdate.txt` in all three.
- [x] Update `profiles/paper-26-2-b135/runtime.lock.json`,
  `profiles/paper-26-2-b135-trials/runtime.lock.json`, and
  `profiles/paper-26-3-b273/runtime.lock.json`.
- [x] Run `verify_runtime.py` for all three; require exit `0`.

## 5. Validation

- [x] Start `main`, `trials`, and `mc263`; confirm `Done`, zero new
  `ERROR`/`Exception`, and the three expected plugin versions.
- [x] Confirm no `Downloading update`/`Downloaded update` from SkinsRestorer.
- [x] Return `main`/`trials` to stopped; leave `mc263` running.
- [x] Run the repository test subset for runtime/config/instance manifests.

## 6. Finish

- [x] Update `.trellis/spec` if the sentinel or pin procedure is a durable
  contract.
- [ ] Commit the baseline/config/doc/task changes.
- [ ] Archive the task and record production evidence in `verification.md`.
