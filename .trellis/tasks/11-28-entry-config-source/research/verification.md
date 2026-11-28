# Implementation verification — 2026-11-29

## Final result and boundary

The implementation candidate passes independent whole-scope review and the
disposable Linux gate. Final discovery: **535 run, 531 passed, 4 skipped, zero
failures/errors**, in 250.557 seconds. The four Windows-only skips cover path
aliases, CMD entrypoints in two suites and atomic Windows Job proof. Windows
runtime tests remain paused by the user. Real Paper/Geyser/Java/Bedrock testing,
native admission and host rollout remain pending.

No actual host settings, saves, backup history, control state or admission records
were read or changed. Tests used isolated public-source copies, synthetic data,
mocked native evidence and helper processes; no Minecraft/JVM/client was started.
Velocity remains deferred because of its additional performance cost.

## Reproducible Linux run

Host: authorized Debian SSH target. Python 3.11.2 and PyYAML 6.0.3, with the latter
extracted from a SHA-256-verified PyPI wheel only into disposable scratch `deps`.
Source: `/tmp/minecraft-entry-source-jqXkmNEN/round5`.

```sh
PYTHONPATH=/tmp/minecraft-entry-source-jqXkmNEN/deps \
  python3 -B -m unittest discover -s tests -p 'test_*.py'
```

Remote full log: `round5/full.log` under the scratch directory above. A local
ignored copy is `.tmp/entry-source-validation/round5-full.log`. The source bundle
contains 116 public source/example/documentation files; it excludes actual ignored
settings, server data, control state, backup history, unrelated extensions and
local worktree/scratch content.

- Source tar SHA-256:
  `bbff22f9cc4815a6eb98df38f7cbf3a5846a2037ea4f1d2ef682f2f5a96042c2`.
- Packed `source-sha256.json` SHA-256:
  `acad42a713f77fa3498a8d27f9f32b04816af83f298ff427ac67e163a954d194`.
- All 116 packed source hashes were independently verified in the remote copy.
- 66 Python AST files, 5 JSON source/examples, 26 exact template hashes and
  5 Bash syntax files passed.
- There is no configured dedicated linter or type checker. AST parsing verifies
  syntax and is not a claim of type checking.
- Context manifests validate: 8 implementation entries and 9 review entries.
- Eight complete documentation JSON examples and one pre-existing ASP member
  fragment passed parsing; staged whitespace checks passed. All 116 local files
  match the tested manifest. All staged implementation bytes match it exactly;
  112 indexed files match byte-for-byte, with the other four being unchanged CMD
  files whose existing CRLF checkout/LF index difference matches `.gitattributes`.
  Later task and journal bookkeeping does not alter tested implementation bytes.

## Iterations and review corrections

Initial focused Linux run: 173 tests, 172 passed and one Windows-only skip in
262.781 seconds. It covered entry mapping, profile/runtime/context, ownership,
entrypoints, candidate evidence and backup policy while renderer tests were still
being completed.

First full run: 523 tests, 56 failures and 4 skips in 215.900 seconds. Fifty-five
scene failures came from one shared copied-script fixture omitting the new
`entry_config.py` dependency. The remaining failure was an incorrect expected
backslash count in a Properties escaping assertion. Owners corrected the shared
fixture and assertion without weakening production behavior. Local round3 and
round4 bundles were superseded before execution; they are not test evidence.

Independent review identified and verified fixes for:

1. Profile descriptor fields and digest could originate from separate reads.
   Parse and hash one captured byte string, with a deterministic edit regression.
2. Invalid UTF-8 manifests and non-array placeholder declarations could escape
   controlled refusal. Reject them with redacted diagnostics and exit 2.
3. Renderer test migration needed explicit linked-save, file-as-root and captured
   bytes/no-reread coverage. Restore those tests and add stopped-B/owned-A and
   quoted generated YAML port integration regressions.
4. Operator/spec examples needed explicit generated media ports and exclusive
   temporary-file creation. Synchronize them with the implementation.

The final suite also covers exclusive publication temporary-file ownership:
pre-existing temporary files are neither truncated nor deleted, and failures
after replacements begin explicitly report possible partial application.
See [implementation-review.md](implementation-review.md) for the whole-scope
contract trace and final PASS. All fixes and final renderer tests are in round5.

## Acceptance mapping

| Criteria | Evidence |
| --- | --- |
| AC1 generated entry | `test_entry_config`, `test_apply_config`: distinct ports/advertised endpoint, explicit equal media port, immutable projection and repeat application |
| AC2 exact mapping | Same suites: root/separate profiles, declaration/occurrence/native-slot checks, literals/comments/defaults/shadows, complete semantics before replacement |
| AC3 native semantics | `test_entry_config`, `test_paper_profile`, lifecycle/entrypoint suites: compatible binds, coupled options, shared fingerprints, zero-port installed equivalence and endpoint drift refusal |
| AC4 input ownership | Settings and artifact/selected renderer tests: four reserved names by presence in settings/CLI/environment, redaction, pre-secret failure, ordinary/resource-pack behavior preserved |
| AC5 selection/artifact | Renderer/context/guard suites: selected and exact raw parity, mixed selectors/wrong paths/catalog rejection, explicit artifact independence and no reserved use |
| AC6 offline ownership | Renderer/guard suites: absent-root no-write previews, no runtime/admission required for preparation, held root/uncertain child/unsafe path refusal and stopped B while A owns leases |
| AC7 coherent capture | Deterministic renderer and descriptor regressions: pre/post-lease source edits, locks/templates/membership, captured bytes used for hashing/rendering, lease through replacement and partial-publication errors |
| AC8 admission/operations | Entry/context/entrypoint tests: changed lock invalidates admission, startup/backup refuse stale evidence, offline preparation does not admit, narrow stop/status tolerate retired render inputs |
| AC9 captured evidence | Backup/candidate suites: layout3 and candidate entry provenance, old layout3 retained settings key verifies as bytes, authorized scratch-only generation and no implicit runtime rendering |
| AC10 operator contract | Settings/profile README, instance/single-world/ASP SOP and five backend specs: ownership, commands, external inputs, prior-release stop/backup, admission renewal and matched rollback |

This establishes Linux implementation/fixture acceptance. Retain the task as
`in_progress` and do not archive while Windows/native acceptance is outstanding.
