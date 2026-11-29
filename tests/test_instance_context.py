"""Selection and fail-closed contracts, using disposable non-runtime fixtures."""

from dataclasses import FrozenInstanceError
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_context as context
from verify_runtime import VerificationError


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")


def tooling_fixture(root):
    """Operational inventory fixture, never an executable or accepted runtime."""
    from tooling_provenance import REQUIRED
    for relative in REQUIRED:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"# Synthetic operational identity fixture only.\n")


def fixture(root, *, render_native=True):
    """Build a source/schema fixture; it is not native acceptance evidence."""
    tooling_fixture(root)
    shutil.copytree(ROOT / "config", root / "config")
    for name in ("runtime.lock.json", "config.lock.json"):
        shutil.copyfile(ROOT / name, root / name)
    (root / "server/world").mkdir(parents=True)
    (root / "server/world/level.dat").write_bytes(b"fixture marker, not a real save")
    (root / "server/plugins").mkdir(parents=True)
    (root / "server/plugins/Geyser-Spigot.jar").write_bytes(b"fixture; integrity verified separately")
    settings = {"schema_version": 1,
                "values": {"MANAGEMENT_SERVER_SECRET": "env:UNSET_INSTANCE_TEST_SECRET"},
                "resource_packs": {"default": None, "worlds": {}}}
    write_json(root / "settings/minecraft-server.json", settings)
    catalog = json.loads((ROOT / "settings/instances.example.json").read_text(encoding="utf-8"))
    catalog["schema_version"] = 2
    catalog["backup"] = backup_document()
    catalog["instances"]["legacy"]["java"] = str(root / "jdk/bin/java")
    write_json(root / "settings/instances.json", catalog)
    if render_native:
        selected = context.load_deployment(root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
    return catalog


def fixture_plan(selected):
    """Use the real no-write builder with explicit disposable credentials."""
    from apply_config import build_selected_plan, capture_sources
    return build_selected_plan(selected, capture_sources(selected), {},
                               {"UNSET_INSTANCE_TEST_SECRET": "fixture-management-secret"})


def backup_document(**changes):
    return {"targets": ["backups"], "keep": 5, "require_all": False,
            "cold_start": {"enabled": True, "min_interval_minutes": 60}, **changes}


def declare(root, *, settings=None):
    """Declare a non-started root for isolated writer/renderer fixtures."""
    path = settings or root / "settings/minecraft-server.json"
    if not path.exists():
        write_json(path, {"schema_version": 1, "values": {}})
    catalog = json.loads((ROOT / "settings/instances.example.json").read_text(encoding="utf-8"))
    catalog.update(schema_version=2, backup=backup_document())
    catalog["instances"]["legacy"].update(settings=str(path), java=str(root / "java"))
    write_json(root / "settings/instances.json", catalog)
    return catalog


def write_admission(root):
    selected = context.load_deployment(root).select(for_start=False)
    report = root / "reports/fixture.md"
    report.parent.mkdir(exist_ok=True)
    report.write_text("Unit test schema fixture only; not native acceptance evidence.\n", encoding="utf-8")
    document = {
        "schema_version": 2, "profile_sha256": selected.profile_sha256,
        "runtime_lock_sha256": hashlib.sha256(selected.runtime_lock_path.read_bytes()).hexdigest(),
        "config_lock_sha256": hashlib.sha256(selected.config_lock_path.read_bytes()).hexdigest(),
        "platforms": ["windows", "linux"], "readiness_adapter": context.READINESS_ADAPTER,
        "evidence": {name: {"path": "reports/fixture.md", "sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
                     for name in context.EVIDENCE_CATEGORIES},
    }
    write_json(selected.admission_path, document)
    return document


class InstanceContextTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-context-"))

    def catalog(self, document):
        write_json(self.root / "settings/instances.json", document)

    def test_missing_catalog_requires_explicit_migration_without_creating_state(self):
        self.enterContext(patch.dict(os.environ, {"JAVA": "test-java"}))
        with self.assertRaisesRegex(VerificationError, "migrat|catalog"):
            context.resolve_context(self.root)
        self.assertEqual([], list(self.root.iterdir()))

    def test_explicit_legacy_world_requires_real_regular_marker(self):
        fixture(self.root)
        write_admission(self.root)
        with self.assertRaisesRegex(VerificationError, "marker"):
            context.resolve_context(self.root, world="trials")
        (self.root / "server/trials").mkdir(parents=True)
        (self.root / "server/trials/level.dat").write_bytes(b"fixture")
        self.assertEqual("trials", context.resolve_context(self.root, world="trials").world)
        for name in ("", "../trials", "trials & command"):
            with self.assertRaises(VerificationError):
                context.resolve_context(self.root, world=name)

    def test_present_invalid_catalog_never_falls_back(self):
        for payload in ("{", '{"schema_version":1,"schema_version":1}', "null", "{}", '{"schema_version":NaN}'):
            self.root.joinpath("settings").mkdir(exist_ok=True)
            self.root.joinpath("settings/instances.json").write_text(payload, encoding="utf-8")
            with self.assertRaises(VerificationError):
                context.load_deployment(self.root)

    def test_unknown_schema_keys_and_wrong_types_fail(self):
        catalog = fixture(self.root)
        cases = [{**catalog, "schema_version": True}, {**catalog, "future": {}},
                 {**catalog, "timeouts": {"stop": True}}, {**catalog, "timeouts": {"announce": 301}},
                 {**catalog, "deployment_id": "not-a-uuid"}, {**catalog, "default_instance": "missing"}]
        for document in cases:
            with self.subTest(document=document):
                self.catalog(document)
                with self.assertRaises(VerificationError):
                    context.load_deployment(self.root)

    def test_ids_reserved_root_profile_and_version_are_exact(self):
        catalog = fixture(self.root)
        for name in ("Legacy", "con", "com1", "_legacy", "legacy.extra"):
            changed = {**catalog, "instances": {name: catalog["instances"]["legacy"]}, "default_instance": name}
            self.catalog(changed)
            with self.assertRaises(VerificationError):
                context.load_deployment(self.root)
        for raw in ("server/", "./server", str(self.root / "server")):
            catalog["instances"]["legacy"]["directory"] = raw
            self.catalog(catalog)
            with self.assertRaisesRegex(VerificationError, "reserved"):
                context.load_deployment(self.root)

    def test_context_is_immutable_and_does_not_resolve_secret(self):
        fixture(self.root)
        result = context.load_deployment(self.root).select(for_start=False)
        self.assertEqual("env:UNSET_INSTANCE_TEST_SECRET", result.settings_document["values"]["MANAGEMENT_SERVER_SECRET"])
        self.assertEqual((self.root / "backups/legacy",), result.backup_targets)
        self.assertEqual(self.root / ".tmp/startup/legacy/server.properties", result.generated_properties_path)
        with self.assertRaises(FrozenInstanceError):
            result.java = "changed"
        with self.assertRaises(TypeError):
            result.settings_document["values"]["MANAGEMENT_SERVER_SECRET"] = "changed"
        with self.assertRaises(TypeError):
            result.profile_document["jvm_args"][0] = "changed"

    def test_start_requires_prepared_world_but_does_not_create_admission(self):
        fixture(self.root)
        deployment = context.load_deployment(self.root)
        self.assertEqual(["legacy"], list(deployment.instances))
        self.assertEqual("world", deployment.select().world)
        self.assertFalse(deployment.select().admission_path.exists())
        self.assertEqual("world", context.resolve_context(self.root).world)
        (self.root / "server/world/level.dat").unlink()
        with self.assertRaisesRegex(VerificationError, "marker"):
            context.resolve_context(self.root)

    def test_template_or_root_runtime_drift_refused_without_rendering(self):
        fixture(self.root)
        write_admission(self.root)
        path = self.root / "config/server.properties"
        before = (self.root / "server/server.properties").read_bytes()
        path.write_bytes(path.read_bytes() + b"\nchanged=true\n")
        with self.assertRaisesRegex(VerificationError, "drifted"):
            context.resolve_context(self.root)
        self.assertEqual(before, (self.root / "server/server.properties").read_bytes())
        shutil.copyfile(ROOT / "config/server.properties", path)
        lock = json.loads((self.root / "runtime.lock.json").read_text(encoding="utf-8"))
        lock["artifacts"][0]["build"] = "136"
        write_json(self.root / "runtime.lock.json", lock)
        with self.assertRaisesRegex(VerificationError, "baseline"):
            context.resolve_context(self.root)

    def test_selected_sources_cannot_change_before_use(self):
        catalog = fixture(self.root)
        write_admission(self.root)
        selected = context.resolve_context(self.root)
        catalog["timeouts"]["stop"] = 121
        self.catalog(catalog)
        with self.assertRaisesRegex(VerificationError, "catalog changed"):
            context.validate_admission(selected)
        catalog["timeouts"]["stop"] = 120
        self.catalog(catalog)
        path = self.root / "settings/minecraft-server.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["resource_packs"]["worlds"]["changed"] = None
        write_json(path, settings)
        with self.assertRaisesRegex(VerificationError, "settings changed"):
            context.validate_admission(selected)

    def test_admission_binds_exact_bytes_platform_adapter_and_complete_evidence(self):
        fixture(self.root)
        good = write_admission(self.root)
        selected = context.load_deployment(self.root).select(for_start=False)
        for document in ({**good, "profile_sha256": "0" * 64}, {**good, "readiness_adapter": "arbitrary.py"},
                         {**good, "platforms": ["darwin"]}, {**good, "platforms": ["linux", "linux"]},
                         {**good, "evidence": {}}, {**good, "unknown": True}):
            write_json(selected.admission_path, document)
            with self.assertRaises(VerificationError):
                context.validate_admission(selected)
        write_json(selected.admission_path, {**good, "platforms": ["linux"]})
        with self.assertRaisesRegex(VerificationError, "not admitted"):
            context.validate_admission(selected, platform="windows")
        write_json(selected.admission_path, good)
        (self.root / "runtime.lock.json").write_bytes(selected.runtime_lock_path.read_bytes() + b"\n")
        with self.assertRaisesRegex(VerificationError, "stale"):
            context.validate_admission(selected)

    def test_valid_config_lock_change_records_stale_admission_without_blocking_generation(self):
        import instance_backup
        fixture(self.root)
        write_admission(self.root)
        selected = context.load_deployment(self.root).select(for_start=False)
        admission = selected.admission_path.read_bytes()
        selected.config_lock_path.write_bytes(selected.config_lock_path.read_bytes() + b"\n")
        current = context.load_deployment(self.root).select()
        before = {path.relative_to(self.root): path.read_bytes()
                  for path in self.root.rglob("*") if path.is_file()}
        self.assertTrue(all(status == "UNCHANGED" for status, *_ in fixture_plan(current)))
        self.assertEqual("world", current.world)
        captured = instance_backup.capture_context_provenance(current, generation="fixture",
            argv=("java", "-jar", "paper-server.jar"), implementation_revision="fixture")
        observation = json.loads(dict(captured.files)["admission-observation.json"])
        self.assertEqual("stale", observation["status"])
        self.assertEqual(["source-digest-mismatch"], observation["reasons"])
        with self.assertRaisesRegex(VerificationError, "stale"):
            context.validate_admission(current)
        self.assertEqual(admission, selected.admission_path.read_bytes())
        self.assertEqual(before, {path.relative_to(self.root): path.read_bytes()
                                  for path in self.root.rglob("*") if path.is_file()})

    def test_native_implicit_name_with_spaces_is_safe_but_path_or_reserved_name_is_not(self):
        fixture(self.root)
        write_admission(self.root)
        (self.root / "server/My World").mkdir()
        (self.root / "server/My World/level.dat").write_bytes(b"fixture")
        path = self.root / "server/server.properties"
        path.write_text("level-name=My World\n", encoding="utf-8")
        self.assertEqual("My World", context.resolve_context(self.root).world)
        for name in ("../world", "config", ".instance-control"):
            path.write_text(f"level-name={name}\n", encoding="utf-8")
            with self.assertRaises(VerificationError):
                context.resolve_context(self.root)

    def test_backup_cannot_overlap_any_instance_or_settings_control_source(self):
        catalog = fixture(self.root)
        for target in ("server/nested", "settings/sub", "var", "config", "profiles/x", ".", "backups/../server"):
            catalog["backup"]["targets"] = [target]
            self.catalog(catalog)
            with self.subTest(target=target), self.assertRaisesRegex(VerificationError, "overlap"):
                context.load_deployment(self.root)
        catalog["backup"]["targets"] = ["backups", "backups/nested"]
        self.catalog(catalog)
        with self.assertRaisesRegex(VerificationError, "duplicate or contain"):
            context.load_deployment(self.root)

    def test_instance_nesting_case_alias_settings_sharing_and_control_overlap(self):
        catalog = fixture(self.root)
        profile_dir = self.root / "profiles/baseline"
        profile_dir.mkdir(parents=True)
        write_json(profile_dir / "profile.json", context.baseline_profile())
        other = {"profile": "profiles/baseline", "directory": "server/nested",
                 "settings": "settings/other.json", "java": str(self.root / "java")}
        shutil.copyfile(self.root / "settings/minecraft-server.json", self.root / "settings/other.json")
        catalog["instances"]["other"] = other
        for directory in ("server/nested", "SERVER", "config/data", "settings/data"):
            other["directory"] = directory
            self.catalog(catalog)
            with self.assertRaisesRegex(VerificationError, "overlap"):
                context.load_deployment(self.root)
        other["directory"] = "instances/other"
        other["settings"] = "settings/minecraft-server.json"
        self.catalog(catalog)
        with self.assertRaisesRegex(VerificationError, "separate settings"):
            context.load_deployment(self.root)
        del catalog["instances"]["other"]
        catalog["control_dir"] = "settings/control"
        self.catalog(catalog)
        with self.assertRaisesRegex(VerificationError, "overlap"):
            context.load_deployment(self.root)

    def test_profile_argv_rejects_entrypoints_agents_shell_and_duplicate_heap(self):
        for args in (["-jar"], ["-javaagent:agent.jar"], ["@args"], ["-cp", "other"],
                     ["-Duser.dir=elsewhere"], ["-Xmx4G;echo bad"], ["-Xmx4G", "-Xmx2G"], "-Xmx4G"):
            with self.subTest(args=args), self.assertRaises(VerificationError):
                context._descriptor({**context.baseline_profile(), "jvm_args": args})

    def test_linked_descendants_and_lexical_link_dotdot_are_refused(self):
        fixture(self.root)
        write_admission(self.root)
        outside = self.root / "outside"
        outside.mkdir()
        link = self.root / "server/plugins/linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit symlink creation")
        with self.assertRaisesRegex(VerificationError, "links|junctions"):
            context.resolve_context(self.root)
        with self.assertRaisesRegex(VerificationError, "links|junctions"):
            context.checked_path(link / ".." / "safe")

    def test_hard_linked_writable_state_is_refused(self):
        fixture(self.root)
        write_admission(self.root)
        source = self.root / "server/world/player.dat"
        source.write_bytes(b"player fixture")
        os.link(source, self.root / "shared-player.dat")
        with self.assertRaisesRegex(VerificationError, "hard links"):
            context.resolve_context(self.root)

    def test_endpoints_reject_public_targets_tls_collision_and_wrong_shapes(self):
        catalog = fixture(self.root)
        for target in ("127.0.0.1:25567", "0.0.0.0:25565", "localhost:25565", "127.0.0.1:19132", "127.0.0.1:0"):
            catalog["entry"]["java_target"] = target
            self.catalog(catalog)
            with self.subTest(target=target), self.assertRaises(VerificationError):
                context.load_deployment(self.root)


if __name__ == "__main__":
    unittest.main()
