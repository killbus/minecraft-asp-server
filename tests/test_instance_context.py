"""Selection and fail-closed contracts, using disposable non-runtime fixtures."""

import json
import os
import shutil
import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
BASELINE_ID = "paper-26-2-b135"
BASELINE = ROOT / "baselines" / BASELINE_ID
BASELINE_PROFILE_REL = f"profiles/{BASELINE_ID}"
sys.path.insert(0, str(ROOT / "scripts"))
import instance_context as context
from verify_runtime import VerificationError


def baseline_profile():
    return json.loads((BASELINE / "profile.json").read_text(encoding="utf-8"))


def copy_baseline_profile(root, profile_id=BASELINE_ID):
    destination = root / "profiles" / profile_id
    if not destination.exists():
        shutil.copytree(BASELINE, destination)
    return destination


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")


def tooling_fixture(root):
    """Operational inventory fixture, never an executable or accepted runtime."""
    for relative in (
        "scripts/serverctl.py",
        "scripts/instance_backup.py",
        "scripts/instance_context.py",
        "scripts/instance_lifecycle.py",
        "requirements.txt",
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"# Synthetic operational identity fixture only.\n")


def fixture(root, *, render_native=True):
    """Build a source/schema fixture; runtime bytes remain synthetic."""
    tooling_fixture(root)
    copy_baseline_profile(root)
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
    catalog["default_instance"] = "legacy"
    catalog["instances"] = {
        "legacy": {
            "profile": BASELINE_PROFILE_REL,
            "directory": "server",
            "settings": "settings/minecraft-server.json",
            "java": str(root / "jdk/bin/java"),
        }
    }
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
    return {"targets": ["backups/duplicacy"], "retention": ["0:180", "7:30", "1:7"], "require_all": False,
            "cold_start": {"enabled": True, "min_interval_minutes": 60}, **changes}


