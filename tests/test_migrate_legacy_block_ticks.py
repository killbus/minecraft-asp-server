import gzip
import hashlib
import json
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from scripts import migrate_legacy_block_ticks as migrate

DATAPACK_NAME = "example_pack"
SAVE_ROOT = "Synthetic Save"


def compound(values):
    return migrate.Tag(migrate.TAG_COMPOUND, values)


def tag_list(kind, values):
    return migrate.Tag(migrate.TAG_LIST, values, kind)


def integer(value):
    return migrate.Tag(migrate.TAG_INT, value)


def string(value):
    return migrate.Tag(migrate.TAG_STRING, value)


def legacy_tick(i, x, y, z, delay, priority=None):
    values = {
        "i": i,
        "t": integer(delay),
        "x": integer(x),
        "y": integer(y),
        "z": integer(z),
    }
    if priority is not None:
        values["p"] = integer(priority)
    return compound(values)


def legacy_chunk(ticks, target_blocks=()):
    blocks = bytearray(4096)
    for x, y, z, block_id in target_blocks:
        index = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        blocks[index] = block_id
    section = compound(
        {
            "Y": migrate.Tag(migrate.TAG_BYTE, 4),
            "Blocks": migrate.Tag(migrate.TAG_BYTE_ARRAY, bytes(blocks)),
        }
    )
    level = compound(
        {
            "Sections": tag_list(migrate.TAG_COMPOUND, [section]),
            "TileTicks": tag_list(migrate.TAG_COMPOUND, list(ticks)),
            "Status": string("full"),
        }
    )
    return compound({"Level": level})


def unaffected_chunk(label):
    return compound(
        {
            "DataVersion": integer(1),
            "Level": compound({"Status": string(label)}),
        }
    )


def chunk_record(nbt, compression=2):
    payload = gzip.compress(nbt, mtime=0) if compression == 1 else zlib.compress(nbt)
    return struct.pack(">I", len(payload) + 1) + bytes([compression]) + payload


def build_region(chunks):
    header = bytearray(8192)
    output = bytearray(8192)
    for index, record in sorted(chunks.items()):
        sectors = (len(record) + 4095) // 4096
        offset = len(output) // 4096
        struct.pack_into(">I", header, index * 4, (offset << 8) | sectors)
        struct.pack_into(">I", header, 4096 + index * 4, index + 100)
        output.extend(record)
        output.extend(b"\0" * (sectors * 4096 - len(record)))
    output[:8192] = header
    return bytes(output)


def read_region_chunks(data):
    chunks = {}
    for index in range(1024):
        location = struct.unpack_from(">I", data, index * 4)[0]
        if location == 0:
            continue
        offset = (location >> 8) * 4096
        length = struct.unpack_from(">I", data, offset)[0]
        record = data[offset : offset + length + 4]
        compression = record[4]
        payload = migrate.decompress_chunk(compression, record[5:])
        chunks[index] = (record, payload)
    return chunks


def make_datapack(root, marker="pack"):
    pack = root / "pack.mcmeta"
    pack.parent.mkdir(parents=True, exist_ok=True)
    pack.write_text(f'{{"pack":{{"description":"{marker}"}}}}\n', encoding="utf-8")
    function = root / "data" / DATAPACK_NAME / "function" / "tick.mcfunction"
    function.parent.mkdir(parents=True, exist_ok=True)
    function.write_text("say tick\n", encoding="utf-8")


