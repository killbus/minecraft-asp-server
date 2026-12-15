from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import struct
import sys
import uuid
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

NORMAL_PRIORITY = 0
MIN_PRIORITY = -3
MAX_PRIORITY = 3

LEGACY_TYPE_MAP = {
    8: "minecraft:water",
    10: "minecraft:lava",
    12: "minecraft:sand",
    13: "minecraft:gravel",
    51: "minecraft:fire",
}
NAMESPACED_TYPE_MAP = {value: key for key, value in LEGACY_TYPE_MAP.items()}
LEGACY_BLOCK_NAMES = {
    0: "minecraft:air",
    1: "minecraft:stone",
    8: "minecraft:water",
    10: "minecraft:lava",
    12: "minecraft:sand",
    13: "minecraft:gravel",
    49: "minecraft:obsidian",
    51: "minecraft:fire",
}
EXCLUDED_WORLD_FILES = {"session.lock", "level.dat_old"}
REGION_NAME_RE = re.compile(r"^r\.(-?\d+)\.(-?\d+)\.mca$")
ALLOWED_TICK_DIFF_RE = re.compile(r"^Level\.TileTicks\[\d+\]\.(?:i|p)$")

TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12

TAG_KIND_NAMES = {
    TAG_END: "end",
    TAG_BYTE: "byte",
    TAG_SHORT: "short",
    TAG_INT: "int",
    TAG_LONG: "long",
    TAG_FLOAT: "float",
    TAG_DOUBLE: "double",
    TAG_BYTE_ARRAY: "byte_array",
    TAG_STRING: "string",
    TAG_LIST: "list",
    TAG_COMPOUND: "compound",
    TAG_INT_ARRAY: "int_array",
    TAG_LONG_ARRAY: "long_array",
}


class MigrationError(Exception):
    pass


class NbtError(MigrationError):
    pass


@dataclass
class Tag:
    kind: int
    value: Any
    list_kind: int | None = None


@dataclass
class ZipEntry:
    info: zipfile.ZipInfo
    name: str
    is_dir: bool
    relative: str | None = None


@dataclass
class TickAudit:
    dimension: str
    chunk: tuple[int, int]
    position: tuple[int, int, int]
    original_i: Any
    original_i_kind: str
    normalized_type: str
    original_priority: int | None
    normalized_priority: int
    delay: int
    changed: bool
    in_chunk: bool
    target: dict[str, Any]
    target_matches: bool | None

    @property
    def numeric(self) -> bool:
        return not (isinstance(self.original_i, str) and ":" in self.original_i)

    def as_json(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "chunk": list(self.chunk),
            "position": list(self.position),
            "original_i": self.original_i,
            "original_i_kind": self.original_i_kind,
            "normalized_type": self.normalized_type,
            "original_priority": self.original_priority,
            "normalized_priority": self.normalized_priority,
            "delay": self.delay,
            "changed": self.changed,
            "in_chunk": self.in_chunk,
            "target": self.target,
            "target_matches": self.target_matches,
            "stale": self.target_matches is False,
        }


@dataclass
class ChunkResult:
    dimension: str
    region_relative: str
    chunk: tuple[int, int]
    ticks: list[TickAudit] = field(default_factory=list)
    changed: bool = False
    diffs: list[dict[str, Any]] = field(default_factory=list)
    source_payload_sha256: str | None = None
    output_payload_sha256: str | None = None
    compression: int | None = None


@dataclass
class RegionResult:
    data: bytes
    chunks_scanned: int
    chunks: list[ChunkResult]

    @property
    def changed(self) -> bool:
        return any(chunk.changed for chunk in self.chunks)


@dataclass
class MigrationSummary:
    region_files: int = 0
    chunks_scanned: int = 0
    legacy_tick_chunks: int = 0
    changed_chunks: int = 0
    tick_entries: int = 0
    numeric_tick_entries: int = 0
    namespaced_tick_entries: int = 0
    changed_tick_entries: int = 0
    stale_numeric_ticks: int = 0
    stale_namespaced_ticks: int = 0
    original_i_counts: Counter[str] = field(default_factory=Counter)
    normalized_type_counts: Counter[str] = field(default_factory=Counter)
    dimension_counts: Counter[str] = field(default_factory=Counter)

    def add_chunk(self, chunk: ChunkResult) -> None:
        self.legacy_tick_chunks += 1
        if chunk.changed:
            self.changed_chunks += 1
        for tick in chunk.ticks:
            self.tick_entries += 1
            self.original_i_counts[str(tick.original_i)] += 1
            self.normalized_type_counts[tick.normalized_type] += 1
            self.dimension_counts[tick.dimension] += 1
            if tick.numeric:
                self.numeric_tick_entries += 1
                if tick.target_matches is False:
                    self.stale_numeric_ticks += 1
            else:
                self.namespaced_tick_entries += 1
                if tick.target_matches is False:
                    self.stale_namespaced_ticks += 1
            if tick.changed:
                self.changed_tick_entries += 1

    def as_json(self) -> dict[str, Any]:
        return {
            "region_files": self.region_files,
            "chunks_scanned": self.chunks_scanned,
            "legacy_tick_chunks": self.legacy_tick_chunks,
            "changed_chunks": self.changed_chunks,
            "tick_entries": self.tick_entries,
            "numeric_tick_entries": self.numeric_tick_entries,
            "namespaced_tick_entries": self.namespaced_tick_entries,
            "changed_tick_entries": self.changed_tick_entries,
            "stale_numeric_ticks": self.stale_numeric_ticks,
            "stale_namespaced_ticks": self.stale_namespaced_ticks,
            "original_i_counts": dict(sorted(self.original_i_counts.items())),
            "normalized_type_counts": dict(sorted(self.normalized_type_counts.items())),
            "dimension_counts": dict(sorted(self.dimension_counts.items())),
        }


class NbtReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.offset = 0

    def _read(self, size: int) -> bytes:
        end = self.offset + size
        if size < 0 or end > len(self.data):
            raise NbtError("truncated NBT payload")
        value = self.data[self.offset:end]
        self.offset = end
        return value

    def _unpack(self, fmt: str) -> Any:
        size = struct.calcsize(fmt)
        value = struct.unpack(fmt, self._read(size))[0]
        return value

    def _string(self) -> str:
        length = self._unpack(">H")
        try:
            return self._read(length).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise NbtError("NBT string is not valid UTF-8") from exc

    def read_root(self) -> tuple[str, Tag]:
        kind = self._unpack(">B")
        if kind != TAG_COMPOUND:
            raise NbtError(f"NBT root is tag {kind}, expected compound")
        name = self._string()
        value = self._payload(TAG_COMPOUND)
        if self.offset != len(self.data):
            raise NbtError(f"NBT payload has {len(self.data) - self.offset} trailing bytes")
        return name, value

    def _payload(self, kind: int) -> Tag:
        if kind == TAG_BYTE:
            return Tag(kind, self._unpack(">b"))
        if kind == TAG_SHORT:
            return Tag(kind, self._unpack(">h"))
        if kind == TAG_INT:
            return Tag(kind, self._unpack(">i"))
        if kind == TAG_LONG:
            return Tag(kind, self._unpack(">q"))
        if kind == TAG_FLOAT:
            return Tag(kind, self._unpack(">f"))
        if kind == TAG_DOUBLE:
            return Tag(kind, self._unpack(">d"))
        if kind == TAG_BYTE_ARRAY:
            length = self._unpack(">i")
            return Tag(kind, self._read(length))
        if kind == TAG_STRING:
            return Tag(kind, self._string())
        if kind == TAG_LIST:
            list_kind = self._unpack(">B")
            length = self._unpack(">i")
            if length < 0:
                raise NbtError("negative NBT list length")
            if list_kind == TAG_END and length != 0:
                raise NbtError("non-empty NBT list has end element type")
            return Tag(kind, [self._payload(list_kind) for _ in range(length)], list_kind)
        if kind == TAG_COMPOUND:
            values: dict[str, Tag] = {}
            while True:
                child_kind = self._unpack(">B")
                if child_kind == TAG_END:
                    return Tag(kind, values)
                name = self._string()
                if name in values:
                    raise NbtError(f"duplicate NBT compound key {name!r}")
                values[name] = self._payload(child_kind)
        if kind == TAG_INT_ARRAY:
            length = self._unpack(">i")
            if length < 0:
                raise NbtError("negative NBT int-array length")
            return Tag(kind, list(struct.unpack(f">{length}i", self._read(4 * length))))
        if kind == TAG_LONG_ARRAY:
            length = self._unpack(">i")
            if length < 0:
                raise NbtError("negative NBT long-array length")
            return Tag(kind, list(struct.unpack(f">{length}q", self._read(8 * length))))
        raise NbtError(f"unsupported NBT tag kind {kind}")


def parse_nbt(data: bytes) -> tuple[str, Tag]:
    return NbtReader(data).read_root()


def encode_nbt(name: str, root: Tag) -> bytes:
    if root.kind != TAG_COMPOUND:
        raise NbtError("NBT root must be a compound")
    output = bytearray()

    def write_string(value: str) -> None:
        encoded = value.encode("utf-8")
        if len(encoded) > 0xFFFF:
            raise NbtError("NBT string is too long")
        output.extend(struct.pack(">H", len(encoded)))
        output.extend(encoded)

    def write_payload(tag: Tag) -> None:
        kind = tag.kind
        if kind == TAG_BYTE:
            output.extend(struct.pack(">b", tag.value))
        elif kind == TAG_SHORT:
            output.extend(struct.pack(">h", tag.value))
        elif kind == TAG_INT:
            output.extend(struct.pack(">i", tag.value))
        elif kind == TAG_LONG:
            output.extend(struct.pack(">q", tag.value))
        elif kind == TAG_FLOAT:
            output.extend(struct.pack(">f", tag.value))
        elif kind == TAG_DOUBLE:
            output.extend(struct.pack(">d", tag.value))
        elif kind == TAG_BYTE_ARRAY:
            output.extend(struct.pack(">i", len(tag.value)))
            output.extend(tag.value)
        elif kind == TAG_STRING:
            write_string(tag.value)
        elif kind == TAG_LIST:
            list_kind = tag.list_kind
            if list_kind is None:
                raise NbtError("NBT list is missing element kind")
            output.append(list_kind)
            output.extend(struct.pack(">i", len(tag.value)))
            for child in tag.value:
                if child.kind != list_kind:
                    raise NbtError("NBT list contains a different tag kind")
                write_payload(child)
        elif kind == TAG_COMPOUND:
            for key, child in tag.value.items():
                output.append(child.kind)
                write_string(key)
                write_payload(child)
            output.append(TAG_END)
        elif kind == TAG_INT_ARRAY:
            output.extend(struct.pack(">i", len(tag.value)))
            output.extend(struct.pack(f">{len(tag.value)}i", *tag.value))
        elif kind == TAG_LONG_ARRAY:
            output.extend(struct.pack(">i", len(tag.value)))
            output.extend(struct.pack(f">{len(tag.value)}q", *tag.value))
        else:
            raise NbtError(f"unsupported NBT tag kind {kind}")

    output.append(TAG_COMPOUND)
    write_string(name)
    write_payload(root)
    return bytes(output)


