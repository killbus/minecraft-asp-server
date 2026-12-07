# Out-of-scope findings recorded during Phase 2 implementation

These are pre-existing issues discovered while implementing design.md §5–§8.1.
Per the ownership rules, none of them were fixed in this task's diff.

1. `docs/INSTANCE-SOP.md` "Snapshots and restoration" section (lines ~559–647,
   before the replaced restore procedure) still documents the retired layout6
   backup engine (`OWNER.json`, `snapshot.json`, `provenance/`, `assets/packs/`,
   `tooling.json`, `recovery.json`, `manifest.sha256`, `COMPLETE`) as if it were
   the current snapshot model. design.md §8.1 scoped only the restore steps
   (former lines 648–727) for Phase 2; the backup-model description above it is
   now inconsistent with the Duplicacy 3.x pipeline and should be rewritten in a
   follow-up (likely during Phase 3 spec sync).

2. `docs/SINGLE-WORLD-SOP.md` still references the retired layout6 snapshot
   vocabulary in "Backups and restore" (`layout6 copies contain all native
   saves...`, `python -B scripts/legacy_backup.py` verification block at the
   end of the file). The `--world` sections were updated per design.md §8.1;
   the layout6 backup text needs the same treatment as finding 1.

3. `tests/test_resource_pack_selection.py` still uses
   `selection.select(self.root, check=True)` positional-second-argument style
   in one place (`test_legacy_startup_does_not_read_native_properties` at line
   ~146 calls `selection.main([])` only, but `select(root, check=True)` remains
   a legal call). No action required; noted only because the second positional
   parameter previously carried `world`.

4. `scripts/instance_context.py::validate_single_world` reads `level-name`
   through `select_resource_pack.read_properties` via a local import to honor
   the §4 dependency rule (`instance_context` must not top-level import
   `select_resource_pack`). If the dependency graph is later inverted, this
   local import can become a top-level one.
