# frpc Scenes

Instance selection and stateless preflight extend this contract; see
[instance-lifecycle.md](instance-lifecycle.md). Scenes preflight the selected
instance before starting sidecars. Scene `down` requires no Python: when a live
non-deferred `server` tmux pane exists (`pane_dead != 1`), it sends `stop` +
Enter via `tmux send-keys` and polls `pane_dead == 1` in bounded 2s steps up to
`FRPC_STOP_TIMEOUT`, leaving the session intact (exit `1`) on timeout or error;
when `pane_dead == 1` already, it skips `send-keys` and kills the session.
Server-owning scenes require catalog2; missing/v1 refuses before sidecars.
Serverless/deferred composition and the --config scene syntax remain supported.
Server-owning catalog scenes reject custom --haproxy-config; generic custom
configuration semantics below do not bypass that preflight restriction.
Native entry generation affects only Paper/Geyser configuration; scene target
arguments and frpc/HAProxy/media relay inputs remain separately configured and
validated. Startup never applies or repairs native entry drift.
Selected settings contain ordinary values/resource_packs only; deployment backup policy
is shared through the catalog. Owned pack assets use deployment public/packs
and fixed /packs/; server/packs is not a shared publication store. Local asset
references and before-sidecar checks follow resource-pack-assets.md.
Interpreter resolution and literal propagation into each tmux pane follow
[python-entry-environment.md](python-entry-environment.md). Resolve before sidecar
effects; a pre-existing tmux server's ambient environment is not authority.

> Executable contract for the optional Linux frpc/tmux composition layer.

---

## Scenario: Declarative frpc process composition

### 1. Scope / Trigger

This spec applies when changing:

- `scripts/scenes/frpc.sh`
- `scripts/scenes/frpc-shared-tcp.sh`
- scene manifests, examples, or tests
- operator documentation for frpc/HAProxy/tmux composition

It is triggered because the scene adds a command signature, a file-format
contract, environment precedence, lifecycle ordering, and a secrets boundary.

The scene is optional. `start.*`, `backup.*`, and runtime verification must
never depend on it. Deleting the scene scripts must leave core Paper behavior
unchanged.

### 2. Signatures

Legacy mode:

```sh
scripts/scenes/frpc.sh up --config <dir|file> \
    [--config <dir|file>]... [--no-attach] [--defer-server] [--dry-run]
```

Manifest mode:

```sh
scripts/scenes/frpc.sh up --scene <file> \
    [--no-attach] [--defer-server] [--dry-run]
```

Shared-TCP composition:

```sh
scripts/scenes/frpc-shared-tcp.sh up --config <dir|file> ...
scripts/scenes/frpc-shared-tcp.sh up --scene <file> ...
scripts/scenes/frpc-shared-tcp.sh up --scene <file> --proxy-protocol
scripts/scenes/frpc-shared-tcp.sh up --scene <file> --packs 127.0.0.1:8000
```

`--config` and `--scene` are mutually exclusive in both scripts.

Both `up` verbs accept one optional `--instance ID`. The ID must match the
catalog grammar and is validated by scene preflight before any tmux or sidecar
effect. The selected instance owns exactly one native save, named by its
`server.properties` `level-name`; append `--instance ID` to the deferred
`scripts/start.sh` command, and absent selection uses the catalog default. The
shared wrapper forwards selection into its deferred frpc invocation too. A
plain `server = false` scene refuses instance selection unless deferred. The
retired `--world` option is refused with exit code 2. No scene file key or
environment world registry is added.

Other verbs remain unchanged:

```sh
scripts/scenes/frpc.sh down
scripts/scenes/frpc.sh status
scripts/scenes/frpc.sh attach
scripts/scenes/frpc-shared-tcp.sh reload
scripts/scenes/frpc-shared-tcp.sh down
scripts/scenes/frpc-shared-tcp.sh status
scripts/scenes/frpc-shared-tcp.sh attach
```

The read/stop verbs do not accept a scene file. A non-default scene session is
addressed with `FRPC_SESSION`.

`--proxy-protocol` also emits the default LAN Java frontend. It uses
`MUX_LAN_JAVA=0.0.0.0:25564` and adds:

```haproxy
frontend lan_java
    bind 0.0.0.0:25564
    default_backend java
```

The frontend accepts an ordinary LAN Java connection; the shared `java`
backend carries `send-proxy-v2`, so Paper still sees a PROXY v2 header. The
frontend is emitted only for the generated configuration. A hand-written
`--haproxy-config` owns the whole file and must add the frontend itself.

