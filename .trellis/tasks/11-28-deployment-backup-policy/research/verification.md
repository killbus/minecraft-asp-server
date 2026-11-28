# Implementation verification — 2026-11-28

## Final result and boundary

Implementation candidate passes the independent code review and disposable Linux
gate. Final full discovery: **524 run, 520 passed, 4 skipped, zero failures/errors**
in 164.441 seconds. The four platform-only tests cover Windows path aliases,
CMD entrypoints (two suites), and atomic Windows Job proof. Windows runtime tests
remain paused by the user. Native Paper/Geyser/Java/Bedrock, admission and host
rollout remain pending; this evidence does not replace them.

No actual settings, saves, control roots, backup history or admission records
were created/migrated. Tests used disposable source copies, synthetic data,
mocked native checks and helper processes, with no Minecraft/JVM clients.

## Reproducible Linux run

Host: authorized Debian SSH target; Python 3.11.2, existing isolated PyYAML 6.0.3.
Source copy: `/tmp/minecraft-backup-policy-XzEjMt91/round3`.

```sh
PYTHONPATH=/tmp/minecraft-instance-check-7oqi4y6V/deps \
  python3 -B -m unittest discover -s tests -p 'test_*.py'
```

Full log: `round3/full.log` under the scratch directory above. Source bundle
contains 115 public source/example/doc files; excluded real ignored settings,
server data, control, backups, unrelated extensions and local scratch.

- Source tar SHA256:
  `d5c60e3e96d921eea98258fc0155ac85edb5861a4a11d31081d1a74eabfaf341`
- Packed source-sha256.json SHA256:
  `c06fe619aa9595e3ab4b3e19797fde63bbe8b44c61f023c72b1f27b2818b96dd`
- All 115 packed file hashes were independently checked in the remote copy.
- 64 Python AST files, 5 Bash syntax files and 5 JSON source/examples passed.
- No configured dedicated linter/type checker exists; AST is a syntax check,
  not a substitute claim of static typing.
- Local scripts/tests/example/lock/requirement bytes match the tested manifest
  except safe_paths.py: final staging normalized CRLF to LF and removed one blank
  EOF line; its AST was proven identical. Final safe_paths.py SHA256 is
  `298a604c04e37bf3926cc2012eb7c3a6d05fba523589afb5279d0188e9950475`.
  Other later edits affect documentation, specs and task/journal records only.
- Task context manifests validate; changed executable documentation JSON
  examples and final staged whitespace checks pass.

## Iterations and review resolutions

Initial standalone history run: 20 tests passed in 1.344 seconds. Subsequent
independent review added a regression for unexpected empty layout2 envelope
directories; it is included in the final full suite.

First focused lifecycle/context/backup/entrypoint/candidate run: 101 tests,
5 failures, 1 error, 1 skip. Obsolete expected diagnostics, a fabricated
no-catalog owner fixture and an omitted fixture repository were corrected.

First full run: 516 tests, 4 failures, 4 errors, 4 skips. Updated declared-root
fixtures removed marker interference with absent-root tests; empty PACK_URL
environment fallback now uses explicitly declared empty settings; missing
settings tests remove the declared file rather than substituting another path.
Remaining pure-policy diagnostics and IPC deployment identity fixtures were
updated. No production behavior was weakened to satisfy old fixtures.

Independent review fixed two concrete production issues:

1. Historical layout2 accepted an extra empty top-level directory. Restore its
   historical envelope restriction without importing current metadata rules.
2. Status could report STOPPED despite live IPC or an orphan child when other
   evidence was absent. Reuse policy-independent evidence checks and refuse
   uncertain state. Two actual CLI regressions cover this with damaged policy.

Final full run includes these fixes and the new actual live-A/stopped-B backup,
policy freeze, fresh-source capture, old/current retention and candidate tests.
The known unrelated mocked-website listener race from the prior task did not
recur in either full run here; this task does not claim to fix that baseline race.

## Acceptance mapping

| Criteria | Evidence |
| --- | --- |
| AC1 policy/context | test_deployment_backup_policy, test_instance_context: strict types/keys/env, frozen shared identity, namespaces, path checks |
| AC2 operational routes | guard/apply/install/pack/entrypoint/scene suites; shared gateway and exact declared unmarked roots |
| AC3 lifecycle/mirrors | policy, snapshot, lifecycle and switch suites: cold versus fresh operations, failure ordering, mirrors, retention |
| AC4 owner/capture/control | real Services drift and same-selection, real helper owner/stopped-B authenticated IPC, offline lease order, source edit rejection, damaged settings/policy status-stop |
| AC5 current evidence | snapshot options/provenance/hash mismatch, archived Windows paths, mixed history/current-only freshness and pruning |
| AC6 migration | missing/v1 refusals, unchanged root adoption, no admission bypass, documented prior-release stop/backup and adopted-identity rollback |
| AC7 history/candidate | standalone legacy integrity/read-only tests, candidate v2/isolation, mirror/fresh/no-prune metadata and source revalidation |

These establish implementation/fixture acceptance on Linux. Windows/native
acceptance remains explicitly open, so retain the task as in_progress and do
not archive or describe this as production rollout.
