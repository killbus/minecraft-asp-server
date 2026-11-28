"""Generation-local Paper/Geyser readiness and native listener ownership.

The adapter becomes production-eligible only through reviewed native admission.
Tests use disposable protocol peers; they do not admit a Paper/Geyser build.
"""

from dataclasses import dataclass
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import struct
import sys
import time

from instance_context import READINESS_ADAPTER
from instance_process import ProcessSafetyError, alive
from verify_runtime import VerificationError, unique_json_object


PROXY_SIGNATURE = b"\r\n\r\n\x00\r\nQUIT\n"
MAX_PACKET = 1024 * 1024
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PAPER_DONE = re.compile(r'^\[[^\]\r\n]+\] \[Server thread/INFO\]: Done \([0-9.,]+s\)!.*$')
GEYSER_LOG = re.compile(r'^\[[^\]\r\n]+\] \[[^\]\r\n]+/(INFO|WARN|ERROR|SEVERE)\]: \[Geyser-Spigot\] (.*)$')
GEYSER_DONE = re.compile(r'^Done \([0-9.,]+s\)! Run /geyser help for help!.*$')


@dataclass(frozen=True)
class Listener:
    protocol: str
    address: str
    port: int
    pid: int | None = None
    inode: str | None = None


def _matches(listener, endpoint):
    address, target = ipaddress.ip_address(listener.address), ipaddress.ip_address(endpoint.host)
    if listener.port != endpoint.port:
        return False
    if address == target:
        return True
    if address.is_unspecified:
        # An IPv6 wildcard may be dual-stack. Without its socket option evidence,
        # treating it as occupied is safer than authorizing a conflicting start.
        return address.version == target.version or address.version == 6
    if address.version == 6 and address.ipv4_mapped is not None:
        return address.ipv4_mapped == target
    return False


def _linux_address(encoded):
    raw = bytes.fromhex(encoded)
    if len(raw) == 4:
        return socket.inet_ntop(socket.AF_INET, raw[::-1] if sys.byteorder == "little" else raw)
    if len(raw) == 16:
        if sys.byteorder == "little":
            raw = b"".join(raw[index:index + 4][::-1] for index in range(0, 16, 4))
        return socket.inet_ntop(socket.AF_INET6, raw)
    raise ValueError("invalid proc socket address")


def _linux_listeners():
    listeners = []
    for protocol, filename in (("tcp", "tcp"), ("tcp", "tcp6"), ("udp", "udp"), ("udp", "udp6")):
        path = Path("/proc/net") / filename
        try:
            lines = path.read_text(encoding="ascii").splitlines()
        except FileNotFoundError:
            if filename.endswith("6") and not socket.has_ipv6:
                continue
            raise ProcessSafetyError(f"listener ownership table is unavailable: {path}")
        except OSError as error:
            raise ProcessSafetyError(f"cannot inspect listener table {path}: {error}") from error
        try:
            for line in lines[1:]:
                fields = line.split()
                if not fields:
                    continue
                if protocol == "tcp" and fields[3] != "0A":
                    continue
                address, port = fields[1].split(":")
                listeners.append(Listener(protocol, _linux_address(address), int(port, 16), inode=fields[9]))
        except (ValueError, IndexError, OSError) as error:
            raise ProcessSafetyError(f"cannot decode listener evidence {path}: {error}") from error
    return listeners


def _linux_owned_inodes(pid):
    try:
        found = set()
        directory = Path(f"/proc/{pid}/fd")
        for descriptor in directory.iterdir():
            try:
                target = os.readlink(descriptor)
            except FileNotFoundError:
                continue  # A normal close raced directory iteration.
            match = re.fullmatch(r"socket:\[([0-9]+)\]", target)
            if match:
                found.add(match.group(1))
        return found
    except OSError as error:
        raise ProcessSafetyError(f"cannot inspect child socket ownership: {error}") from error