The committed config bundle fixes the backend side of that pair: Paper's
`proxies.proxy-protocol: true` and Geyser's
`advanced.java.use-haproxy-protocol: true`. `send-proxy-v2` is therefore
not optional in this deployment - a generated mux without
`--proxy-protocol` hands Paper a headerless connection it now refuses.
Changing one side means changing the bundle and the `up` line together.

#### Certificate expiry observation

`--tls-cert` is a consumed input, not something this scene provisions.
Renewal, download, token handling, and post-renew actions remain outside it.
The scene must still make the input's validity observable:

- `up` prints each certificate's subject, SANs, `notAfter`, and remaining
  days when `openssl` can parse it;
- `MUX_CERT_WARN_DAYS` (default 7) turns expiry inside that window into a
  warning;
- an expired, not-yet-valid, or near-expiry certificate does not block
  startup by default; only a missing PEM/key or an unusable configuration
  fails closed;
- `up` writes the resolved certificate paths to `MUX_CERT_STATE`
  (`.tmp/frpc-shared-tcp/certs`) after the mux is confirmed listening;
  `status` reads that inventory, and `down` removes it. A failed inventory
  write is a warning, not a reason to tear down a working mux;
- a hand-written `--haproxy-config` has no inventory; `status` prints the
  actual TLS bind but says expiry is untracked rather than re-parsing
  HAProxy quoting.

Replacing a PEM requires the existing `reload` verb to make HAProxy read it.
The scene does not watch files or reload on its own.

Generated configuration comments are data inside shell heredocs. In an
unquoted `<<EOF`, a leading `#` does not disable command substitution: backticks
around `crt` execute a command while generating the multi-certificate comment.
Use plain literal words there while retaining intentional variable expansion
for the bind and certificate arguments. Shell syntax checks alone do not detect
this runtime error.

#### Resource-pack route (opt-in, plaintext or TLS)

`--packs HOST:PORT` adds a destination for resource-pack downloads on the
entry port. Without `--tls-cert` it is plaintext on the shared port. The
contract:

- the route is one ACL on `mc_shared`,
  `acl is_packs payload(0,N) -m beg "GET <prefix>"`, plus
  `use_backend packs if is_packs` **before** the Geyser rule, because the same
  request also matches `is_http`;
- the backend is `mode tcp`, like every other backend in this file; HAProxy
  reads the bytes for the ACL and forwards the connection unchanged;
- with `--tls-cert` a ClientHello cannot be read as a payload match, so the
  same ACL and `use_backend` move to the TLS-terminating frontend
  (`tls_terminated`), ahead of `default_backend geyser_signaling`,
  and are dropped from `mc_shared`; the frontend is `mode tcp`, there is no
  `mode http` and no new frontend. That frontend keeps the content-wait pair
  (`tcp-request inspect-delay 3s` +
  `tcp-request content accept if is_http`) alongside its own `is_http`
  method ACL: in `mode tcp` the switching rules are evaluated at the accept
  event, so without the pair `payload()` reads an empty buffer and `is_packs`
  is never true. With the pair absent the failure is not cosmetic - every
  request silently lands on `default_backend geyser_signaling` and Geyser
  answers 404 `content-length: 0`;
- the frontend location of the rule is therefore the one variable: shared
  frontend without `--tls-cert`, terminating frontend with it. The backend,
  the ACL text and the prefix contract are unchanged;
- the `is_http` method list exists once in the generator
  (`_ph_http_methods`) and is referenced by both frontends that can see a
  request line; a second copy drifts silently, because a method missing from
  one list falls through to Geyser instead of the pack backend;
- `MUX_PACKS_PREFIX` (default `/packs/`) must be one literal path segment:
  leading and trailing `/`, only `A-Za-z0-9._~/-`, no `//`, no `..`, and not
  `/` alone;
- with the option absent, the generated file is byte-identical to the
  pre-option output, including ACL order;
- the match is offset 0 of a fresh connection. Keep-alive reuse, h2c, and a
  request that has sent fewer than `N` bytes when the 4-byte `is_http` accept
  fires fall through to Geyser. That limitation is documented, not fixed by
  restructuring the accept line;
- the backend sees the forwarded path unchanged, so the pack server must serve
  the deployment public/packs directory at fixed /packs/ (`scripts/serve_packs.py`).
  Owned MUX_PACKS_DIR is only an equality assertion of that root; a different
  directory refuses. Owned MUX_PACKS_PREFIX must equal /packs/. External --packs
  retains its independent backend/prefix contract.

