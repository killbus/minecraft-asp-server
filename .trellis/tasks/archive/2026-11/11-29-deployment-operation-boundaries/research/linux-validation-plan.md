# Linux validation matrix

Prepared by the existing trellis-check reviewer after the user's Linux-test
authorization. This is a plan, not Linux execution evidence. No SSH or tests were
started by the reviewer. Parent owns host recovery and transfer; use only the
fresh root supplied by the parent, not the stale `repo-core` export. Existing
Windows results remain valid for unchanged code and Windows-only behavior.

Parent subsequently recovered the disposable host through its second NIC
`10.1.1.216`, retaining SSH host-key identity `192.168.216.3`. The old temporary
root is gone and the parent found no old test process. New provision root:
`/tmp/minecraft-operation-validation-XnhbCxJU`; the parent-supplied 153-file source
transfer digest is
`f7ada19e243d90af53aaca14463bd2419df5e052d29a1ab4af14abb5183ba31a`.
Provisioning is complete: repository child directory is `repo`, Python is 3.13.2
with PyYAML 6.0.3, tmux is 3.3a and OpenSSL is 3.0.11. `ss`, shell tools and Git
are available. The reviewer verified all 153 source bytes against the archive
before starting a flock-guarded serial supervisor; evidence is under the provision
root's `validation/`. The parent expanded execution to every repository test
module, with previously uncovered modules in group 8 (45 modules total).

## Prerequisites and isolation

- Parent verifies transferred file hashes against the final isolated worktree,
  including tests/fixtures, baseline locks/config/settings examples, requirements
  and the executable admission-migration fence in `docs/INSTANCE-SOP.md`. Do not
  copy runtime data, private settings/profiles, admission, venv or generated packs.
- CPython >=3.11, working `venv` with `with_pip=False`, and PyYAML 6.0.3. The
  prepared interpreter is expected at the new provision root's
  `venv313/bin/python`. Verify its actual version and dependencies after provisioning.
- Required executables: `bash`, `sh`, `git`, `sleep`, real `tmux`, standard POSIX
  utilities, and working `ss -ltn` or `netstat -ltn`. No actual Java, Paper,
  Geyser, HAProxy, frpc, Minecraft clients or external service credentials are
  needed for these helper suites. Installer network tests use local HTTP.
- For previously extracted tmux 3.3a, prepend the prepared root's `tools/usr/bin`
  to PATH and retain `tools/usr/lib/x86_64-linux-gnu` in LD_LIBRARY_PATH. The real
  tmux test intentionally launches a server with PATH `/usr/bin:/bin`; it invokes
  tmux by its resolved absolute path and inherits the library environment. Verify
  the executable runs, not merely that `which` finds it.
- Use a writable/executable Linux filesystem with same-volume renameat2
  `RENAME_NOREPLACE`, directory fsync, flock, hardlinks, symlinks and FIFOs.
  `/proc` process identities, descriptors and TCP/UDP tables must be visible to
  the test user; loopback IPv4 and IPv6 must be usable for full readiness coverage.
  Avoid a noexec `/tmp` mount: several fixtures copy `sleep` under scratch and run it.
- Run from the supplied export root using its own `.tmp` scratch trees. Clear
  caller-provided ASP_PYTHON/Python-path and retired backup overrides that could
  influence tests; preserve only deliberately required library/PATH settings.
  Do not activate or mutate a production environment. Inspect any previous
  surviving test sessions before starting a new run; clean up only identified
  disposable helpers, never broad process-name matches.

Example environment after the parent supplies the root (the first variable must
be set to that confirmed root before using this block):

```sh
ASP_LINUX_ROOT=/tmp/minecraft-operation-validation-XnhbCxJU/repo
ASP_TEST_ENV=/tmp/minecraft-operation-validation-XnhbCxJU
ASP_TEST_PYTHON="$ASP_TEST_ENV/venv313/bin/python"
ASP_LOG_DIR="$ASP_LINUX_ROOT/.tmp/linux-validation"
export PATH="$ASP_TEST_ENV/tools/usr/bin:$PATH"
export LD_LIBRARY_PATH="$ASP_TEST_ENV/tools/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
unset ASP_PYTHON ASP_PYTHON_SOURCE PYTHONPATH PYTHONHOME
unset KEEP BACKUP_REQUIRE_ALL BACKUP_MIN_INTERVAL ASP_SKIP_BACKUP BACKUP_ROOT BACKUP_TARGETS
unset ALLOW_ONLINE SETTINGS_DIR
cd "$ASP_LINUX_ROOT"
mkdir -p "$ASP_LOG_DIR"
"$ASP_TEST_PYTHON" -B -c 'import sys, yaml, venv; assert sys.version_info >= (3,11); assert yaml.__version__ == "6.0.3"; print(sys.version); print(sys.executable); print(yaml.__version__)'
command -v bash sh git sleep tmux
tmux -V
openssl version
ss -ltn
```