def plain_tag(tag: Tag) -> Any:
    if tag.kind == TAG_COMPOUND:
        return {key: plain_tag(child) for key, child in tag.value.items()}
    if tag.kind == TAG_LIST:
        return [plain_tag(child) for child in tag.value]
    if tag.kind == TAG_BYTE_ARRAY:
        return list(tag.value)
    return tag.value


def diff_tags(left: Tag, right: Tag, path: str = "") -> list[tuple[str, Tag | None, Tag | None]]:
    if left.kind != right.kind:
        return [(path, left, right)]
    if left.kind == TAG_COMPOUND:
        diffs: list[tuple[str, Tag | None, Tag | None]] = []
        for key in sorted(left.value.keys() | right.value.keys()):
            child_path = f"{path}.{key}" if path else key
            if key not in left.value:
                diffs.append((child_path, None, right.value[key]))
            elif key not in right.value:
                diffs.append((child_path, left.value[key], None))
            else:
                diffs.extend(diff_tags(left.value[key], right.value[key], child_path))
        return diffs
    if left.kind == TAG_LIST:
        diffs = []
        if left.list_kind != right.list_kind:
            diffs.append((path, left, right))
            return diffs
        if len(left.value) != len(right.value):
            diffs.append((path, left, right))
        for index, (left_child, right_child) in enumerate(zip(left.value, right.value)):
            diffs.extend(diff_tags(left_child, right_child, f"{path}[{index}]"))
        return diffs
    if left.value != right.value:
        return [(path, left, right)]
    return []


def tag_as_int(tag: Tag, label: str) -> int:
    if tag.kind not in {TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG}:
        raise MigrationError(f"{label} must be an integer tag, got {TAG_KIND_NAMES.get(tag.kind)}")
    return int(tag.value)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def validate_datapack_name(name: str) -> str:
    """Validate ``name`` as exactly one safe path segment and return it."""
    if not name or name != name.strip() or name in {".", ".."}:
        raise MigrationError(f"unsafe datapack name: {name!r}")
    if "\\" in name or "/" in name or "\x00" in name:
        raise MigrationError(f"unsafe datapack name: {name!r}")
    if re.match(r"^[A-Za-z]:", name):
        raise MigrationError(f"unsafe datapack name: {name!r}")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise MigrationError(f"unsafe datapack name: {name!r}")
    return name


def is_reparse_stat(st: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(st, "st_file_attributes", 0)
    return stat.S_ISLNK(st.st_mode) or bool(attributes & reparse_flag)


def checked_tree(root: Path, label: str) -> tuple[list[str], dict[str, Path]]:
    root = root.resolve(strict=False)
    try:
        root_stat = os.lstat(root)
    except OSError as exc:
        raise MigrationError(f"{label} is missing: {root}") from exc
    if is_reparse_stat(root_stat) or not stat.S_ISDIR(root_stat.st_mode):
        raise MigrationError(f"{label} must be a real directory: {root}")
    directories: list[str] = []
    files: dict[str, Path] = {}

    def visit(directory: Path, relative: PurePosixPath) -> None:
        for child in sorted(directory.iterdir(), key=lambda item: item.name):
            child_relative = relative / child.name
            try:
                child_stat = os.lstat(child)
            except OSError as exc:
                raise MigrationError(f"cannot stat {label} path {child}") from exc
            if is_reparse_stat(child_stat):
                raise MigrationError(f"{label} contains a link or junction: {child}")
            rel_text = child_relative.as_posix()
            if stat.S_ISDIR(child_stat.st_mode):
                directories.append(rel_text)
                visit(child, child_relative)
            elif stat.S_ISREG(child_stat.st_mode):
                files[rel_text] = child
            else:
                raise MigrationError(f"{label} contains a special file: {child}")

    visit(root, PurePosixPath())
    return directories, files


def tree_digest(directories: Iterable[str], files: dict[str, Path]) -> str:
    digest = hashlib.sha256()
    for directory in sorted(directories):
        digest.update(b"d\0" + directory.encode("utf-8") + b"\n")
    for relative in sorted(files):
        path = files[relative]
        digest.update(b"f\0" + relative.encode("utf-8") + b"\0")
        digest.update(str(path.stat().st_size).encode("ascii") + b"\0")
        digest.update(sha256_file(path).encode("ascii") + b"\n")
    return digest.hexdigest()


def normalized_zip_name(raw: str) -> tuple[str, bool]:
    if "\\" in raw or "\x00" in raw:
        raise MigrationError(f"unsafe ZIP member name: {raw!r}")
    is_dir = raw.endswith("/")
    stripped = raw[:-1] if is_dir else raw
    if not stripped or stripped.startswith("/"):
        raise MigrationError(f"absolute or empty ZIP member name: {raw!r}")
    if re.match(r"^[A-Za-z]:", stripped):
        raise MigrationError(f"drive-qualified ZIP member name: {raw!r}")
    parts = stripped.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise MigrationError(f"non-canonical ZIP member name: {raw!r}")
    if any(any(char in part for char in '<>:"|?*') for part in parts):
        raise MigrationError(f"ZIP member is not portable to Windows: {raw!r}")
    return "/".join(parts), is_dir


def inspect_archive(archive: Path) -> tuple[list[ZipEntry], str]:
    try:
        handle = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile) as exc:
        raise MigrationError(f"cannot open source archive: {archive}") from exc
    entries: list[ZipEntry] = []
    seen: set[str] = set()
    level_dat: list[str] = []
    with handle:
        for info in handle.infolist():
            name, is_dir = normalized_zip_name(info.filename)
            folded = name.casefold()
            if folded in seen:
                raise MigrationError(f"duplicate or case-colliding ZIP member: {name}")
            seen.add(folded)
            mode = info.external_attr >> 16
            if mode and stat.S_ISLNK(mode):
                raise MigrationError(f"ZIP member is a symbolic link: {name}")
            entry = ZipEntry(info=info, name=name, is_dir=is_dir)
            entries.append(entry)
            if not is_dir and PurePosixPath(name).name == "level.dat":
                level_dat.append(name)
    if len(level_dat) != 1:
        raise MigrationError(f"expected exactly one level.dat, found {len(level_dat)}")
    save_root = posixpath.dirname(level_dat[0])
    prefix = f"{save_root}/" if save_root else ""
    for entry in entries:
        if prefix and entry.name.startswith(prefix):
            entry.relative = entry.name[len(prefix) :]
        elif entry.name == save_root and entry.is_dir:
            entry.relative = ""
    return entries, save_root


