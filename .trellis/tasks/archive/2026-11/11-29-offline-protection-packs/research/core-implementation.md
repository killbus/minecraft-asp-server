# Layout5 core implementation

Date: 2026-11-29. Worktree: `.tmp/deployment-operation-boundaries`.
Scope: offline admission observations, layout5/recovery2 integration and selected
asset restoration evidence. No production action or native gameplay acceptance.

## Implemented boundaries

- `admission_observation.py` is separate from affirmative runtime Admission. Pure
  derivation records raw presence, schema2/raw-only/none interpretation, status,
  reasons and exact report rows. The live adapter checks bounded regular files,
  negative observations, aliases, unsafe references and source changes. Present
  empty reports retain actual empty bytes; unsupported/ambiguous raw records never
  trigger guessed reference discovery. Incremental report accounting caps retained
  unique bytes and deduplicates shared payload storage.
- `instance_backup.py` captures observation1 and pack inventory1, optional raw
  admission, exact descriptor/source/report bytes and recovery2. Offline capture
  retains installed-lock validation; generation capture and verification explicitly
  require valid admission observation in addition to unchanged runtime gates.
- Pack ZIPs remain outside `CapturedProvenance.files`; the frozen PackInventory
  carries immutable path/identity/hash/size metadata. Snapshot copying and archive
  verification stream payloads through `resource_pack_assets`. Native fallback
  compares only the parsed URL/hash pair, retaining ordinary properties parsing.
- Native data copying now uses checked opened descriptors and streaming hashes,
  preventing post-enumeration replacements from becoming unchecked reads. Exact
  before/after source bytes, tree membership and publication-last COMPLETE remain.
- Layout5 has required assets/packs envelope. Core refuses historical versions
  and current retention/freshness ignores layout4. Frozen standalone history is a
  separate agent's ownership and imports no current validators.
- Pure recovery2 validates recorded pack_root, exact reference metadata, selected
  inputs, observation claims, local payload mapping and external slot inventory.
  Archive CLI reports admission state and counts without raw URLs/settings/argv.
  Archived admission/report reads are bounded before decoding.

## Validation

- New admission-observation suite: 8 tests passed on Windows.
- New layout5 integration suite: 7 tests passed. Includes selected default/inactive
  local packs, shared references, external references, exclusion of other-instance
  and unreferenced assets, actual disposable source deletion and exact original
  filename reconstruction, absent/raw-invalid admission, native empty SHA1 and
  unrelated properties changes, pinned-asset replacement refusal and surplus blobs.
- Focused rerun: 17 tests passed (observation8 + layout5 integration7 + current-only
  history and streamed-copy-corruption regressions2), 131.817 seconds.
- Existing backup/recovery combined run: 48 tests, one obsolete copyfile mock
  failed after streaming conversion; corrected to inject corrupt actual stream
  bytes and passed in the 17-test rerun. Remaining 47 passed, one platform skip.
- Existing stopped-B live-owner test passed in isolation in 29.116 seconds. Its
  fixture child previously self-exited at 30 seconds, causing a full-suite flake.
  Parent authorized a test-only optional bounded lifetime: only that expensive
  test uses 180 seconds, defaults and explicit graceful stop remain unchanged.
- Ten changed Python files parsed with AST; `git diff --check` passed.
- Final combined Windows regression ran 95 tests in 424.809 seconds, one platform
  skip. Its only error was an obsolete private-function mock in the CLI
  post-verification race test after bounded reads moved to `_read_provenance`.
  Updated that test to mutate the new read boundary; isolated rerun passed
  (1 test, 0.237 seconds). All other cases passed in the combined run.
- Correctly targeted extended-lifetime stopped-B test passed separately after
  the final fixture edit (1 test, 20.187 seconds). Final `git diff --check` passed.

## Coordination and remaining checks

Pack agent owns resource_pack_assets, host_settings, publication, HTTP and scene
integration. History agent owns standalone layout4. Parent owns specs/docs, Linux
and integration evidence. Independent check agent has the core handoff and may
fix remaining issues. No automatic restore, admission creation, runtime bypass,
pack downloads or runtime binary embedding was introduced.