If only netstat is available, replace the last command with `netstat -ltn` and
record the selected tool. Host provision paths may be changed by the parent;
preserve the explicit interpreter and library selection in the evidence.

## Required Linux-specific sentinels

These cases are included in the full groups below. Use their exact IDs to isolate
a failure; do not add reruns to an apparent unique test count.

| Required behavior | Exact test IDs (prefix `tests.`) | Execution requirement |
| --- | --- | --- |
| Actual no-clobber resource-pack publication | `test_resource_pack_assets.PackAssetTests.test_publisher_default_immutable_name_and_idempotent_explicit_name`; `.test_publisher_racing_destination_is_never_overwritten` | The success case calls real libc renameat2; the racing wrapper calls the original primitive and must preserve competing bytes. No replacement mock for this evidence. |
| FIFO substitution during bounded evidence read | `test_admission_observation.BoundedEvidenceReadTests.test_fifo_substitution_cannot_block_the_bounded_read` | Must run on POSIX; checks O_NONBLOCK/O_NOFOLLOW before opening actual substituted FIFO. |
| HTTP special files and aliases | `test_serve_packs.PrefixedServerTests.test_a_special_file_planted_after_startup_is_refused_without_blocking`; `.test_a_symlink_planted_after_startup_is_refused`; `.test_a_replaced_root_symlink_is_refused`; `.test_a_hardlink_planted_after_startup_is_refused` | Actual loopback HTTP server and real filesystem aliases/FIFO; no dependency skip. |
| Source-loss selected-data and local-pack recovery | `test_layout5_protection.Layout5ProtectionTests.test_source_loss_restores_all_selected_local_slots_original_names_and_unadmitted_state`; `test_backup_recovery.BackupRecoveryTests.test_source_loss_reconstruction_preserves_exact_catalog_reports_and_selected_inputs` | Delete only fixture sources; reconstruct exact selected inputs/packs while keeping missing/invalid admission truthful. |
| Frozen historical verifier | `test_legacy_layout4.LegacyLayout4Tests.test_pinned_fixture_and_cross_host_bindings_verify`; `.test_standalone_no_source_access_or_mutation` | Preserve historical semantics, standalone imports and read-only behavior; whole history group also required. |
| Real tmux with stale server environment | `test_python_environment.RealTmuxEnvironmentTests.test_existing_server_environment_cannot_replace_selected_venv` | Must run, not skip: real `tmux -L asp-env-<uuid>`, selected venv-only marker, both generated pane commands. Fixture kills only its own socket server. |
| Real venv/owner/generation identity | `test_instance_background.InstanceBackgroundTests.test_real_venv_preserves_marker_and_rejects_stale_generation`; `.test_two_background_clients_launch_only_one_child` | Actual detached owner and disposable child; allow bounded losing request (~62s) and 180s fixture child lifetime. |
| Linux lease inheritance and owner-loss boundaries | `test_instance_process.InstanceProcessTests.test_owner_termination_at_every_launch_boundary`; `.test_deployment_and_instance_evidence_publish_before_resume` | All six boundaries; Linux child retains both inherited leases until exit, including eventual release beyond leader zombie observation. |
| Native listeners and alias refusal | `test_native_instance_acceptance.NativeAcceptanceTests.test_real_owner_lease_readiness_ipc_stop_and_pending_evidence`; `.test_symlink_and_hardlink_copies_refuse` | Neither Linux-only case may skip; real helper sockets and A/B transitions, not actual gameplay. |
| Linux IPv4/IPv6 listener ownership | `test_instance_readiness.InstanceReadinessTests.test_current_logs_owned_native_listeners_and_proxy_status_are_all_required`; `.test_ipv6_native_tcp_and_udp_tables_and_proxy_header` | Actual TCP/UDP/PROXY protocol peer and /proc ownership. Report unavailable IPv6 as a specific gap. |
| Mux process table and occupied port | full `test_frpc_shared_tcp_reload.ReloadTests` and `test_frpc_shared_tcp_mux_lifetime.MuxLifetimeTests`, especially `.test_up_refuses_an_occupied_listen_port` | Linux process-table and listen-tool cases must execute. Fixtures rename copies of sleep to haproxy and record signals; they do not target a real HAProxy service. |
| Reviewed admission without original native source | `test_admission_publication.AdmissionPublicationTests.test_prepare_preserves_absence_and_publish_uses_exact_bytes_after_native_source_loss`; `.test_replacement_uses_platform_durability_for_candidate_and_rollback` | POSIX replace plus directory fsync, exact preserved bundle bytes, current validator after publication. Full failure/rollback suite required. |

