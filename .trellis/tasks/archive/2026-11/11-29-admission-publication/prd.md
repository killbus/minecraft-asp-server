# Make native admission review and publication executable

Status: implementation and Linux/Windows validation complete. Parent: `11-29-deployment-operation-boundaries`.

## Goal and value

An operator can turn real isolated native evidence into an inspectable candidate
and publish exactly the reviewed admission through a safe offline transaction.

## Requirements

Own parent R1,R4,R8 and primary AC1,AC4. Preparation never grants admission.
Retain admission2 and all runtime gates. Reviewed reports must bind each claimed
platform's actual tested source to target descriptor/locks, with settings/entry
differences explicitly explained. Candidate/report/source bytes cannot be refreshed
after review to conceal drift. Publication requires the reviewed manifest digest,
proven stopped ownership and exact original admission/absence preservation.

## Acceptance

1. Prepare writes only a new private review bundle; active admission remains exact
   original bytes or absent. Output exposes coverage/digests without report contents.
2. A wrong reviewed digest, missing platform evidence, mismatched native-to-target
   sources, changed report/source/original record or live owner refuses publication.
3. Publish atomically installs exact candidate only after leases and rechecks;
   injected post-write failures restore exact old bytes or confirmed absence.
   Concurrent unrelated replacements are not deleted during rollback.
4. SOP exercises isolation, real evidence collection, inspection and explicit
   publication. Fixture-only evidence is never represented as native acceptance.
5. Successful publication starts no JVM; normal host-specific preflight remains
   required, and missing native evidence keeps production stopped.

## Exclusions and dependencies

No client automation, auto-approval, signing/reviewer identity platform, admission1
compatibility decoder or production acceptance execution. Implement after
offline-protection-packs finalizes source/report/local asset contracts. Existing
tested admission1 manual migration remains supported separately.
