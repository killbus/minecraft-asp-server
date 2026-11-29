# Optional admission startup delivery

Date: 2026-11-29. Product commit: `0b7a5d58f48f5d15b7b849ae3a5b5910f4255af8`.
The implementation worktree was fast-forwarded into the primary checkout's
`main` and pushed to `origin/main`. Existing unrelated edits were preserved and
their recorded hashes checked after integration.

## Validation

Independent full-scope review: PASS. Linux affected-suite coverage comprises
309 passing tests and one expected Windows-CMD skip across 18 modules. The initial
run found two fixture problems; both were fixed without product changes, and the
two affected modules then passed all 42 tests in 89.950 seconds. Windows coverage
comprises 39 distinct passing tests across optional startup, readiness and context
modules, with no skips. All 156 exported public source hashes matched the final
checkout. Python syntax and staged whitespace checks passed; task text was
normalized to LF before committing.

## Stopped production update

The production checkout was fast-forwarded from `1b74e18` to `0b7a5d5` while
holding the deployment and canonical instance leases. Before the update, the
operation checked the registered instance identity, stopped owner state, absent
admission, clean tracked source and absence of Java/frpc/HAProxy processes.

The old complete public source and protected-input inventory were retained in
the private checkpoint
`/root/srv/minecraft-asp-server-optional-admission-upgrade-20261129T135001.207454Z`.
The source archive SHA256 is
`6a9a7d18797ece049d02a1c115aae7f029c897bfd370a5e8e1404909e04bd4fc`.
Existing full native recovery checkpoints and historical backups were preserved.

The real `serverctl.py --check run main --world trials` returned code 0,
`preflight passed`, `admission_status: absent`, and
`admission_reasons: [record-absent]`. The existing shared-TCP scene invocation,
including proxy protocol, both TLS certificates, strict SNI, pack serving and
the `trials` save, also passed `--dry-run` with absent optional evidence.
The persisted Python selection worked without virtual environment activation.

Before/after checks found no change in instance data, private profile, control
state, settings, catalog, interpreter pointer, public packs or the pre-existing
untracked probe. The instance remained STOPPED with no child or entry process.
No admission was generated, no settings/native migration or apply was performed,
and the existing disabled pack-selection policy stayed intact. Java's version
probe was executed by ordinary preflight; no game server was launched.

These results establish automatic preflight and dry-run delivery, not native
gameplay acceptance or public endpoint reachability. Manual evidence remains an
optional later operation and the ordinary startup command is unchanged.
