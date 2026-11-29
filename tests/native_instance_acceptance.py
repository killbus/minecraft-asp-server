#!/usr/bin/env python3
"""Collect observations for a prepared, isolated native candidate deployment.

This operator test tool never copies, downloads, installs or admits a runtime.
Prepare complete disposable data/profile/settings copies, change their deployment
UUID and all writable paths, and configure independent test entry coordinates.
The scratch tree must be outside every declared source path. Copied production
identity/admission records, links and hardlinks are refused.

Read-only validation (does not execute Java, create leases or write reports)::

    python -B tests/native_instance_acceptance.py SCRATCH/deployment \
      --source-root SOURCE --scratch-root SCRATCH --authorize-native-runtime --check

With separately granted native-test authorization, omit --check to run the
production Owner/Readiness over a candidate context. The foreground process stays
alive for authenticated status/switch/stop requests. From another terminal use
the same arguments plus --action status|switch|stop and --instance ID as needed.
The ordinary serverctl cannot start these unadmitted profiles. Ctrl+C requests
normal stop; a timeout keeps the owner and IPC alive for explicit recovery.

Control-root native-observations.json records local lifecycle observations only.
All client/save/UUID/IP/pack/reconnect/sidecar checks remain pending for manual
review. Candidate snapshots use the production data collector but their own
clearly labeled envelope; they are NOT production snapshot evidence.
No admission.json is created anywhere, including provenance and snapshots.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import sys
import threading
from types import SimpleNamespace
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from instance_context import (Admission, EVIDENCE_CATEGORIES, READINESS_ADAPTER,
                              _save_marker, checked_path, freeze, load_deployment,
                              overlaps, read_json, Timeouts, validate_profile_bundle)
from backup_policy import policy_document, reject_backup_environment
from instance_backup import CapturedProvenance, _collect_data, _write_new
from instance_guard import identity_for
from instance_inspect import assert_no_foreign_game
from instance_lifecycle import (ControlServer, Owner, Prepared, Services,
                                _java, _runtime, request)
from instance_private import private_directory, protect
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, atomic_json,
                              root_lease_path)
from instance_readiness import assert_endpoints_available
from paper_profile import _read_semantics, read_yaml
from select_resource_pack import read_properties, select
from verify_runtime import VerificationError, fingerprint


LABEL = "isolated-native-candidate-not-admitted"
TOOLING_REPOSITORY = Path(__file__).resolve().parents[1]


def _json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _tree(root):
    """Refuse aliases and special files before any runtime can write a copy."""
    def fail(error):
        raise VerificationError(f"cannot inspect scratch copy: {error}") from error
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        for name in dirs + files:
            path = checked_path(Path(directory) / name, directory=name in dirs)
            if name in files:
                info = path.stat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise VerificationError(f"scratch copy must contain independent regular files: {path}")
                if name.casefold() == "admission.json":
                    raise VerificationError(f"candidate must not contain an admission.json: {path}")


def _within(path, scratch):
    path = checked_path(path, directory=path.is_dir() if path.exists() else True)
    if path == scratch or not path.is_relative_to(scratch):
        raise VerificationError(f"candidate path must stay strictly inside scratch root: {path}")


def _source_paths(source):
    paths = [source.repository, source.control_dir]
    for context in source.instances.values():
        paths.extend(context.protected_paths)
        paths.extend((context.data_dir, context.profile_dir, context.settings_path))
        paths.extend(context.backup_bases)
    return paths


def _source_ports(source):
    if source.entry is not None:
        return {source.entry.java_target.port, source.entry.signalling_target.port, source.entry.media_target.port}
    result = set()
    for context in source.instances.values():
        properties = context.data_dir / "server.properties"
        java_port = read_properties(properties).get("server-port", "25565") if properties.exists() else "25565"
        try:
            result.add(int(java_port))
        except ValueError as error:
            raise VerificationError("source native server-port is invalid") from error
        geyser_path = context.data_dir / "plugins/Geyser-Spigot/config.yml"
        bedrock = read_yaml(geyser_path).get("bedrock", {}) if geyser_path.exists() else {}
        if not isinstance(bedrock, dict):
            raise VerificationError("source Geyser bedrock config must be an object")
        port, media = bedrock.get("port", 19132), bedrock.get("webrtc-port", 0)
        if type(port) is not int or type(media) is not int:
            raise VerificationError("source Geyser ports must be integers")
        result.update((port, media or port))
    if any(not 1 <= port <= 65535 for port in result):
        raise VerificationError("source listener port is invalid")
    return result


def _control_record(deployment):
    return {"kind": LABEL, "repository": str(deployment.repository),
            "source_root": str(deployment.source_root), "scratch_root": str(deployment.scratch_root),
            "deployment_id": deployment.deployment_id, "control_dir": str(deployment.control_dir)}


def control_deployment(root, source_root, scratch_root, *, authorized=False):
    """Reach only this test owner's IPC despite mutable runtime/source failures.

    This fixed private binding is created by the acceptance owner after strict
    isolation preflight. Never re-read mutable runtime/settings to stop a child.
    """
    if not authorized:
        raise VerificationError("explicit --authorize-native-runtime is required")
    root, source_root, scratch_root = (checked_path(Path(value)) for value in (root, source_root, scratch_root))
    _within(root, scratch_root)
    if overlaps(scratch_root, source_root):
        raise VerificationError("scratch root overlaps source deployment")
    binding = checked_path(root / ".native-acceptance.json", directory=False)
    record = read_json(binding)
    expected = {"kind", "repository", "source_root", "scratch_root", "deployment_id", "control_dir"}
    if (not isinstance(record, dict) or set(record) != expected or record["kind"] != LABEL or
            record["repository"] != str(root) or record["source_root"] != str(source_root) or
            record["scratch_root"] != str(scratch_root) or
            str(uuid.UUID(record["deployment_id"])) != record["deployment_id"]):
        raise VerificationError("candidate control binding does not match the explicit test roots")
    control = checked_path(record["control_dir"])
    _within(control, scratch_root)
    if overlaps(control, source_root):
        raise VerificationError("candidate control binding overlaps source")
    return SimpleNamespace(control_dir=control, deployment_id=record["deployment_id"],
                           timeouts=Timeouts(stop=3600, ready=3600, announce=300))


@dataclass(frozen=True)
class CandidateDeployment:
    declared: object
    source_root: Path
    scratch_root: Path

    def __getattr__(self, name):
        return getattr(self.declared, name)

    def reload(self):
        return load_candidate(self.repository, self.source_root, self.scratch_root, authorized=True)

    def select(self, instance=None, world=None, for_start=True):
        context = self.declared.select(instance, world, for_start=False)
        if not for_start:
            return context
        properties = checked_path(context.data_dir / "server.properties", directory=False)
        if not properties.is_file():
            raise VerificationError("candidate requires prepared server.properties")
        selected = world if world is not None else read_properties(properties).get("level-name", "world")
        _save_marker(context.data_dir, selected, explicit=world is not None)
        validate_profile_bundle(context)
        payload = _json_bytes(candidate_record(context))
        admission = Admission(context.admission_path, READINESS_ADAPTER, (), freeze({}),
                              hashlib.sha256(payload).hexdigest(), payload, freeze({}))
        return replace(context, world=selected, explicit_world=world is not None, admission=admission)


def candidate_record(context):
    return {"schema_version": 1, "platform": "windows" if os.name == "nt" else sys.platform,
            "kind": LABEL, "production_admission": False,
            "deployment_id": context.deployment_id, "instance_id": context.instance_id,
            "profile_sha256": context.profile_sha256,
            "runtime_lock_sha256": fingerprint(context.runtime_lock_path),
            "config_lock_sha256": fingerprint(context.config_lock_path),
            "settings_sha256": fingerprint(context.settings_path),
            "readiness_adapter": READINESS_ADAPTER,
            "pending": sorted(EVIDENCE_CATEGORIES | {"reconnect", "sidecar_lifetime"})}


def load_candidate(root, source_root, scratch_root, *, authorized=False):
    if not authorized:
        raise VerificationError("explicit --authorize-native-runtime is required, including for --check")
    source_root, scratch_root, root = (checked_path(Path(value)) for value in (source_root, scratch_root, root))
    if not all(path.is_dir() for path in (source_root, scratch_root, root)):
        raise VerificationError("source, scratch and prepared deployment directories must already exist")
    if scratch_root.parent == scratch_root:
        raise VerificationError("filesystem root is not a scratch tree")
    _within(root, scratch_root)
    source = load_deployment(source_root)
    for path in _source_paths(source):
        if overlaps(scratch_root, path):
            raise VerificationError(f"scratch root overlaps source deployment path: {path}")
    _tree(scratch_root)
    declared = load_deployment(root)
    if declared.catalog_path is None:
        raise VerificationError("candidate requires an explicit isolated catalog")
    if declared.deployment_id == source.deployment_id:
        raise VerificationError("candidate must use an independent deployment UUID")
    if _source_ports(source) & {declared.entry.java_target.port, declared.entry.signalling_target.port,
                                declared.entry.media_target.port}:
        raise VerificationError("candidate listener ports must differ from the source deployment")
    if source.entry is not None and declared.entry.geyser_advertise_address == source.entry.geyser_advertise_address:
        raise VerificationError("candidate Geyser advertised address must differ from source entry")
    paths = [declared.catalog_path, declared.control_dir]
    for context in declared.instances.values():
        paths.extend(context.protected_paths)
        paths.extend((*context.backup_bases, *context.backup_targets, context.profile_dir,
                      context.runtime_lock_path, context.config_lock_path, context.config_dir,
                      context.settings_path, context.data_dir, context.generated_properties_path))
        if not context.data_dir.is_dir():
            raise VerificationError(f"candidate requires a prepared copied data directory: {context.data_dir}")
        marker = context.data_dir / ".instance-control/identity.json"
        if marker.exists():
            raise VerificationError("remove copied production registration from the scratch copy before testing")
        binding = context.data_dir / ".instance-control/native-candidate.json"
        if binding.exists():
            if read_json(binding) != {"kind": LABEL, **identity_for(context)}:
                raise VerificationError("candidate test binding differs from its isolated context")
        # A copied launch record must never be taken as ownership of a source JVM.
        # Existing candidate launch evidence is checked by the real Owner under
        # its leases; status/switch must still be able to address its live child.
        if (context.data_dir / ".instance-control/launch.json").exists() and not binding.exists():
            raise VerificationError("candidate contains launch evidence without a test-only binding")
    for path in paths:
        _within(path, scratch_root)
    reject_backup_environment()
    candidate = CandidateDeployment(declared, source_root, scratch_root)
    record_path = root / ".native-acceptance.json"
    if record_path.exists() and read_json(record_path) != _control_record(candidate):
        raise VerificationError("candidate control binding changed")
    return candidate


def _capture(context, generation, argv, tooling):
    sources = {"profile.json": context.profile_bytes, "candidate.json": _json_bytes(candidate_record(context)),
               "runtime.lock.json": context.runtime_lock_path.read_bytes(),
               "config.lock.json": context.config_lock_path.read_bytes(),
               "settings.json": context.settings_path.read_bytes(),
               "tooling.json": tooling.payload,
               "catalog.json": _json_bytes({"schema_version": 2, "deployment_id": context.deployment_id,
                                             "instance_id": context.instance_id,
                                             "instance": dict(context.catalog_instance),
                                             "backup": policy_document(context.backup_policy),
                                             "backup_resolved_targets": [str(base) for base in context.backup_bases],
                                             "entry": {"java_target": str(context.entry.java_target),
                                                       "signalling_target": str(context.entry.signalling_target),
                                                       "media_target": str(context.entry.media_target),
                                                       "geyser_advertise_address": context.entry.geyser_advertise_address}})}
    for path in context.config_dir.rglob("*"):
        if path.is_file():
            sources["config/" + path.relative_to(context.config_dir).as_posix()] = path.read_bytes()
    return CapturedProvenance(generation, context.world, tuple(argv), tooling.revision,
                              tuple(sorted(sources.items())))


class CandidateServices(Services):
    """Test-only admission/binding boundary; real leases, spawn and readiness."""

    def __init__(self, deployment):
        self.deployment = deployment

    def initialize_tooling(self, repository):
        # Candidate roots contain deployment fixtures; the executing tools live
        # in this checkout. Preserve the same owner-lifetime drift check there.
        return super().initialize_tooling(TOOLING_REPOSITORY)

    def cold_backup_enabled(self, context):
        # Native acceptance always observes a fresh copy; declared production
        # startup skipping/interval and retention are explicitly unapplied.
        return True

    def prepare(self, deployment, instance, world, owned=None, *, execute_java=True):
        tooling = self.initialize_tooling(deployment.repository)
        fresh = deployment.reload()
        if fresh.declared != deployment.declared:
            raise VerificationError("candidate declarations changed; restart the acceptance owner")
        context = fresh.select(instance, world)
        assert_no_foreign_game(tuple(fresh.instances.values()), owned=owned)
        _runtime(context)
        semantics = _read_semantics(context)
        if execute_java:
            _java(context)
        _, _, _, projection = select(context.repository, context.world, check=True,
                                     server_dir=context.data_dir, settings_path=context.settings_path,
                                     output_path=context.generated_properties_path)
        argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar", "--world", context.world]
        if projection is not None:
            argv.extend(("--config", str(projection)))
        assert_endpoints_available(context, owned)
        generation = str(uuid.uuid4())
        prepared = Prepared(context, tuple(argv), generation, semantics.critical_sha256,
                            _capture(context, generation, argv, tooling), projection)
        self.validate_snapshot(prepared)
        return prepared

    def revalidate(self, prepared, owned=None):
        current = self.prepare(self.deployment, prepared.context.instance_id, prepared.context.world, owned)
        if (current.argv != prepared.argv or current.critical != prepared.critical or
                current.provenance.files != prepared.provenance.files):
            raise VerificationError("candidate runtime/configuration/provenance changed after preflight")

    def bind(self, context):
        self.deployment.reload()
        destination = private_directory(context.data_dir / ".instance-control") / "native-candidate.json"
        atomic_json(destination, {"kind": LABEL, **identity_for(context)})
        protect(destination)

    def validate_snapshot(self, prepared):
        fresh = self.deployment.reload()
        reject_backup_environment()
        original = prepared.context
        current = fresh.select(original.instance_id, for_start=False)
        source = load_deployment(self.deployment.source_root)
        # Captured outgoing data may use its original policy after a policy-only
        # edit. Never let an old destination turn into a newly protected path.
        fields = ("deployment_id", "catalog_path", "control_dir", "catalog_instance", "entry",
                  "timeouts", "data_dir", "protected_paths", "catalog_layout")
        if any(getattr(current, name) != getattr(original, name) for name in fields):
            raise VerificationError("candidate topology changed after capture")
        for base in original.backup_bases:
            _within(base, self.deployment.scratch_root)
            if any(overlaps(base, protected) for protected in current.protected_paths):
                raise VerificationError("captured backup base overlaps current candidate protected paths")
            if any(overlaps(base, protected) for protected in _source_paths(source)):
                raise VerificationError("captured backup base overlaps current source deployment")
        _collect_data(prepared.context.data_dir)
        for base in prepared.context.backup_bases:
            namespace = checked_path(base / prepared.context.instance_id)
            marker = namespace / "CANDIDATE-OWNER.json"
            expected = {"kind": LABEL, "deployment_id": prepared.context.deployment_id,
                        "instance_id": prepared.context.instance_id}
            if marker.exists():
                if read_json(marker) != expected:
                    raise VerificationError("candidate snapshot namespace belongs to another test")
            elif namespace.exists() and any(namespace.iterdir()):
                raise VerificationError("candidate snapshot namespace must be new or test-owned")

    def snapshot(self, prepared, lease, required=False, cold=False):
        if not isinstance(lease, Lease) or not lease.held or lease.path != root_lease_path(prepared.context.data_dir):
            raise VerificationError("candidate snapshot requires its held root lease")
        self.validate_snapshot(prepared)
        files, directories = _collect_data(prepared.context.data_dir)
        results = []
        failures = []
        primary_failed = False
        for index, base in enumerate(prepared.context.backup_bases):
            # Recheck isolation/topology before each destination. Safety failure
            # is never downgraded to an optional mirror I/O warning.
            self.validate_snapshot(prepared)
            try:
                results.append(self._copy_snapshot(prepared, base, files, directories))
            except (OSError, ProcessSafetyError, VerificationError) as error:
                failures.append(f"{base}: {error}")
                primary_failed = primary_failed or index == 0
        if failures:
            detail = "; ".join(failures)
            if primary_failed or prepared.context.backup_policy.require_all:
                raise VerificationError("candidate snapshot failed: " + detail)
            print("WARN: optional candidate snapshot mirror failed: " + detail, file=sys.stderr)
        return results

    def _copy_snapshot(self, prepared, base, files, directories):
        namespace = base / prepared.context.instance_id
        with Lease(base / f".{prepared.context.instance_id}.candidate.lock"):
            self.validate_snapshot(prepared)
            private_directory(namespace)
            marker = namespace / "CANDIDATE-OWNER.json"
            atomic_json(marker, {"kind": LABEL, "deployment_id": prepared.context.deployment_id,
                                 "instance_id": prepared.context.instance_id})
            protect(marker)
            destination = private_directory(namespace / ("candidate-" + str(uuid.uuid4())))
            for name in sorted(directories):
                private_directory(destination / "data" / name)
            manifest = {}
            for prefix, entries in (("data", ((name, path.read_bytes()) for name, path in files.items())),
                                    ("provenance", prepared.provenance.files)):
                for name, payload in entries:
                    path = destination / prefix / name
                    private_directory(path.parent)
                    _write_new(path, payload)
                    digest = hashlib.sha256(payload).hexdigest()
                    if fingerprint(path) != digest:
                        raise VerificationError("candidate snapshot verification failed")
                    manifest[f"{prefix}/{name}"] = digest
            _write_new(destination / "candidate-snapshot.json", _json_bytes({
                "kind": LABEL, "production_snapshot": False, "generation": prepared.generation,
                "deployment_id": prepared.context.deployment_id, "instance_id": prepared.context.instance_id,
                "declared_backup_policy": policy_document(prepared.context.backup_policy),
                "policy_application": {"always_fresh": True, "retention_applied": False,
                                       "cold_start_applied": False},
                "implementation_revision": prepared.provenance.implementation_revision,
                "argv": list(prepared.provenance.argv), "world": prepared.context.world, "sha256": manifest}))
            _write_new(destination / "COMPLETE", b"candidate-only; not production admission or snapshot evidence\n")
            return str(destination)

class AcceptanceOwner(Owner):
    def __init__(self, deployment, services=None):
        super().__init__(deployment, services or CandidateServices(deployment), foreground=True)
        self.observations = []
        self.observation_failed = False

    def acquire(self):
        super().acquire()
        try:
            path = self.deployment.repository / ".native-acceptance.json"
            expected = _control_record(self.deployment)
            if path.exists():
                if read_json(path) != expected:
                    raise VerificationError("candidate control binding changed")
            else:
                _write_new(path, _json_bytes(expected))
            return self
        except BaseException:
            self.close()
            raise

    def _publish(self, phase=None):
        super()._publish(phase)
        state = self.status()
        self.observations.append({"time": datetime.now(timezone.utc).isoformat(), **state})
        record = {"schema_version": 1, "platform": "windows" if os.name == "nt" else sys.platform,
                  "kind": LABEL, "production_admission": False,
                  "observation_failed": self.observation_failed,
                  "pending": sorted(EVIDENCE_CATEGORIES | {"reconnect", "sidecar_lifetime"}),
                  "observations": self.observations,
                  "note": "RUNNING is local readiness only; manual client/save evidence is still required."}
        if self.prepared is not None:
            record["candidate"] = json.loads(dict(self.prepared.provenance.files)["candidate.json"])
            record["argv"] = list(self.prepared.provenance.argv)
            record["implementation_revision"] = self.prepared.provenance.implementation_revision
        try:
            atomic_json(self.control_dir / "native-observations.json", record)
            protect(self.control_dir / "native-observations.json")
        except (OSError, ProcessSafetyError, VerificationError) as error:
            # Supplemental evidence must never block the owned child's normal
            # shutdown. Retain an explicit incomplete marker in the next report.
            self.observation_failed = True
            print(f"WARN: candidate observations incomplete: {error}", file=sys.stderr, flush=True)

    def _backup(self, instance):
        # Owner's ordinary backup command is admission-bound; this tool exposes
        # only the candidate snapshot implementation under the same root lease.
        context = self.deployment.select(instance, for_start=False)
        if self.child is not None and context.data_dir == self.prepared.context.data_dir:
            raise VerificationError("stop the selected candidate before backup")
        self._reserve(context)
        prepared = self.services.prepare(self.deployment, instance, None,
                                         self.child.identity if self.child else None)
        return self.services.snapshot(prepared, self._lease(context), required=True)


def run_candidate(deployment, instance=None, world=None):
    # Finish every preflight before owner/control-state mutation.
    services = CandidateServices(deployment)
    services.prepare(deployment, instance, world)
    owner = AcceptanceOwner(deployment, services).acquire()
    server = None
    handlers = {}
    stop_requested = threading.Event()
    try:
        server = ControlServer(owner)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
        for name in (signal.SIGINT, signal.SIGTERM, *([signal.SIGHUP] if hasattr(signal, "SIGHUP") else [])):
            handlers[name] = signal.signal(name, lambda *_: stop_requested.set())
        result = owner.execute("run", instance, world)
        print(json.dumps(result), flush=True)
        while not owner.finished.wait(0.1):
            if stop_requested.is_set():
                stop_requested.clear()
                print(json.dumps(owner.execute("stop")), flush=True)
            owner.monitor()
        return owner.exit_code
    finally:
        # No exception may tear down ownership while normal stop is uncertain.
        # A failed stop keeps IPC available; operator can inspect/retry/stop via
        # the owning process. Never force-kill a native candidate on timeout.
        if owner.child is not None and owner.child.poll() is None:
            stopped = owner.execute("stop")
            if stopped["code"]:
                print(json.dumps(stopped), file=sys.stderr, flush=True)
            while owner.child is not None and owner.child.poll() is None:
                if stop_requested.wait(0.1):
                    stop_requested.clear()
                    print(json.dumps(owner.execute("stop")), flush=True)
                owner.monitor()
        if server is not None:
            server.shutdown()
            server.server_close()
        for name, previous in handlers.items():
            signal.signal(name, previous)
        owner.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("deployment_root", type=Path)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--scratch-root", type=Path, required=True)
    parser.add_argument("--authorize-native-runtime", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--action", choices=("run", "status", "switch", "stop", "backup"), default="run")
    parser.add_argument("--instance")
    parser.add_argument("--world")
    args = parser.parse_args(argv)
    try:
        if args.action in ("status", "stop") and not args.check:
            control = control_deployment(args.deployment_root, args.source_root, args.scratch_root,
                                         authorized=args.authorize_native_runtime)
            result = request(control, args.action)
            print(json.dumps(result))
            return result["code"]
        deployment = load_candidate(args.deployment_root, args.source_root, args.scratch_root,
                                    authorized=args.authorize_native_runtime)
        if args.check:
            if args.action not in ("run", "switch"):
                raise VerificationError("--check is only valid for run or switch")
            owned = None
            if args.action == "switch":
                control = control_deployment(args.deployment_root, args.source_root, args.scratch_root,
                                             authorized=args.authorize_native_runtime)
                state = request(control, "status")["status"]
                if state["phase"] not in ("RUNNING", "SWITCH_FAILED_RECOVERED") or state["child"] is None:
                    raise VerificationError("switch check requires a running candidate")
                owned = state["child"]
            CandidateServices(deployment).prepare(deployment, args.instance, args.world, owned, execute_java=False)
            print(json.dumps({"kind": LABEL, "check": "passed", "java_executed": False,
                              "production_admission": False}))
            return 0
        if args.action == "run":
            return run_candidate(deployment, args.instance, args.world)
        result = request(deployment, args.action, args.instance, args.world)
        print(json.dumps(result))
        return result["code"]
    except LeaseBusy as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3
    except (OSError, VerificationError, ProcessSafetyError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
