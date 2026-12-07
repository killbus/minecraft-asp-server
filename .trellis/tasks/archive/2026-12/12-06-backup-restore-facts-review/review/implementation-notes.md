# Spec gaps encountered during Phase 2 implementation

No blocking gaps were found: every design.md §5–§8.1 clause was implementable
as written. The notes below are non-blocking interpretation decisions recorded
for the Phase 3 spec sync, not deviations.

1. design.md §5.2 step 3: "否则若 `len(saves) == 1`，唯一元素即 `primary`" —
   the implemented code treats the no-`server.properties` case uniformly as
   `primary = saves[0]` (single save passes, multiple saves reject via
   `extra`), which matches the clause's intent without a separate
   `len(saves) == 1` branch.

2. design.md §7.4 mode 2 (`--to` extraction): the design says the extraction
   should "先还原至 `<to_dir>` 的同父临时 staging 目录" — implemented as
   specified. Additionally the staged tree is filtered so preserved runtime
   entries (`.duplicacy`, `paper-server.jar`, top-level `plugins/*.jar`,
   `logs/`, etc.) never enter `--to` destinations, mirroring §7.5 gate 1 and
   the in-place swap semantics; the design text did not state this for `--to`
   explicitly, and it follows from "全程保证 `<to_dir>` 内零 `.duplicacy`
   文件" plus AC4's "排除的运行时" principle.

3. design.md §7.1 exit code 2 covers "`--target` 越界、`--revision < 1`";
   `--revision` values that are positive integers but absent from storage are
   exit 1 (per §7.3 step 5), which the implementation follows.