def validate_paths(output: Path, report: Path | None, inputs: list[Path], repo_root: Path) -> None:
    resolved_output = output.resolve(strict=False)
    instances = (repo_root / "instances").resolve(strict=False)
    if resolved_output == instances or instances in resolved_output.parents:
        raise MigrationError(f"output must not be under instances/: {output}")
    for source in inputs:
        source_path = source.resolve(strict=False)
        if (
            resolved_output == source_path
            or source_path in resolved_output.parents
            or resolved_output in source_path.parents
        ):
            raise MigrationError(f"output overlaps input {source}")
    if report is not None:
        resolved_report = report.resolve(strict=False)
        if (
            resolved_report == resolved_output
            or resolved_output in resolved_report.parents
        ):
            raise MigrationError("report must be outside the world output directory")
        for source in inputs:
            source_path = source.resolve(strict=False)
            if resolved_report == source_path or source_path in resolved_report.parents:
                raise MigrationError(f"report must not be written inside input {source}")
        if report.exists():
            raise MigrationError(f"report path already exists: {report}")


def region_dimension(relative: str) -> tuple[str, int, int] | None:
    path = PurePosixPath(relative)
    match = REGION_NAME_RE.fullmatch(path.name)
    if match is None or len(path.parts) < 2 or path.parts[-2] != "region":
        return None
    region_x, region_z = int(match.group(1)), int(match.group(2))
    dimension_parts = path.parts[:-2]
    if not dimension_parts:
        dimension = "minecraft:overworld"
    elif dimension_parts == ("DIM-1",):
        dimension = "minecraft:the_nether"
    elif dimension_parts == ("DIM1",):
        dimension = "minecraft:the_end"
    elif len(dimension_parts) >= 3 and dimension_parts[0] == "dimensions":
        namespace = dimension_parts[1]
        path_parts = dimension_parts[2:]
        dimension = f"{namespace}:{'/'.join(path_parts)}"
    else:
        return None
    return dimension, region_x, region_z


def decompress_chunk(compression: int, payload: bytes) -> bytes:
    try:
        if compression == 1:
            return zlib.decompress(payload, 16 + zlib.MAX_WBITS)
        if compression == 2:
            return zlib.decompress(payload)
        if compression == 3:
            return payload
    except zlib.error as exc:
        raise MigrationError(f"invalid compressed chunk payload: {exc}") from exc
    raise MigrationError(f"unsupported region compression type {compression}")


def compress_chunk(compression: int, payload: bytes) -> bytes:
    if compression == 1:
        return gzip.compress(payload, mtime=0)
    if compression == 2:
        return zlib.compress(payload)
    if compression == 3:
        return payload
    raise MigrationError(f"unsupported region compression type {compression}")


def find_section(level: Tag, section_y: int) -> Tag | None:
    sections = level.value.get("Sections")
    if sections is None or sections.kind != TAG_LIST:
        raise MigrationError("legacy chunk has no valid Level.Sections list")
    for section in sections.value:
        if section.kind != TAG_COMPOUND or "Y" not in section.value:
            raise MigrationError("legacy chunk section is malformed")
        if tag_as_int(section.value["Y"], "section Y") == section_y:
            return section
    return None


