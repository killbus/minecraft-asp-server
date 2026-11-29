# Linux nested review-bundle permissions

## Observed failure

The first complete Linux admission/context/native-harness group ran 66 tests in
73.359 seconds. Only `test_private_bundle_permissions_and_limits` failed: the
intermediate directory `sources/templates/plugins` was 0755 instead of 0700.
The other cases, including Linux owner/listener readiness and alias refusal,
passed. The serial runner stopped before the next group. Original evidence is
retained separately from corrected runs in the Linux validation logs.

The bundle root was already 0700, so this finding establishes a nested-directory
contract failure, not evidence of access or disclosure to another account.

## Root cause

Category E: an implicit assumption about `Path.mkdir(parents=True, mode=0o700)`.
That mode applies only to the final directory. Missing intermediate directories
use the process umask; protecting the immediate parent of each payload therefore
left some intermediate template directories at 0755. The existing POSIX assertion
detected the defect when the previously blocked Linux gate could finally run.
Windows uses ACLs and the POSIX mode assertion does not execute there.

## Correction and prevention

`admission._write_new` now discovers missing parent levels, creates them top-down
with 0700 and protects each before creating descendants or writing payload bytes.
It preserves exclusive file creation, 0600 files, flush/fsync and read-back checks.
Existing storage ancestors are not chmodded, and shared permission helpers were
not changed. This is scoped to the newly created private admission bundle.

The existing integration case now prepares under umask 0, restores that process
setting in `finally`, asserts every nested directory/file mode and checks that
the external parent mode remains unchanged. Independent review also checks the
Windows operator-only ACL path and affected prepare/publish/rollback behavior.

The executable contract and required tests are recorded in
`.trellis/spec/backend/admission-publication.md`. The repository has no generated
spec-template copy. Final Linux and affected Windows results belong in the
parent `linux-validation.md`; a code change alone does not close either gate.
