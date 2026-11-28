"""One serialized lifecycle owner, with explicit stop/snapshot/start ordering."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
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

from instance_context import load_deployment
from instance_process import (Lease, LeaseBusy, ProcessSafetyError, alive, atomic_json,
                              deployment_lease_path, ensure_previous_exited, launch,
                              process_identity, root_lease_path)
from instance_private import private_directory, protect
from verify_runtime import VerificationError, read_lock, verify


class RuntimeFailure(RuntimeError):
    def __init__(self, message, child_code=None):
        super().__init__(message)
        self.child_code = child_code


def _integer_env(name, default, minimum=0):
    try:
        value = int(os.environ.get(name, default))
    except ValueError as error:
        raise VerificationError(f"{name} must be an integer") from error
    if value < minimum:
        raise VerificationError(f"{name} must be at least {minimum}")
    return value


def _backup_options(managed):
    if managed:
        for name in ("ALLOW_ONLINE", "SETTINGS_DIR", "BACKUP_ROOT", "BACKUP_TARGETS"):
            if os.environ.get(name) not in (None, "", "0"):
                raise VerificationError(f"catalog backup refuses {name} override")
    return {"keep": _integer_env("KEEP", 5, 1),
            "require_all": os.environ.get("BACKUP_REQUIRE_ALL", "0") == "1"}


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
    if (context.managed and major != context.java_major) or (not context.managed and major < context.java_major):
        raise VerificationError(f"selected Java major {major} differs from required {context.java_major}")


@dataclass(frozen=True)
class Prepared:
    context: object
    argv: tuple
    generation: str
    critical: str | None
    provenance: object | None
    selected_properties: Path | None


def preflight(context, owned=None, check_endpoints=True):
    """Read-only exact context/runtime/config/save/Java/backup preflight."""
    from instance_backup import capture_context_provenance, snapshot_request, validate_request
    from instance_inspect import assert_no_foreign_game
    from paper_profile import validate_semantics
    from select_resource_pack import select

    assert_no_foreign_game((context,), owned=owned)
    if context.managed:
        from instance_guard import registered_context
        registered = registered_context(context.data_dir)
        if registered is None or (registered.deployment_id, registered.instance_id) != (context.deployment_id, context.instance_id):
            raise VerificationError("catalog instance must be adopted offline with serverctl adopt before startup")
    _runtime(context)
    _java(context)
    critical = validate_semantics(context).critical_sha256 if context.managed else None
    # Native omitted-world/no-policy legacy mode must retain first boot behavior.
    _, _, _, projection = select(context.repository,
                                  context.world if context.explicit_world or (
                                      context.managed and "resource_packs" in context.settings_document) else None,
                                  check=context.managed or "resource_packs" in context.settings_document,
                                  server_dir=context.data_dir,
                                  settings_path=context.settings_path,
                                  output_path=context.generated_properties_path)
    argv = [context.java, *context.jvm_args, "-jar", "paper-server.jar"]
    if context.world is not None:
        argv.extend(("--world", context.world))
    if projection is not None:
        argv.extend(("--config", str(projection)))
    generation = str(uuid.uuid4())
    provenance = None
    if context.managed:
        _backup_options(True)
        provenance = capture_context_provenance(context, generation=generation, argv=argv,
                                                implementation_revision=implementation_revision(context.repository))
        validate_request(snapshot_request(context, provenance))
    if check_endpoints and context.managed:
        from instance_readiness import assert_endpoints_available
        assert_endpoints_available(context, owned)
    return Prepared(context, tuple(argv), generation, critical, provenance, projection)


def implementation_revision(repository):
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repository,
                                capture_output=True, text=True, timeout=10,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40,64}", result.stdout.strip()):
            return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    # Installed exports need a reproducible implementation identity too.
    return "sha256:" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


class Services:
    """Production effects; tests replace policy effects, retaining real children."""

    def prepare(self, deployment, instance, world, owned=None):
        fresh = load_deployment(deployment.repository, deployment.catalog_path)
        context = fresh.select(instance, world)
        if context.control_dir != deployment.control_dir or context.deployment_id != deployment.deployment_id:
            raise VerificationError("deployment ownership changed; restart the owner explicitly")
        return preflight(context, owned)

    def revalidate(self, prepared, owned=None):
        previous = prepared.context
        fresh = load_deployment(previous.repository, previous.catalog_path)
        context = fresh.select(previous.instance_id, previous.world if previous.managed or previous.explicit_world else None)
        context = replace(context, explicit_world=previous.explicit_world)
        if (context.data_dir, context.control_dir, context.deployment_id, context.world) != (
                previous.data_dir, previous.control_dir, previous.deployment_id, previous.world):
            raise VerificationError("instance ownership or selected save changed after preflight")
        current = preflight(context, owned)
        if current.argv != prepared.argv or current.critical != prepared.critical:
            raise VerificationError("launch-critical inputs changed after preflight")
        if prepared.provenance is not None and current.provenance.files != prepared.provenance.files:
            raise VerificationError("captured profile/settings/provenance changed; explicit recovery required")

    def endpoints_free(self, context):
        if not context.managed:
            return
        from instance_readiness import assert_endpoints_free
        assert_endpoints_free(context)

    def bind(self, context):
        from instance_guard import bind_identity, registered_context
        if context.managed and registered_context(context.data_dir) is None:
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
        select(context.repository, context.world if context.explicit_world or (
                   context.managed and "resource_packs" in context.settings_document) else None,
               server_dir=context.data_dir, settings_path=context.settings_path,
               output_path=context.generated_properties_path)
        return launch(prepared.argv, context.data_dir, leases,
                      context.control_dir / "launch.json",
                      evidence_paths=(context.data_dir / ".instance-control/launch.json",),
                      generation=prepared.generation)

    def readiness(self, context, child):
        if not context.managed:
            return LegacyStarted(child)
        from instance_readiness import Readiness
        return Readiness(context, child.identity)

    def snapshot(self, prepared, lease, required=False, cold=False):
        context = prepared.context
        interval = 0 if required else _integer_env("BACKUP_MIN_INTERVAL", 60 if cold else 0)
        if context.managed:
            from instance_backup import capture_context_provenance, create_snapshot, snapshot_request
            provenance = prepared.provenance
            if cold:
                provenance = capture_context_provenance(context, generation=None, argv=prepared.argv,
                                                        implementation_revision=implementation_revision(context.repository))
            result = create_snapshot(snapshot_request(context, provenance),
                                     required=required, min_interval=interval,
                                     **_backup_options(True))
            if not result.success:
                raise RuntimeFailure("required snapshot failed: " + "; ".join(item.message for item in result.failures))
            for failure in result.failures:
                print(f"WARN: optional snapshot mirror: {failure.message}", flush=True)
            return [str(path) for path in result.paths]
        from instance_legacy_backup import legacy_backup
        if legacy_backup(context, lease, min_interval=interval):
            raise RuntimeFailure("legacy offline snapshot failed")
        return []

    def validate_snapshot(self, prepared):
        """Refuse an unsafe outgoing destination before interrupting gameplay."""
        from instance_backup import snapshot_request, validate_request
        _backup_options(True)
        validate_request(snapshot_request(prepared.context, prepared.provenance))


class LegacyStarted:
    """Legacy launch preserves native startup; this is not catalog readiness."""

    def __init__(self, child):
        self.child = child

    def feed(self, line):
        pass

    def ready(self):
        return self.child.poll() is None


class Owner:
    """Own one deployment lease and serialize all mutations, including console."""

    def __init__(self, deployment, services=None, foreground=False):
        self.deployment = deployment
        self.services = services or Services()
        self.foreground = foreground
        self.control_dir = deployment.control_dir
        self.owner_identity = process_identity(os.getpid())
        self.owner_generation = str(uuid.uuid4())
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
                "owner": self.owner_identity, "phase": self.phase,
                "instance": self.prepared.context.instance_id if self.prepared else None,
                "world": self.prepared.context.world if self.prepared else None,
                "child": self.child.identity if self.child else None,
                "generation": self.prepared.generation if self.prepared else None,
                "target": self.target, "operation_id": self.operation_id,
                "last_failure": self.failure, "last_snapshot": self.last_snapshot}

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
        if os.environ.get("ASP_SKIP_BACKUP", "0") != "1":
            try:
                self.services.snapshot(prepared, self._lease(context), cold=True)
            except (OSError, VerificationError, ProcessSafetyError, RuntimeFailure) as error:
                print(f"WARN: pre-start backup failed: {error}; starting the server anyway.", flush=True)
        self._start(prepared)

    def _switch(self, instance, world):
        if self.deployment.catalog_path is None:
            raise VerificationError("automatic switch requires explicit catalog adoption; stop/select/start remains available")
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
        context = self.deployment.select(instance, for_start=False)
        if self.child is not None and context.data_dir == self.prepared.context.data_dir:
            raise VerificationError("stop the selected instance before backup")
        self._reserve(context)
        from instance_inspect import assert_no_foreign_game
        assert_no_foreign_game(tuple(self.deployment.instances.values()), self.child.identity if self.child else None)
        if context.managed:
            from instance_backup import capture_context_provenance, create_snapshot, snapshot_request
            from select_resource_pack import read_properties
            from dataclasses import replace
            world = read_properties(context.data_dir / "server.properties").get("level-name", "world")
            context = replace(context, world=world)
            argv = (context.java, *context.jvm_args, "-jar", "paper-server.jar", "--world", world)
            provenance = capture_context_provenance(context, generation=None, argv=argv,
                                                    implementation_revision=implementation_revision(context.repository))
            result = create_snapshot(snapshot_request(context, provenance), **_backup_options(True))
            if not result.success:
                raise RuntimeFailure("offline snapshot failed")
            return [str(path) for path in result.paths]
        from instance_legacy_backup import legacy_backup
        if legacy_backup(context, self._lease(context)):
            raise RuntimeFailure("legacy offline snapshot failed")
        return []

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
                        if action == "run" and self.prepared and not self.prepared.context.managed:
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


def request(deployment, action, instance=None, world=None, operation_id=None):
    from instance_context import read_json
    record = read_json(deployment.control_dir / "ipc.json")
    if (not isinstance(record, dict) or set(record) != {"schema_version", "port", "token", "owner", "owner_generation"}
            or record["schema_version"] != 1 or type(record["port"]) is not int
            or not 1 <= record["port"] <= 65535 or not isinstance(record["token"], str)):
        raise ProcessSafetyError("invalid owner IPC record")
    if not alive(record["owner"]):
        raise ProcessSafetyError("owner is no longer alive; inspect status and launch evidence before starting")
    timeout = 3 * (deployment.timeouts.stop + deployment.timeouts.ready) + deployment.timeouts.announce + 60
    with socket.create_connection(("127.0.0.1", record["port"]), timeout=5) as connection:
        connection.settimeout(timeout)
        payload = {"token": record["token"], "action": action, "instance": instance,
                   "world": world, "operation_id": operation_id or str(uuid.uuid4())}
        connection.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        with connection.makefile("rb") as stream:
            response = stream.readline(1024 * 1024)
    if not response.endswith(b"\n"):
        raise ProcessSafetyError("owner response incomplete; inspect operation status")
    return json.loads(response)
