# Historical layout5 admission observations

## 1. Scope / Trigger

Applies only to frozen layout5 verification in standalone `legacy_backup.py`.
Normal startup and layout6 capture have no admission or report workflow. These
rules validate existing archive contents without consulting any recorded host
path. Core must not import this historical parser or read retired profile reports.

## 2. Signatures

```text
python -B scripts/legacy_backup.py LAYOUT5_SNAPSHOT [--json]
admission-observation.json schema1
```

## 3. Contracts

Layout5 always includes provenance/admission-observation.json. Exact keys are
schema_version, platform, presence, evidence_mode, status, reasons, reports.
Platform is linux/windows, presence present/absent, mode schema2/raw-only/none.
Status is valid/absent/invalid/stale/platform-unadmitted. Reasons are sorted unique
stable codes, not raw exception text. Reports are sorted unique exact rows
{path,presence,payload,sha256,size}; missing rows have null payload/hash/size.

Preserve admission.json byte-for-byte only when present. Raw limit is 1 MiB.
Empty/malformed/duplicate-key/non-UTF8 bytes are invalid-json and raw-only;
unsupported schema is unsupported-schema and raw-only. Do not parse report paths
with regex from ambiguous raw bytes. For unambiguous schema2 enumerate every
evidence object with string path, even when other shape fields/categories fail.

Report payloads use their actual digest: evidence/<sha256>.<lowercase suffix>.
Expected digests stay in the original admission. Missing and empty differ; empty
is a present zero-byte payload. Retain 8 MiB/file and 64 MiB unique total limits.
Refuse unsafe recorded report paths and unsafe archive members, including links,
aliases and special files. Enforce payload limits while reading the archive.
Historical capture used safe ancestor checks and no-follow descriptor reads;
the standalone verifier never reopens a recorded source or report host path.
JSON parser recursion failures are invalid-json/raw-only within the raw byte limit.

Derive all applicable reasons with status precedence absent, invalid, stale,
platform-unadmitted, valid. Source hash mismatch and report digest mismatch are
stale; missing/empty reports are invalid; absent record is absent. Valid means
the recorded sources/reports/platform matched at observation, not restored-host
readiness. Pure verifier derives exact rows/status/reasons and payload membership
without consulting archived paths, current platform or environment values.

The standalone verifier derives observation state from captured bytes only.
Historical generation snapshots may contain absent, invalid, stale or
platform-unadmitted observations. No report publication, new observation or
live source recheck is performed. Never change a historical snapshot to satisfy
the current format, and never claim fresh runtime readiness from an archive.

## 4. Validation & Error Matrix

| Input | Result |
| --- | --- |
| Archived admission absent | Verify recorded absent state and exact membership |
| Safe malformed/unsupported raw | Verify captured raw, invalid/raw-only |
| Safe schema2 source/report hash mismatch | Verify expected and actual separately; stale |
| Missing versus empty report | Explicit missing versus present zero bytes; invalid |
| Other admitted platform | platform-unadmitted for recorded capture host |
| Dangerous recorded report path or unsafe archive member | Refuse verification |
| Archived missing report has a captured payload | Refuse contradictory observation |
| Forged status/omitted rows with recomputed hashes | Semantic verification refusal |

## 5. Good / Base / Bad Cases

- Base: existing layout5 snapshot without admission verifies as captured.
- Good: stale original digests and actual report bytes remain verifiable.
- Bad: omit an old observation to make layout5 resemble layout6.
- Bad: call verified archive a ready-to-run recovered deployment.

## 6. Tests Required

Absent/raw-only/schema2/unsupported/platform cases; expected versus actual digest;
empty/missing reports; raw/report limits and links/aliases; pure verifier
status/member tampering; invocation with only the standalone script and standard
library. New runtime tests assert retired files are never consulted.

## 7. Wrong vs Correct

Wrong: use current runtime code to reinterpret or regenerate historical evidence.
Correct: verify captured bytes under frozen layout5 rules and leave them unchanged.
