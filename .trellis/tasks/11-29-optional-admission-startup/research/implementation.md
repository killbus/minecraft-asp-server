# Optional admission startup implementation

This is the user-requested lightweight correction to the startup/acceptance
dependency. No separate design project, strict mode or bypass switch was added.

Normal context selection, installed semantics, readiness and generation capture
no longer demand affirmative admission. Installed Paper/Geyser semantics select
the supported readiness adapter. CLI and scene preflight expose the captured
admission observation; missing evidence is reported as `absent` with
`record-absent`, and startup never creates an admission file.

Launch capture and layout5 verification preserve absent, safe invalid, stale and
other-platform observations without requiring `valid`. Bounded safe reads,
protected references, original-byte/presence rechecks and frozen generation
provenance remain in force. Explicit admission validation and reviewed publication
remain strict. Runtime bytes, native settings, save markers, Java, registration,
leases, process/listener ownership, readiness and backup checks remain required.

The optional native candidate harness now shares ordinary selection/semantics
without manufacturing an Admission object. Its independent isolation, native-test
authorization and pending gameplay evidence remain. The two Linux fixture issues
found during review were corrected by selecting an effective save for generation
capture and preparing native settings with the actual disposable peer ports.

Current operator guides and executable backend specifications document the new
ordering: prepare/adopt, automatic preflight/start, then optional manual acceptance.
Historical migration records and archive schemas remain unchanged. No native or
settings migration or `apply_config.py` run is necessary for this correction.

See [review.md](review.md) for independent review and platform verification.
Production rollout evidence is recorded separately after the stopped source-only
update and real read-only preflight. Passing disposable peers/preflight does not
claim gameplay acceptance or public endpoint reachability.
