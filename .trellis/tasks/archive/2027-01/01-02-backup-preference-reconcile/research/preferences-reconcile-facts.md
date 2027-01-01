# Duplicacy preferences, initialization, and stale-entry facts

Verified empirically against local `duplicacy 3.2.4 (BB214B)` on Windows on
2027-01-01/02, plus a read-only inspection of the production deployment state.

## 1. No native storage-removal command

- `duplicacy remove` is not a command (`Invalid command: remove`). The command
  list is `init`, `backup`, `restore`, `list`, `check`, `cat`, `diff`,
  `history`, `prune`, `password`, `add`, `set`, `copy`, `info`, `benchmark`.
- A repository's storages are bound only by entries in `.duplicacy/preferences`
  (a JSON array of `{name, id, repository, storage, encrypted, ...}`).
- Removing a storage from a repository means removing its preferences entry
  (or the whole preferences file for single-storage workspaces). Storage data
  (`config`, `chunks/`, `snapshots/`) is never touched by Duplicacy and has no
  delete command.

## 2. Stale preference entries are inert for explicit-storage commands

- With `mirror_3` in preferences pointing at a deleted local directory,
  `duplicacy backup -storage default`, `duplicacy prune -id main -storage
  default`, and `duplicacy copy -from default -to mirror_1` all succeeded.
- With `mirror_2` pointing at an unreachable remote URL
  (`sftp://127.0.0.1:1/nope`), the same three commands still succeeded. Duplicacy
  only instantiates the storage named by the command.
- `duplicacy add` accepts a storage URL that is already configured under a
  different name (no duplicate-URL rejection), and accepts an already-initialized
  compatible storage (`already been initialized`, exit `0`).

## 3. `duplicacy info` behavior (read-only probe)

- Uninitialized/empty local directory: prints `The storage has not been
  initialized` on stdout, exit `0`.
- Encrypted initialized storage: prints `The storage is encrypted with a
  password`, exit `0` (both with and without `DUPLICACY_PASSWORD` set; no `-e`
  flag used).
- Unencrypted initialized storage: prints `Compression level: ...`,
  `Chunk seed: ...`, exit `0`.
- Uninitialized storage with `DUPLICACY_PASSWORD` set still prints `The storage
  has not been initialized`, exit `0`.
- A `duplicacy info` probe against a remote URL uses the same credentials
  environment as `backup` (the tooling already injects `DUPLICACY_PASSWORD` and
  `DUPLICACY_MIRROR_<i>_PASSWORD`).

## 4. Failed/stale initialization edge cases

- A failed `duplicacy init` (path under a regular file, `-e` with a password
  shorter than 8 characters, unreachable SFTP URL) exits `100` and leaves **no**
  preferences file behind.
- `duplicacy init` on an already-initialized storage prints `The storage '...'
  has already been initialized`, prints its config summary, and exits `0`.
- Unencrypted `-zstd` storage `config` bytes are deterministic across repeated
  inits (identical SHA-256; local and production mirror config hash
  `d96eecd0e94d6aa63ac99892d706e5c8e4fcc27dc15c4bfe42afaf8f15753668`).
  Encrypted storage `config` bytes differ on every `init -e` (fresh random
  keys), so re-initializing an encrypted storage over existing chunks makes old
  data unreadable.

## 5. Reproduction of the production failure

With preferences matching the primary path but the storage directory wiped:

```
$ duplicacy backup -storage default -t manual -zstd
Repository set to ...
Storage set to ...
The storage has not been initialized
RC=100
```

The message is printed on stdout (stderr empty), so `_run` raises
`VerificationError` carrying that stdout text. `create_snapshot` records it as
a primary failure with empty `paths`, and `backup_instance.py` prints
`[backup] ERROR: ...` plus `[backup] []`.

Production state inspected read-only on 2027-01-01: catalog targets were
`[/root/srv/minecraft-asp-server/backups/duplicacy,
/mnt/HD2/Documents/minecraft-asp-server/backups/duplicacy]`; the primary
directory had been recreated empty (no `config`), while per-instance
preferences (`main`, `mc263`, `trials`) still had a matching `default` entry
and the HD2 `mirror_1` storage was intact (main r15, mc263 r19, trials r20).
Because `_ensure_primary_storage` only runs `duplicacy init` when no matching
preference exists, the empty primary failed exactly as reproduced above.

## 6. Mirror-to-primary recovery probe (validated locally)

Wiping a primary, re-running `duplicacy init -zstd` against the same path,
re-adding the existing mirror with `add -copy default -bit-identical`, copying
history back with `duplicacy copy -from mirror_1 -to default -id main`, then
backing up and copying to the mirror reproduced primary and mirror revision
sets `1, 2, 3` with both `duplicacy check -chunks` passing. This is operator
recovery guidance, not automated behavior in this task.
