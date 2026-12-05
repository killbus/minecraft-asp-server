# Implementation Plan: Integrate GriefPrevention Plugin

Base commit for this task: `0ef01c071330c2a4eb47fc89b0436f18ba19de4c`
(`main` HEAD at revised planning). Commit `0ef01c0` added the current
plugin-integration spec and docs ownership; the implementation diff is against
that commit so those files are not attributed to this task.

The implementer must not commit, push, merge, or edit `prd.md`, `design.md`,
`implement.md`, or `.trellis/spec/**`. Findings and responses go to
`review/`.

## Step 0: Confirm the working baseline

- [ ] Confirm the task directory is `.trellis/tasks/12-05-griefprevention-plugin`.
- [ ] Read `prd.md`, `design.md`, `research/upstream-griefprevention.md`,
  `.trellis/spec/backend/plugin-integration.md`,
  `.trellis/spec/backend/runtime-inventory.md`, and
  `.trellis/spec/backend/config-bundle.md`.
- [ ] Confirm the current branch and base commit; do not start from a dirty
  unrelated file.

Validation:

```sh
git status --short
git rev-parse HEAD
```

Rollback: none (read-only).

## Step 1: Pin the artifact

- [ ] Download
  `https://cdn.modrinth.com/data/O4o4mKaq/versions/dGfCZHqk/GriefPrevention.jar`
  to a disposable path.
- [ ] Verify size `380232` and the Modrinth SHA-512 recorded in
  `research/upstream-griefprevention.md`.
- [ ] Compute SHA-256 from the downloaded bytes.
- [ ] Add one artifact to
  `baselines/paper-26-2-b135/runtime.lock.json` exactly as design §5.2.
  Use `plugins/GriefPrevention-16.18.7.jar` as the path.
- [ ] Do not add a `latest` URL, a source build, or a second artifact.

Validation:

```sh
python -B - <<'PY'
import hashlib, pathlib
p = pathlib.Path("plugins/GriefPrevention-16.18.7.jar")
b = p.read_bytes()
print(len(b), hashlib.sha256(b).hexdigest(), hashlib.sha512(b).hexdigest())
PY
python -B -m json.tool baselines/paper-26-2-b135/runtime.lock.json > /dev/null
```

Rollback: remove the added artifact entry from `runtime.lock.json`.

## Step 2: Generate and validate the normalized config template

Use a fully isolated **disposable declared root** under `.tmp/gp-verify/`; do not
modify `instances/main`, `server/`, `profiles/paper-26-2-b135`, or the live
`settings/instances.json`.

- [ ] Copy `scripts/`, `baselines/`, `requirements.txt`, and
  `settings/instances.example.json` into `.tmp/gp-verify/`.
- [ ] Copy `baselines/paper-26-2-b135` to
  `.tmp/gp-verify/profiles/paper-26-2-b135`.
- [ ] Write `.tmp/gp-verify/settings/instances.json` (v2) with one instance
  `gpverify` pointing at `instances/gpverify`, that profile, and a settings
  file; write the settings file with the required entry values.
- [ ] Create the disposable instance directory with a Paper 26.2 build 135 JAR,
  `eula.txt` containing `eula=true`, a high `server-port`, and
  `online-mode=false`.
- [ ] Run the copied `scripts/apply_config.py`/`install_runtime.py` from
  `.tmp/gp-verify/` so `--instance gpverify` resolves the disposable catalog.
  (They resolve the deployment root from their own `__file__`.)
- [ ] Install the pinned GriefPrevention JAR into the declared instance's
  `plugins/`.
- [ ] Boot once with no pre-existing `plugins/GriefPreventionData/config.yml`.
- [ ] Wait for `Done (`, confirm GriefPrevention enables, run `stop`, and
  confirm exit code `0`.
- [ ] Capture `scratch/plugins/GriefPreventionData/config.yml`.
- [ ] Apply every value from design §7 to the captured document.
- [ ] Boot a second time and confirm:
  - every §7 value is still present after the plugin rewrites the file;
  - no GriefPrevention configuration error or stack trace appears.
- [ ] Use the second-boot output as the baseline template.

Validation:

