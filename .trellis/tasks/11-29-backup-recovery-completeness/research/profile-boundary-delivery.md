# Preceding profile boundary correction

Delivered separately on 2026-11-29 as commit
`940afd124825ee7e75f7efca40b48f50bb94eae7` on local main, GitHub main,
Azure main and the existing Linux deployment checkout.

Public profiles/ now tracks only README. The existing ordinary profile's 29 files
remain local and ignored; root baseline templates/locks remain public. Independent
review checked 13 ignore cases, exact removed-index membership and every preserved
profile hash. No scripts/tests depend on the deployed profile being shipped.

The stopped deployment update held deployment/root leases, saved a private verified
profile copy outside the repository, fast-forwarded source and restored the exact
profile. Native file hashes/metadata were unchanged for all1492 files. Settings,
catalog, identity and local probe hashes were unchanged. Final read-only checks:
26configurations UNCHANGED,9runtime artifacts OK, STOPPED. No apply, startup,
admission creation or current-layout backup was performed.

The operator-specific checkpoint location is retained in private local delivery
notes, not needed in public source. Other pending Windows/Create/test/task work was
preserved and excluded. The recovery completeness gaps discovered during that
audit are the subject of this planning task; the preceding commit does not close
them and does not authorize implementation before design approval.