def _windows_listeners():
    """IP Helper owner-PID tables; no shell parsing, process guessing, or psutil."""
    import ctypes as C
    from ctypes import wintypes as W

    class TCP4(C.Structure):
        _fields_ = [(name, W.DWORD) for name in ("state", "local", "port", "remote", "remoteport", "pid")]

    class UDP4(C.Structure):
        _fields_ = [(name, W.DWORD) for name in ("local", "port", "pid")]

    class TCP6(C.Structure):
        _fields_ = [("local", W.BYTE * 16), ("scope", W.DWORD), ("port", W.DWORD),
                    ("remote", W.BYTE * 16), ("remotescope", W.DWORD), ("remoteport", W.DWORD),
                    ("state", W.DWORD), ("pid", W.DWORD)]

    class UDP6(C.Structure):
        _fields_ = [("local", W.BYTE * 16), ("scope", W.DWORD), ("port", W.DWORD), ("pid", W.DWORD)]

    library = C.WinDLL("iphlpapi", use_last_error=True)
    listeners = []
    for protocol, name, table_class, family, row_type in (
            ("tcp", "GetExtendedTcpTable", 3, socket.AF_INET, TCP4),
            ("tcp", "GetExtendedTcpTable", 3, socket.AF_INET6, TCP6),
            ("udp", "GetExtendedUdpTable", 1, socket.AF_INET, UDP4),
            ("udp", "GetExtendedUdpTable", 1, socket.AF_INET6, UDP6)):
        function = getattr(library, name)
        function.argtypes = [C.c_void_p, C.POINTER(W.DWORD), W.BOOL, W.ULONG, C.c_int, W.ULONG]
        function.restype = W.DWORD
        size = W.DWORD(32 * 1024)
        for _ in range(4):
            buffer = C.create_string_buffer(size.value)
            result = function(buffer, C.byref(size), False, family, table_class, 0)
            if result == 122:  # ERROR_INSUFFICIENT_BUFFER: table grew during read.
                if size.value > 64 * 1024 * 1024:
                    raise ProcessSafetyError("listener table exceeds bounded buffer")
                continue
            if result:
                raise ProcessSafetyError(f"cannot inspect {protocol} listener ownership: Windows error {result}")
            count = W.DWORD.from_buffer_copy(buffer.raw[:4]).value
            width = C.sizeof(row_type)
            if 4 + count * width > len(buffer):
                raise ProcessSafetyError("truncated Windows listener ownership table")
            for index in range(count):
                row = row_type.from_buffer_copy(buffer.raw[4 + index * width:4 + (index + 1) * width])
                address = (int(row.local).to_bytes(4, "little") if family == socket.AF_INET else bytes(row.local))
                listeners.append(Listener(protocol, socket.inet_ntop(family, address),
                                          socket.ntohs(row.port & 0xFFFF), pid=int(row.pid)))
            break
        else:
            raise ProcessSafetyError("listener table kept changing during inspection")
    return listeners


def listeners():
    if os.name == "nt":
        return _windows_listeners()
    if sys.platform == "linux":
        return _linux_listeners()
    raise ProcessSafetyError("listener ownership supports Windows and Linux only")


def _endpoints(context):
    if context.entry is None:
        raise VerificationError("readiness requires an explicit direct-Paper entry contract")
    return (("tcp", context.entry.java_target), ("tcp", context.entry.signalling_target),
            ("udp", context.entry.media_target))


def assert_endpoints_free(context):
    """Refuse occupied game targets without touching the independent entry ports."""
    assert_endpoints_available(context)


def assert_endpoints_available(context, owned=None):
    """Before interruption, allow only listeners belonging to the outgoing child."""
    if owned is not None and not alive(owned):
        raise ProcessSafetyError("outgoing child identity changed during endpoint preflight")
    observed = listeners()
    inodes = _linux_owned_inodes(owned["pid"]) if owned is not None and sys.platform == "linux" else None
    for protocol, endpoint in _endpoints(context):
        for row in observed:
            if row.protocol != protocol or not _matches(row, endpoint):
                continue
            belongs = owned is not None and (row.inode in inodes if inodes is not None else row.pid == owned["pid"])
            if not belongs:
                raise ProcessSafetyError(f"game target is already occupied by another process: {protocol} {endpoint}")
    if owned is not None and not alive(owned):
        raise ProcessSafetyError("outgoing child identity changed during endpoint preflight")


def _owned_endpoints(context, identity):
    if not alive(identity):
        return False
    observed = listeners()
    inodes = _linux_owned_inodes(identity["pid"]) if sys.platform == "linux" else None
    for protocol, endpoint in _endpoints(context):
        matches = [row for row in observed if row.protocol == protocol and _matches(row, endpoint)]
        if not matches:
            return False
        for row in matches:
            owned = row.inode in inodes if inodes is not None else row.pid == identity["pid"]
            if not owned:
                raise ProcessSafetyError(f"game listener does not belong to the current child: {protocol} {endpoint}")
    return alive(identity)


def _varint(value):
    value &= 0xFFFFFFFF
    result = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        result.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(result)


def _receive(stream, count, deadline):
    result = bytearray()
    while len(result) < count:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Minecraft status exchange exceeded its deadline")
        stream.settimeout(remaining)
        chunk = stream.recv(count - len(result))
        if not chunk:
            raise ValueError("truncated Minecraft status packet")
        result.extend(chunk)
    return bytes(result)