```sh
# Inspect the captured policy keys/values (adjust the parser to the committed
# template; the repository's tests use the stdlib `yaml_mapping` helper).
python -B - <<'PY'
from pathlib import Path
text = Path("<scratch>/plugins/GriefPreventionData/config.yml").read_text(encoding="utf-8")
for needle in ("Mode:", "PreventTheft", "BlockLandClaimExplosions", "RulesEnabledInWorld"):
    assert needle in text, needle
print("policy keys present")
PY
grep -n "GriefPrevention" <scratch>/logs/latest.log | tail -20
```

If 16.18.7 does not enable, stop and write `review/blocked.md` with the log
evidence. Do not substitute GriefPrevention 18.x.

Rollback: delete the scratch directory; the repository is untouched.

## Step 3: Commit the template and lock entry

- [ ] Copy the template to
  `baselines/paper-26-2-b135/config/plugins/GriefPreventionData/config.yml`.
- [ ] Compute its exact SHA-256.
- [ ] Add the single entry from design §6.1 to
  `baselines/paper-26-2-b135/config.lock.json`, keeping the existing JSON
  style and ordering (alphabetical by path is the current convention).
- [ ] Do not add `messages.yml`, `PlayerData/`, `ClaimData/`, `_schemaVersion`,
  `softMute.txt`, or `bannedWords.txt`.

Validation:

```sh
python -B - <<'PY'
import hashlib, json, pathlib
p = pathlib.Path("baselines/paper-26-2-b135/config/plugins/GriefPreventionData/config.yml")
d = json.loads(pathlib.Path("baselines/paper-26-2-b135/config.lock.json").read_text(encoding="utf-8"))
entries = [f for f in d["files"] if f["path"] == "plugins/GriefPreventionData/config.yml"]
assert len(entries) == 1
assert entries[0]["sha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
print("template hash matches")
PY
python -B -m json.tool baselines/paper-26-2-b135/config.lock.json > /dev/null
```

Rollback: delete the template and remove the manifest entry.

## Step 4: Update the CommandWhitelist surface

- [ ] Add the command names and aliases from design §8 to
  `groups.default.commands` in
  `baselines/paper-26-2-b135/config/plugins/CommandWhitelist/config.yml`.
- [ ] Keep the existing entries and YAML style.
- [ ] Do not add admin commands to the `default` group.

Validation:

```sh
python -B - <<'PY'
from pathlib import Path
text = Path("baselines/paper-26-2-b135/config/plugins/CommandWhitelist/config.yml").read_text(encoding="utf-8")
required = ["claim", "abandonclaim", "trust", "untrust", "trustlist",
            "containertrust", "accesstrust", "permissiontrust",
            "claimslist", "trapped", "ignoreplayer"]
for command in required:
    assert f"- {command}\n" in text, command
for admin in ("adminclaims", "deleteclaim", "gpreload"):
    assert f"- {admin}\n" not in text, admin
print("command surface matches design")
PY
```

Rollback: restore the previous CommandWhitelist file.

## Step 5: Harden the instance-state classifier

- [ ] Add `"ClaimData/"` and `"PlayerData/"` to `INSTANCE_PLUGIN_DIRS` in
  `scripts/apply_config.py`.
- [ ] Add a path-specific generated-file set containing
  `GriefPreventionData/messages.yml`, `GriefPreventionData/_schemaVersion`,
  `GriefPreventionData/softMute.txt`, and
  `GriefPreventionData/bannedWords.txt`; `classify()` returns `instance` for
  those `plugins/<plugin>/<inside>` paths.
- [ ] Do not add a GriefPrevention-specific code branch or policy logic.
- [ ] Extend `tests/test_apply_config.py::ClassificationTests`:
  - source: `plugins/GriefPreventionData/config.yml`
  - instance: `plugins/GriefPreventionData/PlayerData/<uuid>.yml`,
    `plugins/GriefPreventionData/ClaimData/<id>.yml`,
    `plugins/GriefPreventionData/ClaimData/_nextClaimID`,
    `plugins/GriefPreventionData/messages.yml`,
    `plugins/GriefPreventionData/_schemaVersion`,
    `plugins/GriefPreventionData/softMute.txt`,
    `plugins/GriefPreventionData/bannedWords.txt`
- [ ] Add a manifest refusal test: a manifest that labels one of those
  generated paths `source` exits `2`.
- [ ] Add a committed-bundle assertion that the manifest contains the GP config
  and excludes `messages.yml` and claim/player data.
- [ ] Add a template assertion for every design §7 value, using the existing
  stdlib YAML helper; if the helper cannot express a value, add the smallest
  focused parser support rather than a third-party dependency.