def declare(root, *, settings=None):
    """Declare a non-started root for isolated writer/renderer fixtures."""
    copy_baseline_profile(root)
    path = settings or root / "settings/minecraft-server.json"
    if not path.exists():
        write_json(path, {"schema_version": 1, "values": {}})
    catalog = json.loads((ROOT / "settings/instances.example.json").read_text(encoding="utf-8"))
    catalog.update(schema_version=2, backup=backup_document(), default_instance="legacy")
    catalog["instances"] = {
        "legacy": {
            "profile": BASELINE_PROFILE_REL,
            "directory": "server",
            "settings": str(path),
            "java": str(root / "java"),
        }
    }
    write_json(root / "settings/instances.json", catalog)
    return catalog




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

    def test_single_world_invariant_rejects_second_native_save(self):
        fixture(self.root)
        (self.root / "server/trials").mkdir()
        (self.root / "server/trials/level.dat").write_bytes(b"fixture")
        with self.assertRaisesRegex(VerificationError, "per-world per-instance"):
            context.validate_single_world(self.root / "server")
        with self.assertRaisesRegex(VerificationError, "per-world per-instance"):
            context.resolve_context(self.root)

    def test_single_world_invariant_accepts_dimension_companions(self):
        fixture(self.root)
        for name in ("world_nether", "world_the_end"):
            (self.root / "server" / name).mkdir()
            (self.root / "server" / name / "level.dat").write_bytes(b"fixture")
        context.validate_single_world(self.root / "server")
        self.assertEqual("world", context.resolve_context(self.root).world)

    def test_single_world_invariant_prefers_declared_level_name(self):
        fixture(self.root)
        # Rename the sole save to trials; world_nether then accompanies it.
        (self.root / "server/world").rename(self.root / "server/trials")
        (self.root / "server/trials/level.dat").write_bytes(b"fixture")
        (self.root / "server/trials_nether").mkdir()
        (self.root / "server/trials_nether/level.dat").write_bytes(b"fixture")
        path = self.root / "server/server.properties"
        path.write_text("level-name=trials\n", encoding="utf-8")
        context.validate_single_world(self.root / "server")
        with self.assertRaisesRegex(VerificationError, "alongside world"):
            context.validate_single_world(self.root / "server", "world")

    def test_single_world_reserved_top_level_never_counts_as_save(self):
        fixture(self.root)
        for name in (".instance-control", ".tmp", ".duplicacy", "logs", "cache",
                     "libraries", "versions", "config", "plugins"):
            directory = self.root / "server" / name
            directory.mkdir(exist_ok=True)
            (directory / "level.dat").write_bytes(b"runtime state, not a save")
        (self.root / "server/paper-server.jar").write_bytes(b"runtime")
        context.validate_single_world(self.root / "server")
        self.assertEqual("world", context.resolve_context(self.root).world)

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

    def test_ids_and_profile_path_rules_reject_root_adapter(self):
        catalog = fixture(self.root)
        for name in ("Legacy", "con", "com1", "_legacy", "legacy.extra"):
            changed = {**catalog, "instances": {name: catalog["instances"]["legacy"]}, "default_instance": name}
            self.catalog(changed)
            with self.assertRaises(VerificationError):
                context.load_deployment(self.root)
        for raw in (".", f"./{BASELINE_PROFILE_REL}", f"baselines/{BASELINE_ID}"):
            catalog["instances"]["legacy"]["profile"] = raw
            self.catalog(catalog)
            with self.assertRaisesRegex(VerificationError, "profiles/<profile-id>"):
                context.load_deployment(self.root)

    def test_context_is_immutable_and_does_not_resolve_secret(self):
        fixture(self.root)
        result = context.load_deployment(self.root).select(for_start=False)
        self.assertEqual("env:UNSET_INSTANCE_TEST_SECRET", result.settings_document["values"]["MANAGEMENT_SERVER_SECRET"])
        self.assertEqual((str(self.root / "backups/duplicacy"),), result.backup_targets)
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
        self.assertFalse((self.root / "profiles/legacy-root/admission.json").exists())
        self.assertEqual("world", context.resolve_context(self.root).world)
        (self.root / "server/world/level.dat").unlink()
        with self.assertRaisesRegex(VerificationError, "marker"):
            context.resolve_context(self.root)

    def test_template_or_profile_runtime_drift_refused_without_rendering(self):
        fixture(self.root)
        profile = self.root / BASELINE_PROFILE_REL
        path = profile / "config/server.properties"
        before = (self.root / "server/server.properties").read_bytes()
        path.write_bytes(path.read_bytes() + b"\nchanged=true\n")
        with self.assertRaisesRegex(VerificationError, "drifted"):
            context.resolve_context(self.root)
        self.assertEqual(before, (self.root / "server/server.properties").read_bytes())
        shutil.copyfile(BASELINE / "config/server.properties", path)
        lock = json.loads((profile / "runtime.lock.json").read_text(encoding="utf-8"))
        lock["artifacts"][0]["version"] = "26.3"
        write_json(profile / "runtime.lock.json", lock)
        with self.assertRaisesRegex(VerificationError, "release/build"):
            context.resolve_context(self.root)

    def test_selected_sources_cannot_change_before_use(self):
        catalog = fixture(self.root)
        selected = context.resolve_context(self.root)
        catalog["timeouts"]["stop"] = 121
        self.catalog(catalog)
        with self.assertRaisesRegex(VerificationError, "catalog changed"):
            context.validate_sources(selected)
        catalog["timeouts"]["stop"] = 120
        self.catalog(catalog)
        path = self.root / "settings/minecraft-server.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["resource_packs"]["worlds"]["changed"] = None
        write_json(path, settings)
        with self.assertRaisesRegex(VerificationError, "settings changed"):
            context.validate_sources(selected)



    def test_native_implicit_name_with_spaces_is_safe_but_path_or_reserved_name_is_not(self):
        fixture(self.root)
        # The single native save is renamed; two saves would violate per-world per-instance.
        (self.root / "server/world").rename(self.root / "server/My World")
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
        for target in ("server/nested", "settings/sub", "var", "baselines", "profiles/x", ".", "backups/../server"):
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
        write_json(profile_dir / "profile.json", baseline_profile())
        other = {"profile": "profiles/baseline", "directory": "server/nested",
                 "settings": "settings/other.json", "java": str(self.root / "java")}
        shutil.copyfile(self.root / "settings/minecraft-server.json", self.root / "settings/other.json")
        catalog["instances"]["other"] = other
        for directory in ("server/nested", "SERVER", "baselines/data", "settings/data"):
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
                context._descriptor({**baseline_profile(), "jvm_args": args})

    def test_linked_descendants_and_lexical_link_dotdot_are_refused(self):
        fixture(self.root)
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
