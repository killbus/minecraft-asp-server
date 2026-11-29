# Production operation-boundary delivery

Date: 2026-11-29. User requested production migration after reviewed Linux/Windows
validation. This records the concrete offline rollout, not gameplay acceptance.

## Source and configuration

Production `main` fast-forwarded from `e2c0cca` to pinned release `1b74e18` under
deployment then canonical-root leases. An independent fresh interpreter verified
49 operational files against the reviewed checkout fingerprint, 26 unchanged
configuration templates, nine runtime artifacts and stopped owner/child state.
The original 1,491 currently present instance files, 29 private profile files,
settings, catalog, identity and control remained unchanged, including metadata.

The existing Python 3.13.5 / PyYAML 6.0.3 environment is now selected through the
ignored `settings/python.path`. Actual shell resolution succeeds without virtual
environment activation. No dependency installation or native configuration write
was performed. The existing untracked private probe remains intact.

## Protection and pack migration

The previous full checkpoint was reverified against all 1,568 manifested files.
One earlier removal of a standalone archive and its directory timestamps was
identified before any migration effect. The narrowly reviewed exception preserves
all other exact comparisons and records the old checkpoint as a historical
superset; migration and rollback do not resurrect that archive.

A new private incremental checkpoint retains exact previous operational source,
profile/settings, pack, pointer absence, manifests and rollback instructions. It
references the verified full native checkpoint instead of duplicating that tree.
Operator-specific paths and private logs stay in ignored maintenance evidence.

The original resource-pack ZIP was published under its existing name in deployment
`public/packs/`; its bytes and old instance copy remain intact. Default and `trials`
policy slots are both null and remain byte-identical. Publication does not enable
the resource pack. Therefore selected-instance backup must record zero referenced
local assets; the unused ZIP is separately retained in the maintenance checkpoint.

The actual serving wrapper selected the external Python from the pointer and
served the exact ZIP over an owned ephemeral loopback listener. GET/HEAD passed;
five invalid listing/traversal/encoding routes returned 404. The helper exited.
This verifies local serving, not public tunnel connectivity or client gameplay.

## Final backup and audit

Both configured targets successfully created snapshot `20261129-111341-129298`
and independently passed the layout5 verifier. Selected native payload totals
1,209,065,968 bytes in 1,155 files. The two payload manifests match exactly:
`38f27003fd1cc24efeae024899f629c63268b9ba58f3c2961854ed49ddc6382d`.
Each snapshot records absent admission and zero referenced local pack assets.

Both configured instance namespaces were absent before the operation, so current
retention could not delete an older snapshot. Capacity checks included payload,
allocation/metadata and a 512 MiB reserve per actual filesystem. Final audit found
all 5,085 primary and 7,626 mirror historical entries retained with identical
mode, size, mtime and inode. Only the new instance namespace and its lock were
added. No historical cleanup or retention override was used.

The final audit again verified all current native/profile/input/control bytes and
metadata, both snapshot manifests, original/public/checkpoint pack agreement and
STOPPED with no child. Approximately 1.74 GiB remained on the root filesystem.
This was integrity and source-preservation verification, not a full restore drill.

Admission remains absent and production remains stopped. No admission was created
or published, no Minecraft process was launched, and no save conversion occurred.

## Evidence and closure

Independent final evidence review passed without unresolved findings. Eleven
private maintenance helpers, results and logs were retained in the incremental
recovery checkpoint with an exact-byte manifest and completion marker. A fresh
read confirmed the sealed manifest is valid JSON with SHA256
`64db6ebd35c680642e31ab4303185c26fa6eaae7b9aef6cff818078664f792ad`.

The spec review found no new product contract: this operation applies the already
approved backup, pack-publication and Python-selection contracts. The narrowly
pinned historical-checkpoint difference is specific to this deployment and is
recorded in the review and private rollback evidence. No core or spec change is
required. Public delivery records contain no private settings or secret values.