## Safe execution groups and exact broad commands

Run groups **serially**, each in a separate Python process. All currently affected
modules are covered below without repeating module entries. Do not run unittest
methods concurrently inside one interpreter: many tests patch global modules or
environment, and mux/reload pidfile roots are process-ID-derived. Separate roots
do not isolate `/proc`, foreign-game detection or filesystem load, so keep the
native process/scene/harness groups exclusive on this host. Do not edit operational
scripts while an owner test runs: its tooling identity intentionally freezes them.

Capture exit status for every command and inspect its full log. A failed group
is evidence to diagnose, not a reason to proceed as if its later assertions ran.

```sh
"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_admission_observation tests.test_resource_pack_assets \
  tests.test_serve_packs tests.test_layout5_protection \
  tests.test_backup_recovery tests.test_recovery_admission_tooling \
  tests.test_instance_backup tests.test_deployment_backup_policy \
  -v > "$ASP_LOG_DIR/01-protection-assets.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_legacy_backup tests.test_legacy_layout4 \
  tests.test_admission_migration_recipe \
  -v > "$ASP_LOG_DIR/02-history-migration.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_admission_publication tests.test_instance_context \
  tests.test_native_instance_acceptance \
  -v > "$ASP_LOG_DIR/03-admission-harness.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_instance_process tests.test_instance_lifecycle \
  tests.test_instance_switch tests.test_instance_background \
  tests.test_python_environment tests.test_scratch_strict \
  -v > "$ASP_LOG_DIR/04-ownership-python.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_instance_entrypoints tests.test_single_world_scripts \
  tests.test_frpc_scene_manifest tests.test_frpc_scene_spawn \
  tests.test_frpc_shared_tcp_scene tests.test_single_world_scenes \
  tests.test_frpc_scene_configs tests.test_frpc_shared_tcp_reload \
  tests.test_frpc_shared_tcp_mux_lifetime \
  -v > "$ASP_LOG_DIR/05-wrappers-scenes.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_entry_config tests.test_resource_pack_selection \
  tests.test_backup_settings tests.test_paper_profile \
  tests.test_instance_guard tests.test_instance_readiness \
  -v > "$ASP_LOG_DIR/06-consumers-readiness.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_install_runtime tests.test_apply_config tests.test_verify_runtime \
  -v > "$ASP_LOG_DIR/07-config-runtime.log" 2>&1

"$ASP_TEST_PYTHON" -B -m unittest \
  tests.test_check_commit_message tests.test_plain_website_check \
  tests.test_probe_public_entry tests.test_probe_public_udp \
  tests.test_smoke_frpc_shared_tcp_harness tests.test_sync_natfrp_cert \
  tests.test_instance_windows_publication \
  -v > "$ASP_LOG_DIR/08-other-repository.log" 2>&1
```

Run the complete Linux config group: the two Windows-specific fixture exclusions
from the previous run are not exclusions on Linux. The Windows publication-only
module is included for complete discovery accounting and its five skips are
expected; its verified native Windows results remain authoritative.
`test_instance_process` skips its one Windows Job
case on Linux, `test_scratch_strict` skips two Windows error-145 cases, and wrapper
modules can skip explicit CMD-only methods. Those are legitimate platform skips;
missing bash/tmux/ss, filesystem alias support or Linux listener tests are not.

Shell syntax check, once for the transferred source:

```sh
for script in scripts/python-env.sh scripts/start.sh scripts/backup.sh \
  scripts/serve-packs.sh scripts/scenes/frpc.sh scripts/scenes/frpc-shared-tcp.sh
do
  bash -n "$script" || exit
done
```

No standalone linter/type checker is configured. Reuse the 42-file Windows
AST/in-memory compile and diff checks for identical transferred bytes; rerun them
after any source fix. If a Linux finding requires code changes, identify its
Windows consumers and rerun only the affected prior checks before final review.

## Evidence and completion

Record interpreter/tmux versions, exact export hash inventory, group command,
exit status, test count, elapsed time and every skip reason. Confirm all required
sentinels executed and only disposable helper processes were used. Preserve
failed logs and distinguish pre-fix failures from final results. No gameplay or
production admission follows from these tests. Update the parent/child review
records only after the required Linux evidence exists; until then AC8 remains open.