def decode_legacy_block(level: Tag, x: int, y: int, z: int) -> tuple[str, dict[str, Any]]:
    section = find_section(level, y // 16)
    if section is None:
        return "legacy:0:0", {"schema": "legacy", "block_id": 0, "metadata": 0, "name": "minecraft:air"}
    blocks = section.value.get("Blocks")
    if blocks is None or blocks.kind != TAG_BYTE_ARRAY or len(blocks.value) != 4096:
        raise MigrationError("legacy chunk section has an invalid Blocks array")
    local_y = y & 15
    local_z = z & 15
    local_x = x & 15
    index = (local_y << 8) | (local_z << 4) | local_x
    block_id = blocks.value[index] & 0xFF
    add = section.value.get("Add")
    if add is not None:
        if add.kind != TAG_BYTE_ARRAY or len(add.value) != 2048:
            raise MigrationError("legacy chunk section has an invalid Add array")
        nibble = add.value[index // 2] >> (4 if index % 2 else 0) & 0xF
        block_id |= nibble << 8
    data = section.value.get("Data")
    metadata = 0
    if data is not None:
        if data.kind != TAG_BYTE_ARRAY or len(data.value) != 2048:
            raise MigrationError("legacy chunk section has an invalid Data array")
        metadata = data.value[index // 2] >> (4 if index % 2 else 0) & 0xF
    descriptor = {
        "schema": "legacy",
        "block_id": block_id,
        "metadata": metadata,
        "name": LEGACY_BLOCK_NAMES.get(block_id, f"legacy:{block_id}"),
    }
    return descriptor["name"], descriptor


def packed_palette_value(data: list[int], index: int, bits: int) -> int:
    bit_offset = index * bits
    long_index = bit_offset // 64
    within = bit_offset % 64
    if long_index >= len(data):
        raise MigrationError("modern block palette data is truncated")
    value = (data[long_index] & ((1 << 64) - 1)) >> within
    if within + bits > 64:
        if long_index + 1 >= len(data):
            raise MigrationError("modern block palette data is truncated across a long")
        value |= (data[long_index + 1] & ((1 << 64) - 1)) << (64 - within)
    return value & ((1 << bits) - 1)


def decode_modern_block(root: Tag, x: int, y: int, z: int) -> tuple[str, dict[str, Any]]:
    sections = root.value.get("sections")
    if sections is None or sections.kind != TAG_LIST:
        raise MigrationError("modern chunk has no valid sections list")
    section = None
    for candidate in sections.value:
        if candidate.kind != TAG_COMPOUND or "Y" not in candidate.value:
            raise MigrationError("modern chunk section is malformed")
        if tag_as_int(candidate.value["Y"], "section Y") == y // 16:
            section = candidate
            break
    if section is None:
        return "minecraft:air", {"schema": "modern", "name": "minecraft:air"}
    states = section.value.get("block_states")
    if states is None or states.kind != TAG_COMPOUND:
        raise MigrationError("modern section has no valid block_states")
    palette = states.value.get("palette")
    if palette is None or palette.kind != TAG_LIST:
        raise MigrationError("modern section has no valid block palette")
    if not palette.value:
        name = "minecraft:air"
    else:
        if palette.list_kind != TAG_COMPOUND:
            raise MigrationError("modern block palette is not a compound list")
        index = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        if len(palette.value) == 1:
            palette_index = 0
        else:
            bits = max(4, (len(palette.value) - 1).bit_length())
            data = states.value.get("data")
            if data is None or data.kind != TAG_LONG_ARRAY:
                raise MigrationError("modern block palette has no packed data")
            palette_index = packed_palette_value(data.value, index, bits)
            if palette_index >= len(palette.value):
                raise MigrationError("modern block palette index is out of range")
        entry = palette.value[palette_index]
        name_tag = entry.value.get("Name")
        if name_tag is None or name_tag.kind != TAG_STRING:
            raise MigrationError("modern block palette entry has no Name")
        name = name_tag.value
    return name, {"schema": "modern", "name": name}


def decode_target_block(root: Tag, x: int, y: int, z: int) -> tuple[str, dict[str, Any]]:
    level = root.value.get("Level")
    if level is not None and level.kind == TAG_COMPOUND:
        return decode_legacy_block(level, x, y, z)
    return decode_modern_block(root, x, y, z)


def normalize_tick_type(i_tag: Tag) -> tuple[Any, str, bool]:
    if i_tag.kind == TAG_STRING:
        value = i_tag.value
        if ":" in value:
            if value not in NAMESPACED_TYPE_MAP:
                raise MigrationError(f"unsupported namespaced tick type {value!r}")
            return value, value, False
        try:
            numeric = int(value)
        except ValueError as exc:
            raise MigrationError(f"malformed legacy tick type {value!r}") from exc
        if numeric not in LEGACY_TYPE_MAP:
            raise MigrationError(f"unsupported legacy tick numeric ID {numeric}")
        return value, LEGACY_TYPE_MAP[numeric], True
    if i_tag.kind in {TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG}:
        numeric = int(i_tag.value)
        if numeric not in LEGACY_TYPE_MAP:
            raise MigrationError(f"unsupported legacy tick numeric ID {numeric}")
        return numeric, LEGACY_TYPE_MAP[numeric], True
    raise MigrationError(f"tick i has unsupported tag kind {TAG_KIND_NAMES.get(i_tag.kind)}")


def target_matches(normalized_type: str, target: dict[str, Any]) -> bool | None:
    schema = target.get("schema")
    if schema == "legacy":
        expected = NAMESPACED_TYPE_MAP[normalized_type]
        return target.get("block_id") == expected
    if schema == "modern":
        return target.get("name") == normalized_type
    return None


def repair_chunk(
    root: Tag,
    dimension: str,
    region_relative: str,
    chunk_x: int,
    chunk_z: int,
) -> ChunkResult:
    level = root.value.get("Level")
    if level is None or level.kind != TAG_COMPOUND:
        raise MigrationError("legacy tick chunk has no Level compound")
    tick_list = level.value.get("TileTicks")
    if tick_list is None:
        raise MigrationError("repair called for chunk without Level.TileTicks")
    if tick_list.kind != TAG_LIST or tick_list.list_kind != TAG_COMPOUND:
        raise MigrationError("Level.TileTicks is not a compound list")
    if any(name in level.value for name in ("block_ticks", "fluid_ticks")) or any(
        name in root.value for name in ("block_ticks", "fluid_ticks")
    ):
        raise MigrationError("chunk mixes Level.TileTicks with modern scheduled tick lists")

    original = copy.deepcopy(root)
    result = ChunkResult(
        dimension=dimension,
        region_relative=region_relative,
        chunk=(chunk_x, chunk_z),
    )
    x_min = chunk_x * 16
    z_min = chunk_z * 16

    for index, entry in enumerate(tick_list.value):
        if entry.kind != TAG_COMPOUND:
            raise MigrationError(f"Level.TileTicks[{index}] is not a compound")
        fields = entry.value
        for required in ("i", "t", "x", "y", "z"):
            if required not in fields:
                raise MigrationError(f"Level.TileTicks[{index}] is missing {required}")
        x = tag_as_int(fields["x"], f"Level.TileTicks[{index}].x")
        y = tag_as_int(fields["y"], f"Level.TileTicks[{index}].y")
        z = tag_as_int(fields["z"], f"Level.TileTicks[{index}].z")
        delay = tag_as_int(fields["t"], f"Level.TileTicks[{index}].t")
        i_tag = fields["i"]
        original_i, normalized_type, numeric_i = normalize_tick_type(i_tag)
        original_i_kind = TAG_KIND_NAMES[i_tag.kind]
        priority_tag = fields.get("p")
        if priority_tag is None:
            original_priority = None
            normalized_priority = NORMAL_PRIORITY
            priority_needs_edit = True
        else:
            original_priority = tag_as_int(priority_tag, f"Level.TileTicks[{index}].p")
            if not MIN_PRIORITY <= original_priority <= MAX_PRIORITY:
                raise MigrationError(
                    f"Level.TileTicks[{index}].p={original_priority} is outside "
                    f"{MIN_PRIORITY}..{MAX_PRIORITY}"
                )
            normalized_priority = original_priority
            priority_needs_edit = priority_tag.kind != TAG_INT
        needs_edit = numeric_i or priority_needs_edit or (
            isinstance(original_i, str) and original_i != normalized_type
        )
        in_chunk = x_min <= x < x_min + 16 and z_min <= z < z_min + 16
        if needs_edit and not in_chunk:
            raise MigrationError(
                f"Level.TileTicks[{index}] target {(x, y, z)} is outside chunk {(chunk_x, chunk_z)}"
            )
        if in_chunk:
            _target_name, target = decode_target_block(root, x, y, z)
            matches = target_matches(normalized_type, target)
        else:
            target = {"schema": "outside_chunk", "reason": "Paper filters this pre-existing entry"}
            matches = None
        fields["p"] = Tag(TAG_INT, normalized_priority)
        fields["i"] = Tag(TAG_STRING, normalized_type)
        entry_diffs = diff_tags(copy.deepcopy(original.value["Level"].value["TileTicks"].value[index]), entry)
        changed = bool(entry_diffs)
        result.ticks.append(
            TickAudit(
                dimension=dimension,
                chunk=(chunk_x, chunk_z),
                position=(x, y, z),
                original_i=original_i,
                original_i_kind=original_i_kind,
                normalized_type=normalized_type,
                original_priority=original_priority,
                normalized_priority=normalized_priority,
                delay=delay,
                changed=changed,
                in_chunk=in_chunk,
                target=target,
                target_matches=matches,
            )
        )

    all_diffs = diff_tags(original, root)
    for path, before, after in all_diffs:
        if not ALLOWED_TICK_DIFF_RE.fullmatch(path):
            raise MigrationError(f"unexpected NBT change at {path}")
        result.diffs.append(
            {
                "path": path,
                "before_kind": TAG_KIND_NAMES.get(before.kind) if before else None,
                "before": plain_tag(before) if before and before.kind != TAG_COMPOUND else None,
                "after_kind": TAG_KIND_NAMES.get(after.kind) if after else None,
                "after": plain_tag(after) if after and after.kind != TAG_COMPOUND else None,
            }
        )
    result.changed = bool(all_diffs)
    return result


def rebuild_region(
    original: bytes,
    records: dict[int, tuple[int, bytes]],
    changed_records: dict[int, bytes],
) -> bytes:
    if len(original) < 8192:
        raise MigrationError("region file is shorter than its 8 KiB header")
    output = bytearray(original[:8192])
    output[:4096] = b"\0" * 4096
    for index in sorted(records):
        timestamp, record = records[index]
        replacement = changed_records.get(index)
        if replacement is not None:
            record = replacement
        sector_count = (len(record) + 4095) // 4096
        sector_offset = len(output) // 4096
        if sector_count <= 0 or sector_count > 255:
            raise MigrationError(f"region chunk {index} needs unsupported sector count {sector_count}")
        if sector_offset >= 1 << 24:
            raise MigrationError("region file exceeds the 24-bit sector offset limit")
        location = (sector_offset << 8) | sector_count
        struct.pack_into(">I", output, index * 4, location)
        struct.pack_into(">I", output, 4096 + index * 4, timestamp)
        output.extend(record)
        output.extend(b"\0" * (sector_count * 4096 - len(record)))
    return bytes(output)


def process_region(
    data: bytes,
    dimension: str,
    region_x: int,
    region_z: int,
    region_relative: str,
    mode: str,
) -> RegionResult:
    if not data:
        return RegionResult(data=data, chunks_scanned=0, chunks=[])
    if len(data) < 8192:
        raise MigrationError(f"{region_relative}: region file is shorter than 8 KiB")
    chunks_scanned = 0
    records: dict[int, tuple[int, bytes]] = {}
    changed_records: dict[int, bytes] = {}
    chunk_results: list[ChunkResult] = []

    for index in range(1024):
        location = struct.unpack_from(">I", data, index * 4)[0]
        if location == 0:
            continue
        sector_offset = location >> 8
        sector_count = location & 0xFF
        if sector_count == 0:
            raise MigrationError(f"{region_relative}: chunk {index} has zero sectors")
        start = sector_offset * 4096
        if start + 5 > len(data) or start + sector_count * 4096 > len(data):
            raise MigrationError(f"{region_relative}: chunk {index} points outside the region file")
        length = struct.unpack_from(">I", data, start)[0]
        if length < 1 or length + 4 > sector_count * 4096:
            raise MigrationError(f"{region_relative}: chunk {index} has an invalid length")
        record = data[start : start + length + 4]
        compression = record[4]
        compressed_payload = record[5:]
        decompressed = decompress_chunk(compression, compressed_payload)
        timestamp = struct.unpack_from(">I", data, 4096 + index * 4)[0]
        records[index] = (timestamp, record)
        chunks_scanned += 1
        if b"TileTicks" not in decompressed:
            continue
        root_name, root = parse_nbt(decompressed)
        level = root.value.get("Level")
        if level is None or level.kind != TAG_COMPOUND or "TileTicks" not in level.value:
            continue
        local_x = index % 32
        local_z = index // 32
        chunk_x = region_x * 32 + local_x
        chunk_z = region_z * 32 + local_z
        result = repair_chunk(root, dimension, region_relative, chunk_x, chunk_z)
        result.compression = compression
        result.source_payload_sha256 = sha256_bytes(decompressed)
        if result.changed:
            encoded = encode_nbt(root_name, root)
            reparsed_name, reparsed = parse_nbt(encoded)
            if reparsed_name != root_name or reparsed != root:
                raise MigrationError("NBT encode/decode verification failed")
            compressed = compress_chunk(compression, encoded)
            new_record = struct.pack(">I", len(compressed) + 1) + bytes([compression]) + compressed
            changed_records[index] = new_record
            result.output_payload_sha256 = sha256_bytes(encoded)
        chunk_results.append(result)

    if not changed_records:
        return RegionResult(data=data, chunks_scanned=chunks_scanned, chunks=chunk_results)
    rebuilt = rebuild_region(data, records, changed_records)
    return RegionResult(data=rebuilt, chunks_scanned=chunks_scanned, chunks=chunk_results)


def is_player_path(relative: str) -> bool:
    return relative == "players" or relative.startswith("players/")


def should_skip_world_path(relative: str) -> bool:
    return relative in EXCLUDED_WORLD_FILES


def file_inventory(root: Path) -> list[dict[str, Any]]:
    directories, files = checked_tree(root, "world output")
    del directories
    return [
        {
            "path": relative,
            "size": files[relative].stat().st_size,
            "sha256": sha256_file(files[relative]),
        }
        for relative in sorted(files)
    ]


def process_source(
    archive: Path,
    entries: list[ZipEntry],
    datapack_root: Path,
    datapack_name: str,
    output_root: Path | None,
    report_mode: str,
) -> tuple[MigrationSummary, list[dict[str, Any]], list[dict[str, Any]]]:
    datapack_dirs, datapack_files = checked_tree(datapack_root, f"{datapack_name} input")
    datapack_digest = tree_digest(datapack_dirs, datapack_files)
    summary = MigrationSummary()
    changed_chunks: list[dict[str, Any]] = []
    all_ticks: list[dict[str, Any]] = []
    world_entries = [entry for entry in entries if entry.relative is not None]
    nonempty_players = [
        entry
        for entry in world_entries
        if entry.relative and is_player_path(entry.relative) and not entry.is_dir
    ]
    if nonempty_players:
        raise MigrationError(
            f"author save contains player state: {nonempty_players[0].relative}"
        )

    with zipfile.ZipFile(archive) as source_zip:
        source_pack_prefix = f"datapacks/{datapack_name}/"
        source_pack_entries = {
            entry.relative[len(source_pack_prefix) :]: entry
            for entry in world_entries
            if entry.relative
            and not entry.is_dir
            and entry.relative.startswith(source_pack_prefix)
        }
        if source_pack_entries:
            if set(source_pack_entries) != set(datapack_files):
                raise MigrationError(
                    f"source save has a different {datapack_name} datapack file set"
                )
            for relative, entry in source_pack_entries.items():
                if source_zip.read(entry.info) != datapack_files[relative].read_bytes():
                    raise MigrationError(
                        f"source save has a different {datapack_name} file: {relative}"
                    )
        for entry in sorted(world_entries, key=lambda item: item.relative or ""):
            relative = entry.relative or ""
            if not relative or is_player_path(relative) or should_skip_world_path(relative):
                continue
            destination = output_root / relative if output_root is not None else None
            if entry.is_dir:
                if destination is not None:
                    destination.mkdir(parents=True, exist_ok=True)
                continue
            data = source_zip.read(entry.info)
            region_spec = region_dimension(relative)
            if region_spec is not None:
                dimension, region_x, region_z = region_spec
                result = process_region(
                    data=data,
                    dimension=dimension,
                    region_x=region_x,
                    region_z=region_z,
                    region_relative=relative,
                    mode=report_mode,
                )
                summary.region_files += 1
                summary.chunks_scanned += result.chunks_scanned
                for chunk in result.chunks:
                    summary.add_chunk(chunk)
                    all_ticks.extend(tick.as_json() for tick in chunk.ticks)
                    if chunk.changed:
                        changed_chunks.append(
                            {
                                "dimension": chunk.dimension,
                                "region": chunk.region_relative,
                                "chunk": list(chunk.chunk),
                                "compression": chunk.compression,
                                "source_payload_sha256": chunk.source_payload_sha256,
                                "output_payload_sha256": chunk.output_payload_sha256,
                                "diffs": chunk.diffs,
                            }
                        )
                data = result.data
            if destination is not None:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)

        datapack_destination = output_root / "datapacks" / datapack_name if output_root else None
        if datapack_destination is not None and datapack_destination.exists():
            existing_dirs, existing_files = checked_tree(
                datapack_destination, f"source {datapack_name}"
            )
            if tree_digest(existing_dirs, existing_files) != datapack_digest:
                raise MigrationError(f"source save has a different {datapack_name} datapack")
        if datapack_destination is not None:
            for directory in datapack_dirs:
                (datapack_destination / directory).mkdir(parents=True, exist_ok=True)
            for relative, source_file in datapack_files.items():
                destination_file = datapack_destination / relative
                destination_file.parent.mkdir(parents=True, exist_ok=True)
                destination_file.write_bytes(source_file.read_bytes())

    return summary, changed_chunks, all_ticks


def report_document(
    archive: Path,
    source_sha256: str,
    source_sha256_after: str,
    save_root: str,
    datapack_root: Path,
    datapack_name: str,
    datapack_digest: str,
    mode: str,
    output_root: Path | None,
    summary: MigrationSummary,
    changed_chunks: list[dict[str, Any]],
    ticks: list[dict[str, Any]],
) -> dict[str, Any]:
    document = {
        "schema_version": 1,
        "mode": mode,
        "source": {
            "archive": str(archive),
            "sha256": source_sha256,
            "sha256_after": source_sha256_after,
            "save_root_in_zip": save_root,
        },
        "datapack": {
            "source": str(datapack_root),
            "name": datapack_name,
            "tree_sha256": datapack_digest,
            "destination": f"datapacks/{datapack_name}",
        },
        "policy": {
            "legacy_type_map": {str(key): value for key, value in sorted(LEGACY_TYPE_MAP.items())},
            "normal_priority": NORMAL_PRIORITY,
            "valid_priority_range": [MIN_PRIORITY, MAX_PRIORITY],
            "excluded_world_files": sorted(EXCLUDED_WORLD_FILES),
            "player_state": "refused",
        },
        "summary": summary.as_json(),
        "changed_chunks": changed_chunks,
        "ticks": ticks,
    }
    if output_root is not None:
        document["output"] = {
            "path": str(output_root),
            "files": file_inventory(output_root),
        }
    return document


def write_json(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{uuid.uuid4().hex}")
    try:
        temporary.write_text(
            json.dumps(document, indent=2, ensure_ascii=False, sort_keys=False) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def run(args: argparse.Namespace) -> dict[str, Any]:
    archive = Path(args.source_zip).resolve()
    datapack_root = Path(args.datapack).resolve()
    datapack_name = validate_datapack_name(args.datapack_name)
    repo_root = Path(__file__).resolve().parents[1]
    if not archive.is_file():
        raise MigrationError(f"source archive does not exist: {archive}")
    expected_sha = args.source_sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise MigrationError("--source-sha256 must be 64 hexadecimal characters")
    source_sha_before = sha256_file(archive)
    if source_sha_before != expected_sha:
        raise MigrationError(
            f"source SHA-256 mismatch: expected {expected_sha}, got {source_sha_before}"
        )
    entries, save_root = inspect_archive(archive)
    datapack_dirs, datapack_files = checked_tree(datapack_root, f"{datapack_name} input")
    datapack_digest = tree_digest(datapack_dirs, datapack_files)

    output_root = Path(args.output).resolve() if args.command == "migrate" else None
    report_path = Path(args.report).resolve() if args.report else None
    if args.command == "migrate" and output_root is None:
        raise MigrationError("migrate requires --output")
    if output_root is not None:
        if output_root.exists():
            raise MigrationError(f"output already exists: {output_root}")
        validate_paths(output_root, report_path, [archive, datapack_root], repo_root)
    elif report_path is not None:
        if report_path.exists():
            raise MigrationError(f"report path already exists: {report_path}")
        for protected in (archive, datapack_root):
            protected_path = protected.resolve(strict=False)
            if report_path == protected_path or protected_path in report_path.parents:
                raise MigrationError(f"report must not be written inside input {protected}")

    staging: Path | None = None
    try:
        if output_root is not None:
            output_root.parent.mkdir(parents=True, exist_ok=True)
            staging = output_root.parent / f".{output_root.name}.staging-{uuid.uuid4().hex}"
            staging.mkdir()
        summary, changed_chunks, ticks = process_source(
            archive=archive,
            entries=entries,
            datapack_root=datapack_root,
            datapack_name=datapack_name,
            output_root=staging,
            report_mode=args.command,
        )
        source_sha_after = sha256_file(archive)
        if source_sha_after != source_sha_before:
            raise MigrationError("source archive changed during migration")
        document = report_document(
            archive=archive,
            source_sha256=source_sha_before,
            source_sha256_after=source_sha_after,
            save_root=save_root,
            datapack_root=datapack_root,
            datapack_name=datapack_name,
            datapack_digest=datapack_digest,
            mode=args.command,
            output_root=staging,
            summary=summary,
            changed_chunks=changed_chunks,
            ticks=ticks,
        )
        if output_root is not None and staging is not None:
            if output_root.exists():
                raise MigrationError(f"output appeared during migration: {output_root}")
            staging.rename(output_root)
            staging = None
            document["output"]["path"] = str(output_root)
        if report_path is not None:
            write_json(report_path, document)
        return document
    finally:
        if staging is not None and staging.exists():
            if staging.parent != output_root.parent or not staging.name.startswith(f".{output_root.name}.staging-"):
                raise MigrationError(f"refusing to clean unexpected staging path: {staging}")
            shutil.rmtree(staging)


def common_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source-zip", required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--datapack", required=True)
    parser.add_argument("--datapack-name", required=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect or migrate legacy Level.TileTicks in a Minecraft world archive."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check", help="scan without writing a world")
    common_parser(check_parser)
    check_parser.add_argument("--report")
    migrate_parser = subparsers.add_parser("migrate", help="write a repaired world copy")
    common_parser(migrate_parser)
    migrate_parser.add_argument("--output", required=True)
    migrate_parser.add_argument("--report", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        document = run(args)
    except MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(document["summary"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
