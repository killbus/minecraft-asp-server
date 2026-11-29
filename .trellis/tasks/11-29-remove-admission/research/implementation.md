# Core implementation

Removed admission from ordinary operation. Instance context no longer contains or
resolves its path/model; source selection, preflight, generation capture and offline
backup never inspect retired admission or report files. Deleted the live admission
parser, observation module and publication CLI. Successful scene/serverctl checks
report only the automatic preflight result.

Current snapshots are layout6 with recovery schema3. Exact source membership and
recovery binding omit all admission, observation and report fields. Recovery keeps
catalog/profile/settings/templates/runtime/tooling/pack integrity and unresolved
external input requirements. Inventory grants freshness and retention only to
verified owned layout6; format5 is historical. The separate historical implementer
owns its frozen verifier and independent fixtures.

Moved the unchanged safe regular/optional file readers into safe_paths.py so
backup and tooling keep descriptor identity checks, no-follow/nonblocking opens,
hardlink rejection and bounded reads without importing a retired subsystem.
Moved the readiness adapter constant to paper_profile.py; installed semantic,
owned listener and protocol checks remain unchanged.

Renamed the optional isolated developer harness to
tests/native_instance_runtime.py. It keeps explicit runtime authorization,
scratch/source isolation, immutable owner control binding, automatic readiness,
switch/stop and disposable snapshot checks. It creates no acceptance record,
pending category list or lifecycle observation report, and has no publication
workflow. Its CLI flags remain --authorize-native-runtime, --check and --action;
the private test binding is .native-runtime.json.

Retired admission-only test modules and fixture manufacturing. Kept independent
runtime, recovery, pack, tooling, source-read race and ownership tests; added
regressions for malformed/protected-reference/linked/hardlinked/unreadable retired
files, appearance during capture, revalidation after edits, schema3 exactness,
layout6 archives, and old layout5 retention/freshness isolation.

## Windows verification

Interpreter: the existing validation-venv under
.tmp/deployment-operation-boundaries/.tmp/ (Python with pinned PyYAML).

- Context, recovery, layout6 packs, removed-admission and tooling: 45 tests passed
  in 244.027 seconds.
- Safe paths, isolated runtime harness, backup, readiness and deployment policy:
  94 tests in 539.003 seconds; 90 passed and 4 platform-specific skips.
- Follow-up after strengthening denied-lstat coverage and adding recovery-field
  and optional-reader cases: 3 passed in 13.142 seconds (2 new cases, 1 rerun).
- Combined distinct core cases: 141 (137 passed, 4 skipped); execution count 142.
- All top-level scripts/tests parse and compile; git diff --check passes.

Private local logs are retained in the main workspace at
.tmp/remove-admission-windows-core.log,
.tmp/remove-admission-windows-integration.log and
.tmp/remove-admission-windows-followup.log. Two tooling Git fixture directories
were retained by the pre-existing scratch cleanup helper after Windows delayed
cleanup warnings; assertions passed. No production data/settings/backup edits or
native game launches were performed by this implementation worker.

Parent coordinates Linux verification, independent review and delivery. This
worker made no Git commits and did not contact production.
