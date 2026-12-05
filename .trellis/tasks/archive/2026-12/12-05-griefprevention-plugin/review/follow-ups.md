# Follow-ups (out-of-scope findings, not fixed by this task)

Recorded per task ownership rules: pre-existing issues discovered during
verification are logged here, not fixed inline.

1. **Pre-existing full-suite test error in `tests/test_instance_backup.py`**
   - Symptom: `python -B -m unittest discover -s tests -v` reports
     `Ran 443 tests in 647.349s — FAILED (errors=1, skipped=15)`; the single
     error is
     `test_cold_freshness_uses_utc_metadata_and_manual_ignores_interval`
     with `AttributeError: module 'instance_backup' has no attribute 'timezone'`.
   - Cause: `tests/test_instance_backup.py` line 86 references
     `backup.timezone.utc`, but `scripts/instance_backup.py` line 13 imports
     only `from datetime import UTC, datetime, timedelta` (no `timezone`).
   - Provenance: both files are unmodified by this task (last touched by
     commits `3c0badc` / earlier backup-migration work). Reproduced on a clean
     checkout of those files with no GP changes loaded.
   - Not fixed here because it is outside this task's scope (GP integration);
     fixing it would mean touching `scripts/instance_backup.py` or the test,
     which this task's ownership rules forbid.

2. **Stale repo-level `profiles/paper-26-2-b135/` copy**
   - The repo-level `profiles/paper-26-2-b135/` directory is out of sync with
     `baselines/paper-26-2-b135/`: its `config.lock.json` lists 26 files vs the
     baseline's 30, missing `plugins/CommandWhitelist/config.yml`,
     `plugins/GriefPreventionData/config.yml`, `plugins/LuckPerms/config.yml`,
     and `plugins/LuckPerms/yaml-storage/groups/default.yml`; its
     `runtime.lock.json` lists 9 artifacts vs the baseline's 12, missing the
     `commandwhitelist`, `griefprevention`, and `luckperms` artifact entries.
     (The baseline gains CommandWhitelist/GriefPrevention from this task;
     the LuckPerms gap predates it.)
   - Discovered in the prior session while preparing the scratch root (the
     scratch root's `profiles/` copy was made from `baselines/` per design
     §11.1 and is correct).
   - Not fixed here because design §2 non-goals exclude live/profile
     deployment changes and the orchestrator's execution notes forbid touching
     anything outside the declared scratch root and the task-owned files.