def make_archive(path, regions, extra_files=None):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{SAVE_ROOT}/Readme.txt", "outside world")
        archive.writestr(f"{SAVE_ROOT}/World/level.dat", b"level")
        for relative, data in regions.items():
            archive.writestr(f"{SAVE_ROOT}/World/{relative}", data)
        for relative, data in (extra_files or {}).items():
            archive.writestr(f"{SAVE_ROOT}/World/{relative}", data)
        archive.writestr(f"{SAVE_ROOT}/World/players/", b"")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LegacyTickMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.archive = self.root / "source.zip"
        self.datapack = self.root / DATAPACK_NAME
        make_datapack(self.datapack)

    def migrate(self, archive=None, output_name="world", report_name="report.json"):
        archive = archive or self.archive
        output = self.root / output_name
        report = self.root / report_name
        parser = migrate.build_parser()
        args = parser.parse_args(
            [
                "migrate",
                "--source-zip",
                str(archive),
                "--source-sha256",
                sha256(archive),
                "--datapack",
                str(self.datapack),
                "--datapack-name",
                DATAPACK_NAME,
                "--output",
                str(output),
                "--report",
                str(report),
            ]
        )
        document = migrate.run(args)
        return output, report, document

    def test_migration_repairs_tick_and_preserves_unaffected_payloads(self):
        tick = legacy_tick(
            migrate.Tag(migrate.TAG_INT, 51),
            1,
            64,
            1,
            7,
        )
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        unaffected = migrate.encode_nbt("", unaffected_chunk("keep-me"))
        region = build_region({0: chunk_record(affected), 1: chunk_record(unaffected)})
        untouched_region = build_region({2: chunk_record(unaffected)})
        make_archive(
            self.archive,
            {
                "region/r.0.0.mca": region,
                "region/r.1.0.mca": untouched_region,
            },
            {
                "session.lock": b"lock",
                "level.dat_old": b"old",
            },
        )
        source_hash = sha256(self.archive)

        output, report_path, document = self.migrate()

        self.assertEqual(sha256(self.archive), source_hash)
        self.assertEqual(document["summary"]["legacy_tick_chunks"], 1)
        self.assertEqual(document["summary"]["changed_tick_entries"], 1)
        self.assertFalse((output / "session.lock").exists())
        self.assertFalse((output / "level.dat_old").exists())
        self.assertFalse((output / "players").exists())
        self.assertEqual(
            (output / "datapacks" / DATAPACK_NAME / "pack.mcmeta").read_bytes(),
            (self.datapack / "pack.mcmeta").read_bytes(),
        )
        self.assertEqual(
            (output / "region" / "r.1.0.mca").read_bytes(),
            untouched_region,
        )
        migrated_chunks = read_region_chunks((output / "region" / "r.0.0.mca").read_bytes())
        original_chunks = read_region_chunks(region)
        self.assertEqual(migrated_chunks[1][0], original_chunks[1][0])
        _, migrated_nbt = migrate.parse_nbt(migrated_chunks[0][1])
        ticks = migrated_nbt.value["Level"].value["TileTicks"].value
        self.assertEqual(ticks[0].value["i"].value, "minecraft:fire")
        self.assertEqual(ticks[0].value["i"].kind, migrate.TAG_STRING)
        self.assertEqual(ticks[0].value["p"].value, 0)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["ticks"][0]["target_matches"])
        self.assertTrue(report["output"]["files"])

    def test_existing_stale_tick_is_preserved_and_reported(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 1, 64, 1, 3)
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 0)]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        _, report_path, document = self.migrate()

        self.assertEqual(document["summary"]["stale_numeric_ticks"], 1)
        self.assertEqual(document["summary"]["tick_entries"], 1)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["ticks"][0]["normalized_type"], "minecraft:fire")
        self.assertFalse(report["ticks"][0]["target_matches"])
        self.assertTrue(report["ticks"][0]["stale"])

    def test_namespaced_tick_without_priority_gets_only_priority_repair(self):
        tick = legacy_tick(string("minecraft:fire"), 1, 64, 1, 9)
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        output, _, document = self.migrate()

        self.assertEqual(document["summary"]["numeric_tick_entries"], 0)
        self.assertEqual(document["summary"]["namespaced_tick_entries"], 1)
        self.assertEqual(document["summary"]["changed_tick_entries"], 1)
        _, root = migrate.parse_nbt(
            read_region_chunks((output / "region" / "r.0.0.mca").read_bytes())[0][1]
        )
        entry = root.value["Level"].value["TileTicks"].value[0]
        self.assertEqual(entry.value["i"].value, "minecraft:fire")
        self.assertEqual(entry.value["p"].value, 0)

    def test_unknown_type_refuses_without_creating_output(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 999), 1, 64, 1, 3)
        affected = migrate.encode_nbt("", legacy_chunk([tick]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        with self.assertRaisesRegex(migrate.MigrationError, "unsupported legacy tick numeric ID"):
            self.migrate()

        self.assertFalse((self.root / "world").exists())

    def test_mixed_tick_representation_refuses(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 1, 64, 1, 3)
        root = legacy_chunk([tick])
        root.value["block_ticks"] = tag_list(migrate.TAG_COMPOUND, [])
        affected = migrate.encode_nbt("", root)
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        with self.assertRaisesRegex(migrate.MigrationError, "mixes Level.TileTicks"):
            self.migrate()

        self.assertFalse((self.root / "world").exists())

    def test_priority_outside_paper_range_refuses(self):
        tick = legacy_tick(
            migrate.Tag(migrate.TAG_INT, 51),
            1,
            64,
            1,
            3,
            priority=4,
        )
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        with self.assertRaisesRegex(migrate.MigrationError, "outside -3..3"):
            self.migrate()

    def test_safe_out_of_chunk_entry_is_left_for_paper_to_filter(self):
        tick = legacy_tick(string("minecraft:fire"), 20, 64, 1, 3, priority=0)
        affected = migrate.encode_nbt("", legacy_chunk([tick]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )

        _, report_path, document = self.migrate()

        self.assertEqual(document["summary"]["changed_tick_entries"], 0)
        self.assertEqual(document["summary"]["changed_chunks"], 0)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertFalse(report["ticks"][0]["in_chunk"])
        self.assertIsNone(report["ticks"][0]["target_matches"])

        numeric = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 20, 64, 1, 3)
        bad_archive = self.root / "out-of-chunk-numeric.zip"
        make_archive(
            bad_archive,
            {
                "region/r.0.0.mca": build_region(
                    {
                        0: chunk_record(
                            migrate.encode_nbt(
                                "",
                                legacy_chunk([numeric], [(4, 64, 1, 51)]),
                            )
                        )
                    }
                )
            },
        )
        with self.assertRaisesRegex(migrate.MigrationError, "outside chunk"):
            self.migrate(
                archive=bad_archive,
                output_name="bad-world",
                report_name="bad-report.json",
            )

    def test_zero_length_region_is_preserved(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 1, 64, 1, 3)
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        make_archive(
            self.archive,
            {
                "region/r.0.0.mca": build_region({0: chunk_record(affected)}),
                "region/r.2.2.mca": b"",
            },
        )

        output, _, _ = self.migrate()

        self.assertEqual((output / "region" / "r.2.2.mca").read_bytes(), b"")

    def test_conflicting_source_datapack_refuses_in_check_mode(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 1, 64, 1, 3)
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
            {f"datapacks/{DATAPACK_NAME}/pack.mcmeta": b"different"},
        )
        parser = migrate.build_parser()
        args = parser.parse_args(
            [
                "check",
                "--source-zip",
                str(self.archive),
                "--source-sha256",
                sha256(self.archive),
                "--datapack",
                str(self.datapack),
                "--datapack-name",
                DATAPACK_NAME,
                "--report",
                str(self.root / "check.json"),
            ]
        )

        with self.assertRaisesRegex(migrate.MigrationError, f"different {DATAPACK_NAME}"):
            migrate.run(args)
        self.assertFalse((self.root / "check.json").exists())

    def test_source_hash_mismatch_refuses_before_output(self):
        make_archive(self.archive, {})
        real_hash = sha256(self.archive)
        wrong_hash = ("0" * 64) if real_hash[0] != "0" else ("1" * 64)
        args = migrate.build_parser().parse_args(
            [
                "migrate",
                "--source-zip",
                str(self.archive),
                "--source-sha256",
                wrong_hash,
                "--datapack",
                str(self.datapack),
                "--datapack-name",
                DATAPACK_NAME,
                "--output",
                str(self.root / "world"),
                "--report",
                str(self.root / "report.json"),
            ]
        )

        with self.assertRaisesRegex(migrate.MigrationError, "source SHA-256 mismatch"):
            migrate.run(args)

        self.assertFalse((self.root / "world").exists())
        self.assertFalse((self.root / "report.json").exists())
        self.assertEqual(sha256(self.archive), real_hash)

    def test_existing_output_refuses(self):
        make_archive(self.archive, {})
        output = self.root / "world"
        output.mkdir()
        marker = output / "keep.txt"
        marker.write_text("keep", encoding="utf-8")

        with self.assertRaisesRegex(migrate.MigrationError, "output already exists"):
            self.migrate()

        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
        self.assertFalse((self.root / "report.json").exists())

    def test_output_overlapping_inputs_refuse(self):
        make_archive(self.archive, {})
        # inside-datapack is a non-existent path under an input, so it reaches
        # validate_paths and must hit the overlap guard; the other two paths
        # already exist, so the earlier existing-output guard refuses them.
        cases = [
            ("inside-datapack", self.datapack / "nested", "overlaps input"),
            ("equal-archive", self.archive, "output already exists"),
            ("containing-datapack", self.root, "output already exists"),
        ]
        for label, output, expected_message in cases:
            with self.subTest(case=label):
                args = migrate.build_parser().parse_args(
                    [
                        "migrate",
                        "--source-zip",
                        str(self.archive),
                        "--source-sha256",
                        sha256(self.archive),
                        "--datapack",
                        str(self.datapack),
                        "--datapack-name",
                        DATAPACK_NAME,
                        "--output",
                        str(output),
                        "--report",
                        str(self.root / f"{label}-report.json"),
                    ]
                )
                with self.assertRaisesRegex(migrate.MigrationError, expected_message):
                    migrate.run(args)
                self.assertFalse((self.root / f"{label}-report.json").exists())
                staged = [
                    path
                    for path in self.root.iterdir()
                    if path.name.startswith(".world.staging-")
                    or path.name.startswith(f".{output.name}.staging-")
                ]
                self.assertEqual(staged, [])

    def test_report_inside_input_refuses_without_mutating_input(self):
        make_archive(self.archive, {})
        before = sorted(str(path.relative_to(self.datapack)) for path in self.datapack.rglob("*"))
        report = self.datapack / "audit.json"
        args = migrate.build_parser().parse_args(
            [
                "migrate",
                "--source-zip",
                str(self.archive),
                "--source-sha256",
                sha256(self.archive),
                "--datapack",
                str(self.datapack),
                "--datapack-name",
                DATAPACK_NAME,
                "--output",
                str(self.root / "world"),
                "--report",
                str(report),
            ]
        )

        with self.assertRaisesRegex(migrate.MigrationError, "report must not be written inside input"):
            migrate.run(args)

        self.assertFalse(report.exists())
        self.assertFalse((self.root / "world").exists())
        after = sorted(str(path.relative_to(self.datapack)) for path in self.datapack.rglob("*"))
        self.assertEqual(after, before)

    def test_missing_required_policy_arguments_are_refused(self):
        with self.assertRaises(SystemExit):
            migrate.build_parser().parse_args(
                [
                    "migrate",
                    "--source-zip",
                    str(self.archive),
                    "--datapack",
                    str(self.datapack),
                    "--datapack-name",
                    DATAPACK_NAME,
                    "--output",
                    str(self.root / "world"),
                ]
            )
        with self.assertRaises(SystemExit):
            migrate.build_parser().parse_args(
                [
                    "check",
                    "--source-zip",
                    str(self.archive),
                    "--source-sha256",
                    sha256(self.archive) if self.archive.exists() else "0" * 64,
                    "--datapack",
                    str(self.datapack),
                    "--report",
                    str(self.root / "check.json"),
                ]
            )

    def test_unsafe_datapack_names_refuse_before_output(self):
        make_archive(self.archive, {})
        valid_hash = sha256(self.archive)
        unsafe_names = [
            "",
            ".",
            "..",
            "a/b",
            "a\\b",
            "/absolute",
            "C:drive",
            "bad\x01name",
            " trailing",
            "trailing ",
        ]
        for command, extra in (
            ("check", ["--report", str(self.root / "check.json")]),
            (
                "migrate",
                [
                    "--output",
                    str(self.root / "world"),
                    "--report",
                    str(self.root / "report.json"),
                ],
            ),
        ):
            for name in unsafe_names:
                with self.subTest(command=command, name=name):
                    args = migrate.build_parser().parse_args(
                        [
                            command,
                            "--source-zip",
                            str(self.archive),
                            "--source-sha256",
                            valid_hash,
                            "--datapack",
                            str(self.datapack),
                            "--datapack-name",
                            name,
                            *extra,
                        ]
                    )
                    with self.assertRaisesRegex(migrate.MigrationError, "unsafe datapack name"):
                        migrate.run(args)
                    self.assertFalse((self.root / "world").exists())
                    self.assertFalse((self.root / "report.json").exists())
                    self.assertFalse((self.root / "check.json").exists())

    def test_zip_traversal_and_player_state_refuse(self):
        tick = legacy_tick(migrate.Tag(migrate.TAG_INT, 51), 1, 64, 1, 3)
        affected = migrate.encode_nbt("", legacy_chunk([tick], [(1, 64, 1, 51)]))
        make_archive(
            self.archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
        )
        entries, _ = migrate.inspect_archive(self.archive)
        self.assertTrue(any(entry.relative == "level.dat" for entry in entries))

        player_archive = self.root / "player.zip"
        make_archive(
            player_archive,
            {"region/r.0.0.mca": build_region({0: chunk_record(affected)})},
            {"players/uuid.dat": b"player"},
        )
        with self.assertRaisesRegex(migrate.MigrationError, "player state"):
            self.migrate(archive=player_archive, output_name="player-world", report_name="player.json")

        bad_archive = self.root / "bad.zip"
        with zipfile.ZipFile(bad_archive, "w") as archive:
            archive.writestr("../escape", b"bad")
        with self.assertRaisesRegex(migrate.MigrationError, "non-canonical ZIP member"):
            migrate.inspect_archive(bad_archive)

    def test_empty_list_kind_survives_nbt_round_trip(self):
        root = compound({"empty": tag_list(migrate.TAG_COMPOUND, [])})
        encoded = migrate.encode_nbt("", root)
        _, parsed = migrate.parse_nbt(encoded)
        self.assertEqual(parsed.value["empty"].list_kind, migrate.TAG_COMPOUND)


if __name__ == "__main__":
    unittest.main()
