# Reviewed admission publication

## 1. Scope / Trigger

Applies to preparing a private review bundle and publishing reviewed admission2
for one stopped registered instance. Preparation, archive verification and helper
tests do not establish native acceptance or replace real client evidence.
This optional record workflow is not a prerequisite for normal startup; its
explicit validator/publication still requires exact reviewed evidence.

## 2. Signatures

```text
admission.py prepare INSTANCE --review-input FILE --output NEW_BUNDLE
admission.py publish INSTANCE --bundle BUNDLE --reviewed-sha256 DIGEST
```

## 3. Contracts

Review input schema1 has exact keys schema_version,instance_id,evidence,platforms,
reviewer_statement. Evidence maps exactly the ten acceptance evidence categories to
target repository-relative {path,sha256}. Platforms is a nonempty sorted unique
array of {platform,observation,reports}; observation and each category's original
report are {path,sha256} using literal absolute local paths. Reviewed original
bytes must match report copies staged beforehand under ignored target evidence.
The nonblank reviewer statement is bounded to 16 KiB and explains gameplay
coverage and native/target settings and entry differences. It is a human assertion,
not a signature or a machine-evaluated test result.

Native harness observations must have schema_version=1, actual platform from the
collecting process, production_admission=false, successful observation state and
a final candidate. Each claimed platform matches that actual platform and its
descriptor/runtime-lock/config-lock digests match the target. Pending manual
checks remain pending; never convert a harness run into an all-pass certificate.
Current preparation/publication platform must be among the tested platforms.
The final candidate must have a RUNNING observation for the same deployment,
instance and generation. The last observation must be RUNNING or STOPPED without
last_failure and retain that same identity. An observation_failed=false flag only
proves observation persistence; it does not establish successful local readiness.

Prepare creates a new private bundle outside active source/data/control/backup/
public trees. Preserve exact catalog/settings/descriptor/locks/templates, staged
reports, reviewed imports, candidate and original admission bytes or absence.
Root-adapter descriptors use canonical synthesized bytes. No overwrite, unsafe
source read, implicit report discovery or source hash refresh after review.
Observations are at most 8 MiB each; retained imports/reports share a deduplicated
64 MiB budget. Preserve ordinary admission report and raw-record bounds.
Bound target source files to 16 MiB each and 64 MiB total, with at most 4096 bundle
payloads; candidate/review-input/original admission each remain at most 1 MiB.
Protect every created directory inside the bundle before writing its payloads:
POSIX directories are 0700 and files 0600; Windows uses operator-only ACLs.
Path.mkdir(parents=True, mode=0o700) applies that mode only to the final directory,
so it does not establish privacy for intermediate source/template directories.
Create/protect each missing level inside the exclusively created private bundle;
do not alter permissions of pre-existing storage ancestors outside that boundary.

Manifest schema1 has exact keys schema_version,deployment_id,instance_id,binding,
original_admission,candidate,review_input,sources,reports,imports,files. Binding
fixes path_flavor,repository,catalog,profile_dir,settings,data_dir,control_dir,
admission. Original admission is {presence,payload}. Sources map logical names
to {path,payload}; only the synthesized descriptor has null path. Reports/imports
map source paths to payload names. Files is the exact sorted relative payload
map of {sha256,size}; safe aliases and unmanifested members refuse. The reviewed
SHA256 hashes exact manifest bytes and therefore binds all payload membership.

Publish checks that exact digest, acquires deployment then selected-root leases,
proves registration and owner/child exit, and rechecks target sources/reports and
original record presence/bytes. Retained reviewed imports are authoritative;
their original native host/scratch paths need not survive preparation. Existing
target reports must survive unchanged: publication installs admission.json only.

Durably replace exact candidate bytes, validate the acceptance record on the current
platform and recheck sources. On failure restore original bytes or prior absence
only if the active record is still this transaction's candidate. Never erase an
unrelated concurrent replacement. Retain the bundle as the private checkpoint;
publication does not add unmanifested members. It starts no Java process.
Candidate replacement and restoration of original bytes share the platform
durability primitive: Windows uses instance_process_windows.durable_replace
(MoveFileExW REPLACE_EXISTING | WRITE_THROUGH); POSIX uses os.replace followed
by parent-directory fsync. Ordinary Windows os.replace alone does not satisfy
this publication contract.
Windows replacement retries only errors 5/32 for at most one second, since an
ordinary reader can temporarily deny replacement. Reuse the same staged bytes
and flags throughout; never regenerate input, fall back to copying, or suppress
persistent denial. Other errors propagate immediately.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Missing actual native platform/version or source mismatch | Refuse preparation |
| Staged report differs from reviewed original | Refuse preparation |
| Wrong reviewed digest or extra bundle member | Refuse publication |
| Source/report/original record drifts, including absent becoming present | Refuse publication |
| Live owner, unproven child exit or invalid registration | Refuse publication |
| Post-replacement validation fails | Compare and restore original bytes/absence |
| Unrelated active record replaces candidate during failure | Preserve foreign record and report refusal |
| Native source host disappears after preparation | Retained imports permit publication if target still matches |

## 5. Good / Base / Bad Cases

- Base: stage reviewed reports, prepare, inspect exact bundle, explicitly publish
  its manifest digest, then run ordinary host preflight.
- Good: Linux and Windows claims each retain a platform-labelled observation and
  corresponding reviewed reports, with target entry differences explained.
- Bad: hash today's target locks and claim those exact bytes were tested earlier.
- Bad: replace a stale admission automatically after installation or backup.

## 6. Tests Required

Exact schemas and report categories; actual platform/source correspondence;
bounded safe reads; preparation without active mutation; staged/original equality;
bundle membership and reviewed hash; source/report/old-record negative drift;
busy owner/registration; pre/post-write failures; exact absent/present rollback;
unrelated concurrent replacement; source host loss; native harness and historical
admission1 migration recipe regressions. Synthetic fixtures grant no admission.
Exercise the actual platform replacement primitive for both candidate and original
bytes, and inject write failures at that primitive rather than a bypassed helper.
Assert every nested bundle directory and file remains private under a permissive
POSIX umask, and preparation leaves the external output parent permissions intact.

## 7. Wrong vs Correct

Wrong: publish reports and admission piecemeal after recomputing current hashes.
Correct: stage reports first, retain an exact reviewed bundle and install only
its candidate after all target preconditions are rechecked under existing leases.
