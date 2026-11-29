# Offline protection and packs: execution

Requires approval of parent final design; do not start while planning.

1. Pin layout4 representative fixtures and semantic-negative cases under historical
   tests; preserve flat/layout2/layout3 behavior and no core imports.
2. Implement observation decoding/capture/recheck and pure archived validation.
   Test malformed raw, schema2 dangerous references, missing/empty/drifting reports,
   derived reasons, actual versus expected digest and cross-platform observation.
3. Add shared local asset grammar/root/inventory and settings projection integration.
   Implement streaming capture with frozen inventory, exact source identity and
   SHA1/SHA256/size. Do not keep ZIP bytes in CapturedProvenance.
4. Implement layout5/recovery2 writer/verifier/inventory/prune and standalone
   layout4 verification. Keep both verifiers shippable in the same change.
5. Implement immutable offline publisher, per-request safe HTTP handler and fixed
   owned scene root/prefix. Extend protected topology and overlap checks.
6. Complete source-loss reconstruction and semantic-tampering tests. Update SOP,
   examples, .gitignore and affected backend specs. Hand scene scripts to Python
   child only after edits/checks finish.
7. Independent code/spec check and applicable Windows/disposable Linux tests.

Primary files: instance_backup.py, backup_recovery.py, backup_instance.py,
instance_context.py, host_settings.py, select_resource_pack.py, serve_packs.py,
check_scene.py, scenes/frpc-shared-tcp.sh, legacy_backup.py and small shared helpers.
Do not change native readiness or stop/IPC gates to accommodate archive behavior.

Validation: parent implement.md commands for backup/recovery/admission tooling,
policy/history, pack selection/serving/scenes; new observation/publication suites;
git diff --check and Python/shell syntax. A code reviewer checks the whole child,
including legacy semantic equivalence and request-time race behavior.

Rollback: restore previous code/settings contract, preserve new snapshots/assets
as separate evidence. Never convert history, delete pinned packs or erase identity.