### 3. Contracts

#### Manifest grammar

The manifest is INI-like text, not TOML/YAML/JSON/shell:

```ini
session = asp-frpc
server = false

[udp]
binary = /root/asp-frpcs/bin/frpc
config = /root/asp-frpcs/official-udp.toml
```

Top-level keys:

| Key | Required | Contract |
| --- | --- | --- |
| `session` | yes | tmux session name; letters, digits, `_`, `-` |
| `server` | yes | exactly `true` or `false` |

Section keys:

| Key | Required | Contract |
| --- | --- | --- |
| `binary` | yes once | executable path, relative path, or bare command |
| `config` | yes once | readable regular file |

Section names use letters, digits, `_`, `-`. One section is exactly one frpc
process, one configuration, and one tmux window named
`frpc-<section>`.

Several tunnels owned by one frpc process are several `[[proxies]]` in one
configuration and therefore one section. Different accounts, provider
addresses, or binaries are different sections.

#### Parsing and path rules

- The manifest is read, never sourced or evaluated.
- Blank lines and whole-line `#` comments are ignored.
- Inline comments are not interpreted; `#` is part of a value.
- Values are split from keys at the first `=`.
- Control characters in values are rejected because records are
  tab-delimited internally.
- Relative path values resolve against the scene file's directory.
- Absolute paths stay absolute.
- A bare `binary` is resolved on `PATH` at start time.
- A bare `config` is still a file next to the scene.
- `--dry-run` parses and resolves config paths but does not require a bare
  binary to be installed.

#### Environment precedence

| Variable | Contract |
| --- | --- |
| `FRPC_SESSION` | overrides scene `session`; also addresses down/status/attach |
| `FRPC` | single binary for legacy `--config` mode only |
| `FRPC_READY_TIMEOUT` | seconds all sidecars must stay alive |
| `FRPC_STOP_TIMEOUT` | seconds the server gets to stop |
| `FRPC_PANEL_LOCALE` | UTF-8 locale for tmux panes |

Manifest mode uses each section's `binary`, never the global `FRPC`.

#### Lifecycle

`server = true`:

1. Create the session with a `server` placeholder.
2. Start every sidecar window.
3. Require every sidecar to remain alive for `FRPC_READY_TIMEOUT`.
4. Start the server last with `bash scripts/start.sh`.

`server = false`:

1. Make the first sidecar the session's initial window.
2. Start the remaining sidecars.
3. Require every sidecar to remain alive.
4. Leave the session running with no server window and no deferred server
   placeholder.

`--defer-server` is an internal composition switch: it reserves the server
placeholder even when the manifest says `server = false`, and leaves server
preflight and launch ownership to the outer composer (`frpc-shared-tcp.sh`) so
`check_scene.py` runs once before sidecars rather than repeating inside the
deferred `frpc.sh` call.

`frpc-shared-tcp.sh` ordering is always:

```text
all frpc sidecars -> HAProxy binds -> optional owned packs bind -> server starts
```

#### Transport roles

- A TCP section points at the HAProxy mux, normally
  `127.0.0.1:25566`.
- The same TCP entry is both a Java entry and a NetherNet built-in-signalling
  entry when the mux forwards Java to Paper and HTTP/TLS to Geyser and Geyser
  runs `builtin` or `hybrid`.
- The UDP section is the NetherNet media plane to Geyser `19132`.
- Official frpc is the verified carrier for UDP PROXY protocol v2.
- Sakura/provider frpc remains appropriate for TCP entries that depend on
  provider `auto_https` and provider-issued certificates.

#### Secrets and repository boundary

- Real frpc configs, binaries, tokens, account identifiers, certificates,
  private keys, public addresses, and provider-bound names live outside the
  repository.
- `examples/scenes/` contains placeholders only and is not a deployment
  asset.
- `docs/SINGLE-WORLD-SOP.md` is the operator-facing source of truth. Task research is
  evidence, not normative documentation.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| missing `--config` and `--scene` | exit 2 |
