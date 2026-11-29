# Python entry environment: execution

Requires approved parent design; wait for predecessor's scene edits before touching
shared wrappers. Ownership: new shell/CMD resolver and stdlib environment checker,
start/backup/serve-packs wrappers, two scene scripts, serverctl detached startup and
Owner generation injection, matching tests/docs/.gitignore.

1. Add resolver/checker with shared precedence and action-specific dependency
   checks. Reuse requirements.txt pin; do not add a package installer helper.
2. Wire wrappers and scene preflight, explicit tmux commands and nested scripts.
   Preserve genuine serverless/control independence and stop-before-teardown.
3. Replace detached owner's base-interpreter choice with sys.executable plus
   parent-selected generation, actual process identity and bounded IPC equality.
4. Update copied-script fixtures explicitly with new helpers/requirements; test
   real Bash/CMD literal paths and invalid selection without weakening validation.
5. Run real venv start/status/stop with a venv-only marker on Windows and Linux;
   exercise stale generation, launcher exit, missing IPC and timeout. Verify fixture
   process cleanup. Test a real pre-existing tmux server with conflicting env.
6. Independent full-child check, syntax/diff checks, affected background/lifecycle/
   switch/entry/scene tests. Document setup, external pointer and recovery behavior.

Use parent implement.md commands plus new resolver tests. Preserve production
ownership identity gates, narrow control reference and no fallback. Native helper
tests establish Python/process behavior only, never Minecraft admission.

Rollback: restore wrapper/code and private pointer selection as one reviewed
operation; never delete a shared external environment or blindly kill a detached
owner. Environment binaries remain explicit external recovery prerequisites.
