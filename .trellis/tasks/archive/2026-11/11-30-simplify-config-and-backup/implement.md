# Implementation Plan: Simplify Startup Semantic Checks and Offline Backup

## Ordered Checklist

1. **Delete obsolete modules, tests, and historical fixtures (`design.md §8`)**:
   - Delete `scripts/legacy_backup.py`, `scripts/backup_recovery.py`, `scripts/paper_profile.py`, `scripts/tooling_provenance.py`.
   - Delete `tests/test_legacy_backup.py`, `tests/test_legacy_layout4.py`, `tests/test_legacy_layout5.py`, `tests/test_backup_recovery.py`, `tests/test_recovery_tooling.py`, `tests/test_paper_profile.py`, `tests/test_layout6_protection.py`, `tests/fixtures/legacy-layout4/`, `tests/fixtures/legacy-layout5/`.

2. **Eliminate `PyYAML` requirement & enable stdlib Python fallback (`design.md §5.1`)**:
   - Update `requirements.txt` to comment-only stdlib notice.
   - Simplify `scripts/python_environment.py` (check Python `>= 3.11` and valid path/pointer bytes only; remove `PyYAML` checks).
   - Update `scripts/python-env.sh` and `scripts/python-env.cmd` to fall back to `python3`/`python` on `PATH` when `ASP_PYTHON`, `settings/python.path`, and `.venv` are absent.

3. **Remove `paper_profile` and `adopt` / `identity.json` ceremony (`design.md §5.2–§5.3`)**:
   - Simplify `scripts/instance_guard.py` to `declared_context`, `offline_writer`, and `validate_selected_paths`.
   - Update `scripts/apply_config.py` and `scripts/instance_context.py` to remove `paper_profile` and `registered_context` calls.
   - Remove `adopt` subcommand from `scripts/serverctl.py`.

4. **Implement thin native offline backup & verifier (`design.md §5.4–§5.5`)**:
   - Rewrite `scripts/instance_backup.py` (`SnapshotFailure`, `SnapshotResult`, `validate_backup_targets`, `create_snapshot`, `verify_snapshot`) with `<base>/<instance>/<timestamp>/{data/,manifest.sha256,COMPLETE}` layout and full `backup_policy` support (`targets`, `keep`, `require_all`, `cold_start`).
   - Simplify `scripts/verify_backup.py` to thin CLI over `verify_snapshot`.
   - Simplify `scripts/backup_instance.py` and `scripts/instance_lifecycle.py` to use thin `instance_backup` directly under `Lease` locks without `tooling_provenance` or `identity.json`.

5. **Align test suite (`design.md §7–§8`)**:
   - Update all remaining affected tests listed in `design.md §8`.
   - Run full test suite using **plain system Python (without `PyYAML` installed)** to prove zero external dependencies!

## Validation Commands

```powershell
# 1. Confirm zero stale references in scripts/
rg -n "legacy_backup|backup_recovery|paper_profile|tooling_provenance|import yaml|PyYAML|adopt_context|bind_identity|registered_context|identity\.json|OWNER\.json|snapshot\.json" scripts/

# 2. Verify CLI surface (list, run, backup only)
python -B scripts/serverctl.py --help

# 3. Verify shell syntax
sh -n scripts/python-env.sh
bash -n scripts/start.sh

# 4. Run full test suite with stdlib-only Python (no PyYAML!)
python -c "import importlib.util; assert importlib.util.find_spec('yaml') is None, 'use stdlib-only python'"
python -m unittest discover -s tests
```

## Risky Files & Rollback Points

- `scripts/python-env.sh` & `scripts/python-env.cmd` — verify POSIX `sh` compatibility and CMD delayed-expansion safety; ensure explicit invalid `ASP_PYTHON` / `settings/python.path` still fails exit `2` without falling back to `PATH`.
- `scripts/instance_backup.py` — ensure `.instance-control` is excluded (so held `lease.lock` on Windows doesn't trigger `PermissionError` during backup copy!), ensure `COMPLETE` is written last after `fsync`, and ensure pruning never touches unknown/historical directories.
- Rollback: standard git revert; no on-disk catalog or historical backup directories are mutated.
