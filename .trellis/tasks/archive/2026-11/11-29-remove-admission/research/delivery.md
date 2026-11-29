# Delivery

Product commit: `77b9a267cb5023a874e91c69a74c77547d98d722`.
Fast-forwarded into the main workspace and pushed to origin/main. All 36
unrelated local modified/untracked files matched their saved SHA256 values
after integration; none were included in this task's commits.

## Production

Updated `/root/srv/minecraft-asp-server` from
`0b7a5d58f48f5d15b7b849ae3a5b5910f4255af8` to the product commit above.
The update rechecked STOPPED status and the absence of game/entry processes,
held deployment and instance leases, preserved old public sources, and used
fast-forward only. No game server was started or stopped.

Read-only results:

- `serverctl.py --check run main --world trials`: code 0,
  `preflight passed`, instance `main`; no admission output.
- Existing shared TCP scene command with `--dry-run`: passed; no admission
  prerequisite or status.
- Final status: STOPPED, no game child.
- World data, private profile, control directory, catalog, selected settings,
  Python pointer, published packs and private probe file matched before/after
  hashes and filesystem identity metadata. No configuration apply or migration
  was performed; no admission file was created.

Private recovery checkpoint:
`/root/srv/minecraft-asp-server-remove-admission-upgrade-20261129T145408.086784Z`.
Old-source archive SHA256:
`a42d63a496226da8ba9cb28e4d276503bddb679a24c8b202cec8db5d6103f85e`.
The local concise result is retained in
`.tmp/remove-admission-evidence/production-result.json`.

The existing `frpc-shared-tcp.sh up` command remains the operational entry.
Normal automatic preflight/readiness checks replace no user-maintained reports;
the report workflow has been removed altogether.

Existing production layout5 snapshot `backups/main/20261129-111341-129298`
also passed standalone read-only verification with the expected deployment and
instance identities: 1192 files verified, `offline-observed` provenance.
Historical copies were not migrated, pruned or rewritten.
