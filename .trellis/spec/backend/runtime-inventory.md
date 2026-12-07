# Runtime Inventory

See [instance-lifecycle.md](instance-lifecycle.md) for registered instance roots.
Actual installation takes the canonical offline root lease; dry-run and
verification remain read-only and may check generic artifact roots. Every
mutating root must match a catalog2 declaration, marked or unmarked, and use
its declared lock. Missing/v1 catalogs and nested/undeclared roots refuse before
download/write. Offline preparation may precede installed runtime; startup
retains automatic validation and snapshots require installed artifact integrity. See the lifecycle spec for
held lease and launch-evidence requirements.

> Executable contract for `runtime.lock.json` and the two commands that read it.

For plugin additions/upgrades, start with [plugin-integration.md](plugin-integration.md)
for the complete baseline/config/permission change boundary and validation.

---

## Scenario: Installing and checking the server runtime

### 1. Scope / Trigger

Applies when changing:

- `baselines/<profile-id>/runtime.lock.json`
- `scripts/verify_runtime.py`
- `scripts/install_runtime.py`
- tests that exercise either command

The lock describes files under an instance directory (e.g. `instances/<id>/`),
which is gitignored. Git delivers the baseline declaration under `baselines/`,
never the binaries. Both `verify_runtime.py` and `install_runtime.py` require
explicit `--lock` and `--server-dir` arguments (missing flags exit `2` with
`ERROR:` on stderr).

### 2. Contracts

- The lock is the single source of truth. A file is "installed" only when its
  SHA-256 equals the recorded value.
- `verify_runtime.py` is read-only. It never downloads, adopts a hash, rewrites
  the lock, or starts the server.
- `install_runtime.py` is the only writer. It creates only the parents of a
  declared path, writes a sibling `.part` file, verifies the digest, and
  renames with `os.replace`. It never modifies save state except explicitly
  declared datapack archives; configuration and plugin data remain untouched.
- Both commands share one lock grammar and one path-safety rule: the installer
  imports `read_lock`, `safe_path`, and `fingerprint` from the verifier rather
  than re-implementing them.
- `download_url`, when present, is a build-specific artifact for the locked
  version. `latest` and `lastStableBuild` are forbidden: they cannot reproduce
  a hash.
- HTTP requests carry a descriptive User-Agent with the repository URL.
  PaperMC answers 403 to a generic or contact-less agent, and that failure
  looks like a broken URL otherwise.
- A present file that differs is `DRIFT` and is not replaced without
  `--replace`. A URL that serves different bytes is a failure, never a reason
  to rewrite the lock.

### 3. Status Vocabulary

Installer (`install_runtime.py`):

| Status | Meaning |
| --- | --- |
| `OK` | present and matching |
| `INSTALL` | missing, downloaded, verified, renamed |
| `DRIFT` | present with different bytes |
| `MANUAL` | missing and no `download_url`; `source` is printed |
| `FAIL` | download or write failed; no destination file remains |

Exit codes: 0 = no unresolved artifact, 1 = any `DRIFT`/`MANUAL`/`FAIL` (and,
under `--dry-run`, `INSTALL`), 2 = invalid lock, unsafe path, or bad arguments.

Verifier (`verify_runtime.py`) has a different vocabulary:

| Status | Meaning |
| --- | --- |
| `OK` | declared file present and matching |
| `MISSING` | declared file absent |
| `MODIFIED` | declared file has different bytes |
| `UNMANAGED` | scanned artifact absent from the lock |

Verifier exit codes: 0 = every artifact matches with no extras, 1 = inventory
drift, 2 = invalid input or an incomplete check (`ERROR:` on stderr). It scans
root JARs, direct `plugins/*.jar` and declared datapack directories, not plugin
data. A matching inventory does not prove plugin enablement or gameplay
compatibility. Startup invokes runtime validation automatically; the standalone
command remains read-only.

Datapack scope follows the save. `datapack_directories` both declares where
locked `.zip` artifacts may live and is scanned for undeclared entries. An
operator-authored unpacked datapack inside a save
(`<save>/datapacks/<name>/pack.mcmeta`) is world content, not a managed
artifact: a bundle for that save must declare `datapack_directories: []` and no
datapack artifact, or verification reports the directory as `UNMANAGED` and
startup refuses. A locked datapack stays scoped to its declared directory and is
only installed into the save that directory names.

### 4. Forbidden Patterns

- Writing to the URL's basename instead of the lock `path`; upstream names
  differ for several plugins.
- Falling back to a "latest" endpoint when a pinned build disappears. A 404 is
  the truthful result; substitute nothing.
- Rewriting a lock hash so a convenient download passes.
- Creating `plugins/<name>/` data directories, editing configuration, or
  changing saves outside the declared datapack archive paths.

The native single-world runtime declares `paper-server.jar` and independent
plugins only. ASP, Multiverse, Multiverse-Inventories, PackManagerPro and
lifecycle/statistics-sidebar integrations are excluded. The default-world
datapack path does not imply installation into another selected save.