Validation:

```sh
python -B -m unittest tests.test_apply_config -v
```

Rollback: revert the classifier and test edits.

## Step 6: Update operator documentation

- [ ] Add a short GriefPrevention section to `docs/INSTANCE-SOP.md` (the current
  operator entry point) with:
  - the pinned version/path and data directory;
  - the §7 policy table;
  - the `plugins/GriefPreventionData/` layout and generated-state exclusions;
  - the English-messages decision;
  - install/apply/verify commands and the measured post-boot drift behavior;
  - the §11.4 two-player smoke checklist, including `/griefprevention:claim`.
- [ ] Do not edit the historical `docs/ASP-SOP.md`.
- [ ] Do not document a version or hash that is not in the lock.

Validation:

```sh
grep -n "GriefPrevention" docs/INSTANCE-SOP.md
git diff --name-only -- docs/ASP-SOP.md   # must be empty
```

Rollback: restore the previous docs section.

## Step 7: Full verification

- [ ] Run the targeted suites required by `plugin-integration.md` §6:

```sh
python -B -m unittest discover -s tests -p test_verify_runtime.py -v
python -B -m unittest discover -s tests -p test_install_runtime.py -v
python -B -m unittest discover -s tests -p test_apply_config.py -v
```

- [ ] Run the full suite:

```sh
python -B -m unittest discover -s tests -v
```

- [ ] Install and verify the runtime in the disposable declared root:

```sh
python -B .tmp/gp-verify/scripts/install_runtime.py --lock .tmp/gp-verify/profiles/paper-26-2-b135/runtime.lock.json --server-dir .tmp/gp-verify/instances/gpverify --dry-run
python -B .tmp/gp-verify/scripts/install_runtime.py --lock .tmp/gp-verify/profiles/paper-26-2-b135/runtime.lock.json --server-dir .tmp/gp-verify/instances/gpverify
python -B .tmp/gp-verify/scripts/verify_runtime.py --lock .tmp/gp-verify/profiles/paper-26-2-b135/runtime.lock.json --server-dir .tmp/gp-verify/instances/gpverify
```

- [ ] Render and check the config through the declared catalog:

```sh
python -B .tmp/gp-verify/scripts/apply_config.py --instance gpverify --dry-run
python -B .tmp/gp-verify/scripts/apply_config.py --instance gpverify
python -B .tmp/gp-verify/scripts/apply_config.py --instance gpverify --check
```

  Run the `--check` twice without a boot; both must be `UNCHANGED`.

- [ ] Boot the declared instance and complete §11.2.
- [ ] After the stop, run `apply_config.py --instance gpverify --check` and
  record the exact result. If it reports `UPDATE`, capture the changed bytes
  and record the post-boot drift in `review/responses.json`.
- [ ] Confirm a backup snapshot contains `plugins/GriefPreventionData/`
  (config, messages, claim/player data). If the backup is too heavy for the
  scratch run, inspect the generated filter and the backup manifest, and record
  the evidence in `review/responses.json`.

Rollback points:

- Step 1: revert `runtime.lock.json`.
- Step 3: revert `config/` and `config.lock.json`.
- Step 4: revert `CommandWhitelist/config.yml`.
- Step 5: revert `apply_config.py` and the tests.
- Step 6: revert `docs/INSTANCE-SOP.md`.
- Scratch deployments under `.tmp/` are disposable; remove them after the run.

## Step 8: Write the implementation response

- [ ] Write `review/responses.json` in the shape required by the Implementer
  profile.
- [ ] List every changed file, its intent, and the design clause it satisfies.
- [ ] State what was not done (non-goals).
- [ ] Record test evidence and the boot result.
- [ ] Record the measured post-boot `--check` result and any byte drift.
- [ ] Record which gameplay checks were not performed (the in-game smoke
  checklist is operator-run, not automated).
- [ ] If a finding cannot be fixed without touching read-only files, write
  `review/spec-gap.md` and stop that part.

## Step 9: Handoff to code review

- [ ] Do not commit.
- [ ] Hand the diff and `review/responses.json` to the Reviewer.
- [ ] Respond to each blocking finding; fix only the minimum needed.
- [ ] After the Reviewer returns `PASS`, the orchestrator updates the spec
  (Phase 3.3), commits with the repository's commit-message check, and archives
  the task.
