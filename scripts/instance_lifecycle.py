"""One serialized lifecycle owner, with explicit stop/snapshot/start ordering."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import subprocess
import threading
import time
import uuid

from instance_context import load_deployment, validate_policy_binding
from backup_policy import policy_fingerprint, reject_backup_environment, snapshot_options
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, alive, atomic_json,
                              deployment_lease_path, ensure_previous_exited, launch,
                              process_identity, root_lease_path)
from instance_private import private_directory, protect
from verify_runtime import VerificationError, read_lock, verify
from tooling_provenance import capture_tooling, validate_tooling_current


class RuntimeFailure(RuntimeError):
    def __init__(self, message, child_code=None):
        super().__init__(message)
        self.child_code = child_code


def _runtime(context):
    failures = [f"{status}: {path}" for status, path, _ in
                verify(read_lock(context.runtime_lock_path), context.data_dir) if status != "OK"]
    if failures:
        raise VerificationError("installed runtime differs from its lock: " + "; ".join(failures))


def _java(context):
    try:
        output = subprocess.run([context.java, "-version"], capture_output=True, text=True,
                                timeout=30, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise VerificationError(f"cannot inspect selected Java: {error}") from error
    match = re.search(r'version\s+"([0-9]+)(?:\.[0-9]+)*', output.stderr + output.stdout)
    if output.returncode or match is None:
        raise VerificationError("selected Java did not report a valid version")
    major = int(match[1])
    if major != context.java_major:
        raise VerificationError(f"selected Java major {major} differs from required {context.java_major}")


@dataclass(frozen=True)
class Prepared:
    context: object
    argv: tuple
    generation: str
    critical: str | None
    provenance: object | None
    selected_properties: Path | None


def preflight(context, owned=None, check_endpoints=True, *, tooling=None):
    """Read-only exact context/runtime/config/save/Java/backup preflight."""
    from instance_backup import capture_context_provenance, snapshot_request, validate_request
    from instance_inspect import assert_no_foreign_game
    from paper_profile import validate_semantics
    from select_resource_pack import select

    reject_backup_environment()
    tooling = capture_tooling(context.repository) if tooling is None else validate_tooling_current(context.repository, tooling)
    assert_no_foreign_game((context,), owned=owned)
    from instance_guard import registered_context
    registered = registered_context(context.data_dir)
    if registered is None or (registered.deployment_id, registered.instance_id) != (context.deployment_id, context.instance_id):
        raise VerificationError("catalog instance must be adopted offline with serverctl adopt before startup")
    _runtime(context)
    _java(context)
    critical = validate_semantics(context).critical_sha256
    _, _, _, projection = select(context.repository,
                                  context.world if context.explicit_world or "resource_packs" in context.settings_document else None,
                                  check=True,
                                  server_dir=context.data_dir,
                                  settings_path=context.settings_path,
                                  output_path=context.generated_properties_path)
    argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar"]
    if context.world is not None:
        argv.extend(("--world", context.world))
    if projection is not None:
        argv.extend(("--config", str(projection)))
    generation = str(uuid.uuid4())
    provenance = capture_context_provenance(context, generation=generation, argv=argv,
                                            implementation_revision=tooling.revision, tooling=tooling)
    validate_request(snapshot_request(context, provenance))
    if check_endpoints:
        from instance_readiness import assert_endpoints_available
        assert_endpoints_available(context, owned)
    return Prepared(context, tuple(argv), generation, critical, provenance, projection)


def implementation_revision(repository):
    """Compatibility locator for test-only consumers; never a one-file fallback."""
    return capture_tooling(repository).revision


class Services:
    """Production effects; tests replace policy effects, retaining real children."""

    def initialize_tooling(self, repository):
        if getattr(self, "tooling", None) is None:
            self.tooling = capture_tooling(repository)
            self.tooling_repository = Path(repository)
        if self.tooling_repository != Path(repository):
            raise VerificationError("lifecycle tooling repository changed")
        return validate_tooling_current(repository, self.tooling)

    def cold_backup_enabled(self, context):
        return context.backup_policy.cold_enabled

    def prepare(self, deployment, instance, world, owned=None):
        tooling = self.initialize_tooling(deployment.repository)
        fresh = load_deployment(deployment.repository, deployment.catalog_path)
        context = fresh.select(instance, world)
        validate_policy_binding(deployment, fresh)
        return preflight(context, owned, tooling=tooling)

    def revalidate(self, prepared, owned=None):
        previous = prepared.context
        tooling = self.initialize_tooling(previous.repository)
        fresh = load_deployment(previous.repository, previous.catalog_path)
        validate_policy_binding(previous, fresh)
        context = fresh.select(previous.instance_id, previous.world)
        context = replace(context, explicit_world=previous.explicit_world)
        if (context.data_dir, context.control_dir, context.deployment_id, context.world) != (
                previous.data_dir, previous.control_dir, previous.deployment_id, previous.world):
            raise VerificationError("instance ownership or selected save changed after preflight")
        current = preflight(context, owned, tooling=tooling)
        if current.argv != prepared.argv or current.critical != prepared.critical:
            raise VerificationError("launch-critical inputs changed after preflight")
        if prepared.provenance is not None and current.provenance.files != prepared.provenance.files:
            raise VerificationError("captured profile/settings/provenance changed; explicit recovery required")

    def endpoints_free(self, context):
        from instance_readiness import assert_endpoints_free
        assert_endpoints_free(context)

    def bind(self, context):
        from instance_guard import bind_identity, registered_context
        if registered_context(context.data_dir) is None:
            raise VerificationError("catalog instance must be adopted offline with serverctl adopt before startup")
        bind_identity(context)

    def spawn(self, prepared, leases):
        from select_resource_pack import select
        context = prepared.context
        private_directory(context.data_dir / ".instance-control")
        if prepared.provenance is not None:
            destination = private_directory(context.control_dir / "generations" / prepared.generation)
            for relative, payload in prepared.provenance.files:
                path = destination / relative
                private_directory(path.parent)
                with path.open("xb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                protect(path)
            atomic_json(destination / "generation.json", {
                "generation": prepared.generation, "argv": list(prepared.argv),
                "world": context.world, "critical": prepared.critical,
                "instance": context.instance_id,
            })
        select(context.repository, context.world if context.explicit_world or "resource_packs" in context.settings_document else None,
               server_dir=context.data_dir, settings_path=context.settings_path,
               output_path=context.generated_properties_path)
        return launch(prepared.argv, context.data_dir, leases,
                      context.control_dir / "launch.json",
                      evidence_paths=(context.data_dir / ".instance-control/launch.json",),
                      generation=prepared.generation)

    def readiness(self, context, child):
        from instance_readiness import Readiness
        return Readiness(context, child.identity)

    def snapshot(self, prepared, lease, required=False, cold=False):
        from instance_backup import capture_context_provenance, create_snapshot, snapshot_request
        context = prepared.context
        if not lease.held or lease.path != root_lease_path(context.data_dir):
            raise VerificationError("snapshot requires the held selected root lease")
        reject_backup_environment()
        operation = "switch" if required else "cold" if cold else "manual"
        provenance = prepared.provenance
        if cold:
            self.revalidate(prepared)
            tooling = self.initialize_tooling(context.repository)
            provenance = capture_context_provenance(context, generation=None, argv=prepared.argv,
                                                    implementation_revision=tooling.revision, tooling=tooling)
        result = create_snapshot(snapshot_request(context, provenance, operation=operation),
                                 **snapshot_options(context.backup_policy, operation))
        if not result.success:
            raise RuntimeFailure("snapshot failed: " + "; ".join(item.message for item in result.failures))
        for failure in result.failures:
            print(f"WARN: optional snapshot mirror: {failure.message}", flush=True)
        return [str(path) for path in result.paths]

    def validate_snapshot(self, prepared):
        """Refuse drift or unsafe outgoing destinations before interrupting gameplay."""
        from instance_backup import snapshot_request, validate_request
        reject_backup_environment()
        fresh = load_deployment(prepared.context.repository, prepared.context.catalog_path)
        validate_policy_binding(prepared.context, fresh)
        validate_request(snapshot_request(prepared.context, prepared.provenance, operation="switch"))


class Owner:
    """Own one deployment lease and serialize all mutations, including console."""

    def __init__(self, deployment, services=None, foreground=False, owner_generation=None):
        self.deployment = deployment
        self.services = services or Services()
        initialize = getattr(self.services, "initialize_tooling", None)
        self.tooling = initialize(deployment.repository) if initialize is not None else None
        self.foreground = foreground
        self.control_dir = deployment.control_dir
        self.owner_identity = process_identity(os.getpid())
        self.owner_generation = str(uuid.UUID(owner_generation)) if owner_generation is not None else str(uuid.uuid4())
        self.deployment_lease = None
        self.root_leases = {}
        self.prepared = None
        self.child = None
        self.phase = "STOPPED"
        self.failure = None
        self.target = None
        self.last_snapshot = None
        self.operation_id = None
        self.exit_code = 0
        self.finished = threading.Event()
        self.mutation = threading.Lock()
        self.console_lock = threading.Lock()
        self.reader = None
        self.reader_error = None
        self.readiness = None
        self._results = {}
        self._operation_requests = {}

    def acquire(self):
        private_directory(self.control_dir)
        self.deployment_lease = Lease(deployment_lease_path(self.control_dir)).acquire()
        try:
            ensure_previous_exited(self.control_dir / "launch.json")
        except BaseException:
            self.deployment_lease.close()
            raise
        self._publish()
        return self

    def _reserve(self, context):
        key = str(root_lease_path(context.data_dir))
        if key not in self.root_leases:
            self.root_leases[key] = Lease(key).acquire()
        ensure_previous_exited(context.data_dir / ".instance-control/launch.json")
        return self.root_leases[key]

    def _lease(self, context):
        return self.root_leases[str(root_lease_path(context.data_dir))]

    def _release_unused(self):
        active = str(root_lease_path(self.prepared.context.data_dir)) if self.child and self.prepared else None
        for key in list(self.root_leases):
            if key != active:
                self.root_leases.pop(key).close()

    def status(self):
        return {"schema_version": 1, "owner_generation": self.owner_generation,
                "deployment_id": self.deployment.deployment_id,
                "owner": self.owner_identity, "phase": self.phase,
                "instance": self.prepared.context.instance_id if self.prepared else None,
                "world": self.prepared.context.world if self.prepared else None,
                "child": self.child.identity if self.child else None,
                "generation": self.prepared.generation if self.prepared else None,
                "target": self.target, "operation_id": self.operation_id,
                "last_failure": self.failure, "last_snapshot": self.last_snapshot,
                "backup_policy_fingerprint": policy_fingerprint(self.deployment.backup_policy, self.deployment.backup_bases)}

    def _publish(self, phase=None):
        if phase is not None:
            self.phase = phase
        atomic_json(self.control_dir / "state.json", self.status())

    def _drain(self, child, readiness):
        try:
            for payload in iter(lambda: child.stdout.readline(65537), b""):
                if len(payload) > 65536:
                    raise ProcessSafetyError("child output line exceeds the lifecycle limit")
                line = payload.decode("utf-8", errors="replace").rstrip("\r\n")
                readiness.feed(line)
                print(line, flush=True)
        except (OSError, ValueError, ProcessSafetyError, VerificationError) as error:
            self.reader_error = error

    def _start(self, prepared):
        self.services.revalidate(prepared)
        self.services.endpoints_free(prepared.context)
        self.services.bind(prepared.context)
        self.prepared = prepared
        self.reader_error = None
        self._publish("STARTING")
        self.child = self.services.spawn(prepared, [self.deployment_lease, self._lease(prepared.context)])
        self.readiness = self.services.readiness(prepared.context, self.child)
        self.reader = threading.Thread(target=self._drain, args=(self.child, self.readiness), daemon=True)
        self.reader.start()
        deadline = time.monotonic() + prepared.context.timeouts.ready
        while time.monotonic() < deadline:
            code = self.child.poll()
            if code is not None:
                raise RuntimeFailure(f"child exited during startup ({code})", code)
            if self.reader_error:
                raise RuntimeFailure(f"child output/readiness failed: {self.reader_error}")
            if self.readiness.ready():
                self._publish("RUNNING")
                return
            time.sleep(0.05)
        raise RuntimeFailure("local readiness timed out")

    def _stop(self, announce=False):
        if self.child is None:
            return
        context = self.prepared.context
        self._publish("STOPPING")
        if self.child.poll() is None:
            with self.console_lock:
                if announce:
                    self.child.send("say Server switching; reconnect shortly.")
            if announce:
                time.sleep(context.timeouts.announce)
            with self.console_lock:
                self.child.send("save-all flush")
                self.child.send("stop")
            try:
                self.child.wait(context.timeouts.stop)
            except subprocess.TimeoutExpired as error:
                self._publish("RECOVERY_REQUIRED")
                raise RuntimeFailure("stop timed out; child remains owned and no replacement is allowed") from error
        if self.reader:
            self.reader.join(timeout=2)
        self.child.close()
        self.child = None
        self._publish("STOPPED")

    def _initial_start(self, instance, world):
        context = self.deployment.select(instance, world, for_start=False)
        self._reserve(context)
        prepared = self.services.prepare(self.deployment, instance, world)
        if prepared.context.data_dir != context.data_dir:
            raise VerificationError("instance root changed after reservation")
        self.services.revalidate(prepared)
        if self.services.cold_backup_enabled(prepared.context):
            try:
                self.services.snapshot(prepared, self._lease(context), cold=True)
            except (OSError, RuntimeFailure) as error:
                print(f"WARN: pre-start backup failed: {error}; starting the server anyway.", flush=True)
        self._start(prepared)

    def _switch(self, instance, world):
        if self.phase not in ("RUNNING", "SWITCH_FAILED_RECOVERED") or self.child is None:
            raise VerificationError("switch requires an owned running instance")
        original = self.prepared
        context = self.deployment.select(instance, world, for_start=False)
        if context.data_dir != original.context.data_dir:
            self._reserve(context)
        prepared = self.services.prepare(self.deployment, instance, world, self.child.identity)
        if prepared.context.data_dir != context.data_dir:
            raise VerificationError("target root changed after reservation")
        if (prepared.context.instance_id, prepared.context.world) == (original.context.instance_id, original.context.world):
            return "unchanged"
        self.services.revalidate(prepared, self.child.identity)
        self.services.validate_snapshot(original)
        self.target = {"instance": prepared.context.instance_id, "world": prepared.context.world}
        self._publish("PREFLIGHTED")
        self._stop(announce=True)
        self._publish("SNAPSHOTTING")
        try:
            self.last_snapshot = self.services.snapshot(original, self._lease(original.context), required=True)
        except (OSError, VerificationError, ProcessSafetyError, RuntimeFailure) as error:
            self.failure = str(error)
            self._publish("BACKUP_FAILED")
            self.exit_code = 1
            self.finished.set()
            return "backup failed; deployment remains stopped"
        try:
            self._start(prepared)
        except (OSError, VerificationError, ProcessSafetyError, RuntimeFailure) as error:
            self.failure = str(error)
            if self.child is not None:
                self._stop()
            self._publish("RECOVERING")
            try:
                # This compares current sources/installed semantics with the
                # captured generation; never silently render or restore files.
                self.services.revalidate(original)
                recovery_generation = str(uuid.uuid4())
                provenance = replace(original.provenance, generation=recovery_generation) if original.provenance else None
                self._start(replace(original, generation=recovery_generation, provenance=provenance))
            except (OSError, VerificationError, ProcessSafetyError, RuntimeFailure) as recovery:
                self.failure += f"; recovery failed: {recovery}"
                if self.child is not None:
                    self._stop()
                self._publish("FAILED")
                self.exit_code = 1
                self.finished.set()
                return "switch and recovery failed"
            self._publish("SWITCH_FAILED_RECOVERED")
            return "switch failed; original selection recovered"
        self.target = None
        self._publish("RUNNING")
        return "switched"

    def _backup(self, instance):
        from backup_instance import perform_offline_backup
        context = self.deployment.select(instance, for_start=False)
        if self.child is not None and context.data_dir == self.prepared.context.data_dir:
            raise VerificationError("stop the selected instance before backup")
        self._reserve(context)
        result = perform_offline_backup(context, self._lease(context), self.deployment_lease,
                                        owned=self.child.identity if self.child else None, tooling=self.tooling)
        if not result.success:
            raise RuntimeFailure("offline snapshot failed: " + "; ".join(item.message for item in result.failures))
        for failure in result.failures:
            print(f"WARN: optional snapshot mirror: {failure.message}", flush=True)
        return [str(path) for path in result.paths]

    def execute(self, action, instance=None, world=None, operation_id=None, expected_generation=None):
        operation_id = operation_id or str(uuid.uuid4())
        if action == "status":
            return {"code": 0, "status": self.status()}
        if not self.mutation.acquire(blocking=False):
            return {"code": 3, "message": "mutation busy", "status": self.status()}
        try:
            if expected_generation is not None and expected_generation != (self.prepared.generation if self.prepared else None):
                return {"code": 2, "message": "console generation changed", "status": self.status()}
            if operation_id in self._results:
                if self._operation_requests[operation_id] != (action, instance, world):
                    return {"code": 2, "message": "operation ID was used for a different request", "status": self.status()}
                return self._results[operation_id]
            self.operation_id = operation_id
            self.failure = None
            code, message = 0, "completed"
            try:
                if action != "stop":
                    reject_backup_environment()
                if action == "run":
                    self._initial_start(instance, world)
                    message = "ready"
                elif action == "switch":
                    message = self._switch(instance, world)
                    if self.phase in ("BACKUP_FAILED", "FAILED", "SWITCH_FAILED_RECOVERED"):
                        code = 1
                elif action == "stop":
                    self._stop()
                    self.finished.set()
                    message = "stopped"
                elif action == "backup":
                    message = self._backup(instance)
                else:
                    raise VerificationError("unsupported lifecycle action")
            except LeaseBusy as error:
                code, message = 3, str(error)
            except (VerificationError, ProcessSafetyError) as error:
                code, message = 2, str(error)
                if action == "run" and self.child is not None:
                    try:
                        self._stop()
                    except (OSError, ProcessSafetyError, RuntimeFailure) as stopping:
                        message += f"; startup cleanup: {stopping}"
                if self.child is not None and self.phase not in ("RUNNING", "SWITCH_FAILED_RECOVERED"):
                    self._publish("RECOVERY_REQUIRED")
            except (RuntimeFailure, OSError) as error:
                code, message = 1, str(error)
                if action == "run" and isinstance(error, RuntimeFailure) and self.child is not None and self.child.poll() is None:
                    try:
                        self._stop()
                    except (OSError, ProcessSafetyError, RuntimeFailure) as stopping:
                        message += f"; startup cleanup: {stopping}"
                if self.child is not None:
                    if self.child.poll() is None:
                        self._publish("RECOVERY_REQUIRED")
                    else:
                        child_code = self.child.poll()
                        self.child.close()
                        self.child = None
                        self._publish("FAILED")
                        if action == "run":
                            self.exit_code = child_code
                else:
                    self._publish("FAILED")
            if code:
                if self.failure is None:
                    self.failure = message if isinstance(message, str) else str(message)
            if action == "run" and code and self.child is None:
                if self.exit_code == 0:
                    self.exit_code = code
                self.finished.set()
            self._release_unused()
            self._publish()
            result = {"code": code, "message": message, "status": self.status()}
            self._results[operation_id] = result
            self._operation_requests[operation_id] = (action, instance, world)
            while len(self._results) > 64:
                oldest = next(iter(self._results))
                del self._results[oldest]
                del self._operation_requests[oldest]
            return result
        finally:
            self.mutation.release()

    def console(self, line, generation):
        if line == "stop":
            if generation != (self.prepared.generation if self.prepared else None):
                return False
            return self.execute("stop", expected_generation=generation)["code"] == 0
        if not self.mutation.acquire(blocking=False):
            return False
        try:
            with self.console_lock:
                if (self.phase not in ("RUNNING", "SWITCH_FAILED_RECOVERED") or self.child is None
                        or generation != self.prepared.generation):
                    return False
                self.child.send(line)
                return True
        finally:
            self.mutation.release()

    def monitor(self):
        if self.finished.is_set() or not self.mutation.acquire(blocking=False):
            return
        try:
            if self.child is not None:
                code = self.child.poll()
                if code is not None:
                    self.child.close()
                    self.child = None
                    self.exit_code = code
                    self._publish("STOPPED" if code == 0 else "FAILED")
                    self.finished.set()
        finally:
            self.mutation.release()

    def close(self):
        if self.child is not None and self.child.poll() is None:
            raise ProcessSafetyError("cannot release owner while a child is alive")
        if self.child is not None:
            self.child.close()
            self.child = None
        for lease in self.root_leases.values():
            lease.close()
        self.root_leases.clear()
        if self.deployment_lease is not None:
            self.deployment_lease.close()


MAX_REQUEST = 8192


class ControlServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = False
    # server_close joins the bounded request threads: stop must publish/flush
    # its result before the background owner can exit with finished set.
    daemon_threads = False
    request_queue_size = 8

    def __init__(self, owner):
        self.owner = owner
        self.token = secrets.token_urlsafe(32)
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1", 0), ControlHandler)
        self.record = {"schema_version": 1, "port": self.server_address[1], "token": self.token,
                       "owner": owner.owner_identity, "owner_generation": owner.owner_generation}
        atomic_json(owner.control_dir / "ipc.json", self.record)
        protect(owner.control_dir / "ipc.json")

    def process_request(self, connection, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(connection)
            return
        try:
            super().process_request(connection, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, connection, address):
        try:
            super().process_request_thread(connection, address)
        finally:
            self.slots.release()


class ControlHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            payload = self.rfile.readline(MAX_REQUEST + 1)
            if len(payload) > MAX_REQUEST or not payload.endswith(b"\n"):
                raise ValueError("bounded newline JSON request required")
            document = json.loads(payload)
            expected = {"token", "action", "instance", "world", "operation_id"}
            if not isinstance(document, dict) or set(document) != expected:
                raise ValueError("invalid lifecycle request keys")
            if not isinstance(document["token"], str) or not secrets.compare_digest(document["token"], self.server.token):
                raise ValueError("unauthorized lifecycle request")
            if document["action"] not in {"status", "stop", "switch", "backup"}:
                raise ValueError("unsupported lifecycle action")
            if not isinstance(document["operation_id"], str) or str(uuid.UUID(document["operation_id"])) != document["operation_id"]:
                raise ValueError("operation ID must be a canonical UUID")
            for key in ("instance", "world"):
                if document[key] is not None and (not isinstance(document[key], str) or len(document[key]) > 255):
                    raise ValueError(f"invalid {key}")
            result = self.server.owner.execute(document["action"], document["instance"],
                                               document["world"], document["operation_id"])
        except (ValueError, OSError, TypeError) as error:
            result = {"code": 2, "message": str(error)}
        try:
            self.wfile.write((json.dumps(result) + "\n").encode("utf-8"))
        except OSError:
            pass  # The completed operation stays inspectable/retryable by ID.


def request(deployment, action, instance=None, world=None, operation_id=None, *, deadline=None):
    from instance_context import read_json
    record = read_json(deployment.control_dir / "ipc.json")
    if (not isinstance(record, dict) or set(record) != {"schema_version", "port", "token", "owner", "owner_generation"}
            or record["schema_version"] != 1 or type(record["port"]) is not int
            or not 1 <= record["port"] <= 65535 or not isinstance(record["token"], str)):
        raise ProcessSafetyError("invalid owner IPC record")
    if not alive(record["owner"]):
        raise ProcessSafetyError("owner is no longer alive; inspect status and launch evidence before starting")
    state = read_json(deployment.control_dir / "state.json")
    if (not isinstance(state, dict) or state.get("owner") != record["owner"] or
            state.get("owner_generation") != record["owner_generation"] or
            state.get("deployment_id") != deployment.deployment_id):
        raise ProcessSafetyError("owner state/IPC does not match the selected deployment")
    timeout = 3 * (deployment.timeouts.stop + deployment.timeouts.ready) + deployment.timeouts.announce + 60
    def remaining(limit):
        if deadline is None:
            return limit
        value = deadline - time.monotonic()
        if value <= 0:
            raise TimeoutError("owner readiness deadline expired")
        return min(limit, value)

    with socket.create_connection(("127.0.0.1", record["port"]), timeout=remaining(5)) as connection:
        connection.settimeout(remaining(timeout))
        payload = {"token": record["token"], "action": action, "instance": instance,
                   "world": world, "operation_id": operation_id or str(uuid.uuid4())}
        connection.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        # Each receive observes the same deadline, including a peer that drips
        # bytes without ever completing a response.
        response = bytearray()
        while len(response) < 1024 * 1024 and not response.endswith(b"\n"):
            connection.settimeout(remaining(timeout))
            block = connection.recv(min(65536, 1024 * 1024 - len(response)))
            if not block:
                break
            response.extend(block)
    if not response.endswith(b"\n"):
        raise ProcessSafetyError("owner response incomplete; inspect operation status")
    result = json.loads(response)
    if not isinstance(result, dict) or type(result.get("code")) is not int:
        raise ProcessSafetyError("invalid owner response")
    if "status" in result and (not isinstance(result["status"], dict) or
                               result["status"].get("owner") != record["owner"] or
                               result["status"].get("owner_generation") != record["owner_generation"] or
                               result["status"].get("deployment_id") != deployment.deployment_id):
        raise ProcessSafetyError("owner response identity changed")
    return result
