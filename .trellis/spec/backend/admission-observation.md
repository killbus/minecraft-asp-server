# Admission observations in offline protection

## 1. Scope / Trigger

Applies to current snapshot capture, provenance verification, negative source
observations and recovery, including launch-time generation capture. Admission
is optional acceptance evidence, not a startup capability. An observation never
proves gameplay; normal startup still enforces automated runtime and safety checks.

## 2. Signatures

```text
serverctl.py backup INSTANCE
verify_backup.py SNAPSHOT [--json]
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
Refuse recognized unsafe/protected paths, aliases, conflicting same-path digests,
links/junctions/hardlinks, special/unreadable files or limits. Confirm missing only
after safe ancestor inspection, never by catching arbitrary read errors.
Open with available no-follow/nonblocking flags, then compare descriptor identity
before reading. A path check followed by ordinary open can follow a replacement
symlink or block on a newly substituted FIFO. Reject either without consuming bytes.
JSON parser recursion failures are invalid-json/raw-only within the raw byte limit.

Derive all applicable reasons with status precedence absent, invalid, stale,
platform-unadmitted, valid. Source hash mismatch and report digest mismatch are
stale; missing/empty reports are invalid; absent record is absent. Valid means
the recorded sources/reports/platform matched at observation, not restored-host
readiness. Pure verifier derives exact rows/status/reasons and payload membership
without consulting archived paths, current platform or environment values.

Offline backup still requires valid declared catalog/profile/settings/locks/
templates, installed-runtime byte integrity, registration, canonical held leases
and proven stopped selected instance. No Java execution/secret resolution is added.
Fresh publication rechecks negative states as well as bytes. Generation snapshots
require a safe launch observation and retain its frozen exact bytes, including
absent, invalid, stale or platform-unadmitted evidence.

## 4. Validation & Error Matrix

| Input | Result |
| --- | --- |
| Admission absent | Record absent; normal startup remains available after automatic checks |
| Safe malformed/unsupported raw | Preserve exact raw, invalid/raw-only |
| Safe schema2 source/report hash mismatch | Preserve expected and actual separately; stale |
| Missing versus empty report | Explicit missing versus present zero bytes; invalid |
| Other admitted platform | platform-unadmitted for recorded capture host |
| Dangerous known path or unreadable file | Refuse backup, never silently omit |
| Missing report appears before publication | Drift refusal |
| Forged status/omitted rows with recomputed hashes | Semantic verification refusal |

## 5. Good / Base / Bad Cases

- Base: stopped valid-source instance without admission can protect its data.
- Good: stale original digests and actual safe report bytes survive exact restore.
- Bad: catch runtime validation failure and fabricate empty admission evidence.
- Bad: call verified archive a ready-to-run recovered deployment.

## 6. Tests Required

Absent/raw-only/schema2/unsupported/platform cases; expected versus actual digest;
empty/missing/appearing reports; raw/report limits and links/aliases; pure verifier
status/member tampering; source-loss reconstruction preserving absence/invalidity;
normal no-admission startup and owner-frozen generation/tooling behavior.

## 7. Wrong vs Correct

Wrong: rename a dangerous or inaccessible report to missing evidence.
Correct: refuse unsafe reads; represent only a positively observed absent path
as missing, then recheck it before snapshot completion.
