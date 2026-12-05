# Public Baseline Bundles

`baselines/<profile-id>/` holds Git-tracked, immutable reference bundles. Each
directory is a complete 4-piece profile bundle:

```text
baselines/<profile-id>/
  profile.json
  runtime.lock.json
  config.lock.json
  config/
```

These directories are reference templates only; the lifecycle controller never
mounts or mutates them directly. To provision a deployment-local profile:

```sh
cp -r baselines/paper-26-2-b135 profiles/paper-26-2-b135
```

See [profiles/README.md](../profiles/README.md) for how operational profiles,
host settings, and instance directories fit together.

To add or upgrade a plugin in a public baseline, follow the
[Plugin Integration spec](../.trellis/spec/backend/plugin-integration.md).
It covers artifact/config ownership, permissions, command filtering and
validation. Existing local profiles require an explicit reviewed update;
pulling a baseline change does not update running deployments.