| `--scene` and `--config` together | exit 2, mutually exclusive |
| duplicate scene path option | exit 2 |
| invalid `MUX_LAN_JAVA` in generated PROXY mode | exit 2 |
| `MUX_LAN_JAVA` collides with another bind | exit 2 |
| `--packs` endpoint is not `HOST:PORT` | exit 2 |
| `--packs` port collides with any mux bind | exit 2 |
| `MUX_PACKS_PREFIX` is not a literal `/segment/` path | exit 2 |
| `--packs` with a hand-written `--haproxy-config` | exit 2 |
| nothing listens on the `--packs` backend | warning; start continues |
| non-numeric `MUX_CERT_WARN_DAYS` | exit 2 |
| missing/unreadable scene file | exit 2 |
| missing `session` or `server` | exit 2 |
| invalid `server` value | exit 2 |
| invalid session/section name | exit 2 |
| duplicate section/key | exit 2 |
| unknown top-level/section key | exit 2 |
| malformed line or empty key/value | exit 2 |
| control character in value | exit 2 |
| missing/unreadable config | exit 2 before tmux |
| missing/non-executable binary | exit 2 before tmux |
| no sections | exit 2 |
| sidecar exits during readiness | exit 1; session retained for inspection; server not started |
| shared wrapper receives parser exit 2 | must preserve exit 2, not collapse to 1 |
| shared wrapper has an existing session/mux conflict | exit 3 |

### 5. Good/Base/Bad Cases

Good:

```ini
session = asp-frpc-shared
server = true

[entry_account_a]
binary = /root/asp-frpcs/bin/provider-frpc
config = /root/asp-frpcs/entry-a.toml

[entry_account_b]
binary = /root/asp-frpcs/bin/provider-frpc
config = /root/asp-frpcs/entry-b.toml

[udp]
binary = /root/asp-frpcs/bin/frpc
config = /root/asp-frpcs/official-udp.toml
```

Base:

```ini
session = asp-frpc
server = false

[udp]
binary = frpc
config = udp.toml
```

Bad:

```ini
session = asp-frpc
server = false

[udp]
binary = frpc
binary = /other/frpc
config = udp.toml
```

### 6. Tests Required

`tests/test_frpc_scene_manifest.py` must assert:

- per-section binary/config selection;
- scene-relative path resolution from different caller directories;
- bare binary and bare config behavior;
- server-less lifecycle and no deferred placeholder;
- server-last ordering;
- dead sidecar prevents server start;
- duplicate/unknown/malformed keys and sections;
- CRLF and control-character handling;
- missing binary/config rejection before tmux;
- `FRPC_SESSION` precedence;
- down without a server window kills the session without `send-keys`;
- legacy `--config` output remains unchanged.

`tests/test_frpc_shared_tcp_scene.py` must assert:

- `--scene`/`--config` mutual exclusion;
- multiple sidecars start before the mux and server;
- a manifest parser error keeps exit 2 through the wrapper.
- `--proxy-protocol` adds the LAN frontend by default, and its traffic
  reaches the `send-proxy-v2` backend;
- `MUX_LAN_JAVA` can override the bind and is rejected when malformed or
  when it collides with another endpoint;
- a hand-written config keeps ownership of its whole file.
- a parseable certificate reports subject and expiry; one inside
  `MUX_CERT_WARN_DAYS` warns without preventing `--dry-run` or startup;
- two certificate inputs preserve both `crt` bind arguments and `strict-sni`
  without executing a `crt` command or emitting a command-not-found diagnostic;
- `status` reads `MUX_CERT_STATE` and reports the inventory written by
  `up`; malformed `MUX_CERT_WARN_DAYS` is rejected.

`tests/test_probe_public_udp.py` must assert PROXY v2 parsing, including that
`LOCAL` ignores populated address fields. The probe is diagnostic only and
must not become a runtime dependency.

### 7. Wrong vs Correct

#### Wrong: infer record shape from whether a tab appears

```sh
# A legal legacy path containing a tab would be misread as a binary field.
if [ "${rest#*"$TAB"}" != "$rest" ]; then
    binary=...
fi
```

#### Correct: make the mode explicit

```sh
if [ "${_records_have_binary:-0}" -eq 1 ]; then
    _line_binary=${_dr_rest%%"$TAB"*}
    _line_config=${_dr_rest#*"$TAB"}
else
    _line_binary=
    _line_config=$_dr_rest
fi
```

#### Wrong: use one frpc binary for every selected config

```sh
FRPC=/path/to/provider-frpc frpc.sh up --config ~/asp-frpcs
```

#### Correct: declare the process owner explicitly

```ini
[entry]
binary = /root/asp-frpcs/bin/provider-frpc
config = /root/asp-frpcs/entry.toml

[udp]
binary = /root/asp-frpcs/bin/frpc
config = /root/asp-frpcs/official-udp.toml
```