def _receive_varint(stream, deadline):
    value = 0
    for index in range(5):
        byte = _receive(stream, 1, deadline)[0]
        if index == 4 and byte > 15:
            raise ValueError("Minecraft VarInt exceeds 32 bits")
        value |= (byte & 0x7F) << (index * 7)
        if not byte & 0x80:
            return value
    raise ValueError("oversized Minecraft VarInt")


def _decode_varint(payload, offset):
    value = 0
    for index in range(5):
        if offset >= len(payload):
            raise ValueError("truncated Minecraft status VarInt")
        byte, offset = payload[offset], offset + 1
        if index == 4 and byte > 15:
            raise ValueError("Minecraft VarInt exceeds 32 bits")
        value |= (byte & 0x7F) << (index * 7)
        if not byte & 0x80:
            return value, offset
    raise ValueError("oversized Minecraft VarInt")


def _proxy_header(stream):
    source, destination = stream.getsockname(), stream.getpeername()
    family = stream.family
    length, transport = (12, 0x11) if family == socket.AF_INET else (36, 0x21)
    return (PROXY_SIGNATURE + bytes((0x21, transport)) + struct.pack("!H", length)
            + socket.inet_pton(family, source[0]) + socket.inet_pton(family, destination[0])
            + struct.pack("!HH", source[1], destination[1]))


def minecraft_status(endpoint, timeout=1.0):
    """Bounded Java status exchange with the required PROXY v2 TCP header."""
    try:
        deadline = time.monotonic() + timeout
        with socket.create_connection((endpoint.host, endpoint.port), timeout=timeout) as stream:
            stream.settimeout(timeout)
            address = endpoint.host.encode("utf-8")
            # -1 is a status-only protocol probe, not a login compatibility claim.
            handshake = b"\x00" + _varint(-1) + _varint(len(address)) + address + struct.pack("!H", endpoint.port) + b"\x01"
            stream.sendall(_proxy_header(stream) + _varint(len(handshake)) + handshake + b"\x01\x00")
            length = _receive_varint(stream, deadline)
            if not 1 <= length <= MAX_PACKET:
                return False
            packet = _receive(stream, length, deadline)
            packet_id, offset = _decode_varint(packet, 0)
            json_length, offset = _decode_varint(packet, offset)
            if packet_id != 0 or json_length != len(packet) - offset:
                return False
            document = json.loads(packet[offset:].decode("utf-8"), object_pairs_hook=unique_json_object)
            if not isinstance(document, dict):
                return False
            version, players = document.get("version"), document.get("players")
            return (isinstance(version, dict) and isinstance(version.get("name"), str)
                    and type(version.get("protocol")) is int
                    and isinstance(players, dict) and type(players.get("max")) is int
                    and type(players.get("online")) is int
                    and players["max"] >= 0 and players["online"] >= 0
                    and isinstance(document.get("description"), (str, dict, list)))
    except (OSError, ValueError, UnicodeError, VerificationError, RecursionError):
        return False


class Readiness:
    """One instance per newly launched generation; feed only its owned stdout."""

    def __init__(self, context, child_identity):
        if (not context.managed or context.admission is None
                or context.admission.readiness_adapter != READINESS_ADAPTER):
            raise VerificationError("readiness requires the admitted Paper/Geyser adapter")
        _endpoints(context)
        self.context = context
        self.child_identity = dict(child_identity)
        self.paper_done = False
        self.geyser_done = False
        self.failure = None

    def feed(self, line):
        if not isinstance(line, str):
            raise VerificationError("readiness log input must be text from the current child")
        line = ANSI.sub("", line.rstrip("\r\n"))
        if len(line) > 16384 or "\n" in line or "\r" in line:
            return
        if PAPER_DONE.fullmatch(line):
            self.paper_done = True
        geyser = GEYSER_LOG.fullmatch(line)
        if geyser:
            level, message = geyser.groups()
            if level in {"ERROR", "SEVERE"}:
                self.failure = "Geyser reported a startup error"
            elif level == "INFO" and GEYSER_DONE.fullmatch(message):
                self.geyser_done = True
        if re.search(r"\[Server thread/(?:INFO|ERROR)\]: (?:Stopping server|Encountered an unexpected exception)", line):
            self.failure = "Paper stopped or failed during startup"

    def ready(self):
        if self.failure:
            raise VerificationError(self.failure)
        if not self.paper_done or not self.geyser_done or not alive(self.child_identity):
            return False
        if not _owned_endpoints(self.context, self.child_identity):
            return False
        if not minecraft_status(self.context.entry.java_target):
            return False
        # A process/socket replacement during the network exchange cannot inherit readiness.
        return _owned_endpoints(self.context, self.child_identity)
