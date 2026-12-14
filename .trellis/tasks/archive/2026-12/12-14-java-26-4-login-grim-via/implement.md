# Local verification plan

After planning approval, execute inside the isolated deployment only.

1. Record the initial local lock, JAR and direct-entry configuration hashes.
   Check available disk, Java 25, authorized EULA scope and free loopback ports.
   Record exact client build, mods and any client-side protocol translation.
2. Prepare the 26.2 fixture from local artifacts and the 26.3 fixture from
   recorded build pins. Use fresh test data, separate catalog v2 entries and
   immutable artifact URLs. Verify publisher checksums where available and
   pin SHA-256. Confirm the Grim dependency in source and the startup log.
3. For each case, substitute its declared paths and ID in these commands
   from the disposable deployment root:

   ```powershell
   python -B scripts/verify_runtime.py --lock profiles/<profile>/runtime.lock.json --server-dir instances/<id>
   python -B scripts/serverctl.py run <id> --check
   python -B scripts/serverctl.py run <id>
   ```

4. Check exact loaded versions, loopback binding and readiness. Test the
   original 26.2 case then the no-Grim control, repeat for 26.3, and retest
   a failing original after a passing control. Stop via `stop` between cases.
   Preserve the error text, client and server timestamps, and last completed
   login stage. If manual login is needed, provide the running fixture address.
5. Test each available candidate with Grim present. Require 26.4 join and
   reconnect plus a native-version login; distinguish client success from
   UUID assignment or status ping. Stop on unexpected network exposure,
   unverifiable artifacts or a failed preflight; do not bypass the guard.
6. Confirm clean shutdown and compare original hashes. Record results by
   server line in `verification.md`, including fixture differences, skipped
   cases and any remaining need for a fixed build. Production rollout is a
   separate decision.
