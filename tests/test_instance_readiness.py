"""Real disposable TCP/UDP peers prove protocol and listener ownership gates."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_readiness as readiness
from tests import scratch
from tests.test_instance_context import fixture, fixture_plan, write_json
from instance_context import Endpoint, EntryContract, load_deployment
from instance_process import ProcessSafetyError, process_identity
from verify_runtime import VerificationError


# This peer deliberately implements its own framing rather than importing the
# production encoder. It requires PROXY v2, then a real status handshake/request.
PEER = r'''
import json, os, socket, struct, sys, threading, time
host, mode = sys.argv[1:]
family = socket.AF_INET6 if ":" in host else socket.AF_INET
java = socket.socket(family, socket.SOCK_STREAM)
signal = socket.socket(family, socket.SOCK_STREAM)
media = socket.socket(family, socket.SOCK_DGRAM)
for channel in (java, signal, media):
    channel.bind((host, 0))
java.listen()
signal.listen()
def read(channel, count):
    result = b""
    while len(result) < count:
        piece = channel.recv(count-len(result))
        if not piece:
            raise ValueError("EOF")
        result += piece
    return result
def varint(channel):
    result = 0
    for index in range(5):
        byte = read(channel, 1)[0]
        result |= (byte & 127) << (7 * index)
        if byte < 128:
            return result
    raise ValueError("large VarInt")
def encode(number):
    result = bytearray()
    while number >= 128:
        result.append((number & 127) | 128)
        number >>= 7
    result.append(number)
    return bytes(result)
def serve():
    while True:
        try:
            client, _ = java.accept()
        except OSError:
            return
        with client:
            client.settimeout(2)
            try:
                header = read(client, 16)
                assert header[:12] == b"\r\n\r\n\x00\r\nQUIT\n"
                assert header[12] == 0x21
                assert header[13] == (0x21 if family == socket.AF_INET6 else 0x11)
                length = int.from_bytes(header[14:], "big")
                assert length == (36 if family == socket.AF_INET6 else 12)
                addresses = read(client, length)
                assert int.from_bytes(addresses[-2:], "big") == java.getsockname()[1]
                handshake = read(client, varint(client))
                assert handshake[0] == 0 and handshake[-1] == 1
                assert read(client, varint(client)) == b"\x00"
                if mode == "malformed":
                    client.sendall(b"\x03\x00\x01{")
                    continue
                if mode == "oversized":
                    client.sendall(encode(2 * 1024 * 1024))
                    continue
                if mode == "trickle":
                    client.sendall(b"\x64")
                    for _ in range(100):
                        client.sendall(b"\x00")
                        time.sleep(0.025)
                    continue
                if mode == "invalid-shape":
                    payload = b'{"version":"wrong"}'
                else:
                    payload = json.dumps({"version":{"name":"helper","protocol":999},
                                          "players":{"online":0,"max":20},
                                          "description":{"text":"test peer"}}).encode()
                packet = b"\x00" + encode(len(payload)) + payload
                client.sendall(encode(len(packet)) + packet)
            except (OSError, ValueError, AssertionError):
                pass
threading.Thread(target=serve, daemon=True).start()
print(json.dumps({"pid":os.getpid(), "java":java.getsockname()[1], "signal":signal.getsockname()[1],
                  "media":media.getsockname()[1]}), flush=True)
for line in sys.stdin:
    if line.strip() == "quit":
        break
'''


PAPER_DONE = '[12:00:00] [Server thread/INFO]: Done (1.234s)! For help, type "help"'
GEYSER_DONE = '[12:00:00] [Geyser-Spigot-1/INFO]: [Geyser-Spigot] Done (0.123s)! Run /geyser help for help!'


class InstanceReadinessTests(unittest.TestCase):
    def peer(self, host="127.0.0.1", mode="valid"):
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        process = subprocess.Popen([sys.executable, "-B", "-u", "-c", PEER, host, mode],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, **kwargs)

        def close():
            if process.poll() is None:
                process.stdin.write("quit\n")
                process.stdin.flush()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()  # Only the disposable test peer, never game/runtime state.
                process.wait(timeout=5)
            process.stdin.close()
            process.stdout.close()
            process.stderr.close()

        self.addCleanup(close)
        line = process.stdout.readline()
        if not line:
            self.fail("disposable listener peer failed: " + process.stderr.read())
        ports = json.loads(line)
        root = self.enterContext(scratch.directory("readiness-semantics-"))
        catalog = fixture(root, render_native=False)
        catalog["entry"].update(java_target=str(Endpoint(host, ports["java"])),
                                signalling_target=str(Endpoint(host, ports["signal"])),
                                media_target=str(Endpoint(host, ports["media"])))
        write_json(root / "settings/instances.json", catalog)
        if ":" in host:
            path = root / "config/plugins/Geyser-Spigot/config.yml"
            path.write_bytes(path.read_bytes().replace(b"address: 0.0.0.0", b'address: "::"'))
            lock_path = root / "config.lock.json"
            lock = json.loads(lock_path.read_bytes())
            next(item for item in lock["files"] if item["path"] == "plugins/Geyser-Spigot/config.yml")["sha256"] = \
                hashlib.sha256(path.read_bytes()).hexdigest()
            write_json(lock_path, lock)
        selected = load_deployment(root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        context = load_deployment(root).select()
        self.assertFalse(context.admission_path.exists())
        # Some Windows Python shims spawn the interpreter as their child. The
        # actual socket owner must remain the authority for these native tests.
        identity = process_identity(ports["pid"])
        self.assertIsNotNone(identity)
        return context, identity, process

    def observer(self, context, identity):
        result = readiness.Readiness(context, identity)
        result.feed(PAPER_DONE)
        result.feed(GEYSER_DONE)
        return result

    def test_current_logs_owned_native_listeners_and_proxy_status_are_all_required(self):
        context, identity, _ = self.peer()
        observer = readiness.Readiness(context, identity)
        self.assertFalse(observer.ready())
        observer.feed(PAPER_DONE)
        self.assertFalse(observer.ready())
        observer.feed(GEYSER_DONE)
        self.assertTrue(observer.ready())
        self.assertTrue(readiness.minecraft_status(context.entry.java_target))
        with self.assertRaisesRegex(ProcessSafetyError, "already occupied"):
            readiness.assert_endpoints_free(context)

    def test_ipv6_native_tcp_and_udp_tables_and_proxy_header(self):
        if not socket.has_ipv6:
            self.skipTest("IPv6 unavailable")
        try:
            with socket.socket(socket.AF_INET6) as probe:
                probe.bind(("::1", 0))
        except OSError as error:
            self.skipTest(f"IPv6 loopback unavailable: {error}")
        context, identity, _ = self.peer("::1")
        self.assertTrue(self.observer(context, identity).ready())

    def test_other_process_listeners_do_not_satisfy_matching_ready_logs(self):
        context, _, _ = self.peer()
        observer = self.observer(context, process_identity(os.getpid()))
        with self.assertRaisesRegex(ProcessSafetyError, "does not belong"):
            observer.ready()

    def test_preflight_accepts_only_outgoing_child_listeners(self):
        context, identity, _ = self.peer()
        readiness.assert_endpoints_available(context, identity)
        with self.assertRaisesRegex(ProcessSafetyError, "another process"):
            readiness.assert_endpoints_available(context, process_identity(os.getpid()))
        with self.assertRaisesRegex(ProcessSafetyError, "identity changed"):
            readiness.assert_endpoints_available(context, {**identity, "created": "stale"})

    def test_preflight_refuses_foreign_media_even_while_outgoing_java_is_owned(self):
        context, identity, _ = self.peer()
        foreign, _, _ = self.peer()
        context = replace(context, entry=EntryContract(context.entry.java_target, context.entry.signalling_target,
                                      foreign.entry.media_target, context.entry.geyser_advertise_address))
        with self.assertRaisesRegex(ProcessSafetyError, "another process"):
            readiness.assert_endpoints_available(context, identity)

    def test_stale_creation_identity_and_exited_child_never_become_ready(self):
        context, identity, process = self.peer()
        observer = self.observer(context, {**identity, "created": "stale"})
        self.assertFalse(observer.ready())
        process.stdin.write("quit\n")
        process.stdin.flush()
        process.wait(timeout=5)
        self.assertFalse(self.observer(context, identity).ready())
        readiness.assert_endpoints_free(context)

    def test_prior_generation_log_state_cannot_satisfy_a_new_observer(self):
        context, identity, _ = self.peer()
        self.assertTrue(self.observer(context, identity).ready())
        self.assertFalse(readiness.Readiness(context, identity).ready())

    def test_chat_wrong_logger_and_multiline_log_injection_do_not_mark_ready(self):
        context, identity, _ = self.peer()
        for line in (PAPER_DONE.replace("Server thread", "Async Chat Thread"),
                     '[12:00:00] [Server thread/INFO]: <player> Done (1.234s)!',
                     '[12:00:00] [Server thread/INFO]: [OtherPlugin] Done (1.2s)!',
                     PAPER_DONE + "\n" + GEYSER_DONE):
            with self.subTest(line=line):
                observer = readiness.Readiness(context, identity)
                observer.feed(line)
                self.assertFalse(observer.ready())
        observer = readiness.Readiness(context, identity)
        observer.feed(PAPER_DONE)
        observer.feed(GEYSER_DONE.replace("[Geyser-Spigot]", "[OtherPlugin]"))
        self.assertFalse(observer.ready())

    def test_geyser_failure_and_server_stop_latch_failure(self):
        context, identity, _ = self.peer()
        for line in ('[12:00:00] [Server thread/ERROR]: [Geyser-Spigot] Could not start signalling',
                     '[12:00:00] [Server thread/INFO]: Stopping server'):
            observer = self.observer(context, identity)
            observer.feed(line)
            with self.assertRaises(VerificationError):
                observer.ready()

    def test_port_open_with_malformed_large_or_nonminecraft_response_is_not_ready(self):
        for mode in ("malformed", "oversized", "invalid-shape"):
            with self.subTest(mode=mode):
                context, identity, _ = self.peer(mode=mode)
                self.assertFalse(self.observer(context, identity).ready())

    def test_missing_udp_media_is_not_ready_even_with_valid_java_status(self):
        context, identity, _ = self.peer()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            missing = probe.getsockname()[1]
        entry = context.entry
        observer = self.observer(context, identity)
        observer.context = replace(context, entry=EntryContract(entry.java_target, entry.signalling_target,
                                      Endpoint("127.0.0.1", missing), entry.geyser_advertise_address))
        self.assertFalse(observer.ready())

    def test_inaccessible_process_or_listener_evidence_fails_closed(self):
        context, identity, _ = self.peer()
        observer = self.observer(context, identity)
        with patch.object(readiness, "listeners", side_effect=ProcessSafetyError("access denied")):
            with self.assertRaisesRegex(ProcessSafetyError, "access denied"):
                observer.ready()
            with self.assertRaisesRegex(ProcessSafetyError, "access denied"):
                readiness.assert_endpoints_free(context)
        with patch.object(readiness, "alive", side_effect=ProcessSafetyError("identity inaccessible")):
            with self.assertRaisesRegex(ProcessSafetyError, "identity inaccessible"):
                observer.ready()

    def test_unsupported_installed_contract_refuses_before_native_probe(self):
        context, identity, _ = self.peer()
        path = context.data_dir / "plugins/Geyser-Spigot/config.yml"
        path.write_bytes(path.read_bytes().replace(b"transport: nethernet", b"transport: raknet"))
        with patch.object(readiness, "listeners") as listeners, \
                self.assertRaisesRegex(VerificationError, "transport"):
            readiness.Readiness(context, identity)
        listeners.assert_not_called()

    def test_identity_is_rechecked_after_status_exchange(self):
        context, identity, _ = self.peer()
        observer = self.observer(context, identity)
        original = readiness.minecraft_status

        def replace_generation(endpoint):
            self.assertTrue(original(endpoint))
            observer.child_identity["created"] = "replaced-during-probe"
            return True

        with patch.object(readiness, "minecraft_status", side_effect=replace_generation):
            self.assertFalse(observer.ready())

    def test_slow_status_stream_cannot_extend_the_operation_deadline(self):
        context, _, _ = self.peer(mode="trickle")
        started = time.monotonic()
        self.assertFalse(readiness.minecraft_status(context.entry.java_target, timeout=0.15))
        self.assertLess(time.monotonic() - started, 1.0)


if __name__ == "__main__":
    unittest.main()
