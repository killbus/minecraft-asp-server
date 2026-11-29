# Automated regression verification

No manual acceptance workflow, admission report or production game launch is
required by this task. These are developer regression checks of the change.

## Windows

- Core: 141 distinct cases, 137 passed and 4 platform skips. The initial 45-case
  run and 94-case integration run passed; three strengthened followup cases
  passed (one repeats an existing case). See implementation.md for modules.
- Historical verifier: initial 47 cases passed with one platform skip. The final
  layout5 module, including bounded reads and native-file directory rejection,
  passed all 9 cases. See history.md for frozen source hashes.

## Linux

Debian Python 3.13.2, PyYAML 6.0.3; isolated source at
`/home/ying/minecraft-remove-admission-validation-20261129/repo`.

- Affected suite: 400 cases, 398 passed and 2 platform skips, 191.255 seconds.
  Coverage includes ignored retired files, generic safe reads, context/profile,
  readiness, backups, layout6 protection, backup policy, isolated runtime,
  lifecycle/switch, entrypoints, Bash scenes, recovery/tooling, historical
  formats, resource assets and configuration projection.
- Final historical correction: 48 cases, 47 passed and one platform skip,
  6.741 seconds. This reran all three historical modules after applying the
  final bounded-read change. A later runtime-test comment change was included
  in the final manifest and required no behavioral rerun.
- All exported source hashes matched before and after both runs. Original
  171-file bundle SHA256:
  `7e1250136c8afda21f23ee5f1b84c17de56f56a5045c793aa6b915ff7d4f8616`.
  Final patch manifest covers only the historical script/test and that comment.
- Logs and exact final manifest are retained locally under
  `.tmp/remove-admission-evidence/`; remote result JSON confirms success and
  `sources_unchanged: true` for both runs.

## Review

Independent full-scope review passed after two frozen-history fixes. No
unresolved findings. Changed/new Python syntax and import checks passed;
the standalone history verifier imports only the standard library. The
repository does not configure a separate linter or type checker.

Production source delivery and read-only preflight are recorded separately.
