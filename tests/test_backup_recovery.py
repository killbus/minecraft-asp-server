"""Layout5 source-loss reconstruction and semantic archive verification fixtures."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests import scratch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backup_recovery as recovery
import instance_backup as backup
from admission_evidence import EVIDENCE_CATEGORIES, evidence_payload_name
from admission_observation import evaluate_observation
from resource_pack_assets import derive_slots
from backup_policy import decode_backup_policy
from tooling_provenance import capture_tooling, validate_tooling_current
from verify_runtime import VerificationError
from tests.test_instance_context import backup_document, tooling_fixture

DEPLOYMENT = "48d4bd9e-bb81-4904-865b-1c255cb26a28"
ENTRY = {"java_target": "127.0.0.1:25565", "signalling_target": "127.0.0.1:19132",
         "media_target": "127.0.0.1:19132", "geyser_advertise_address": "bedrock.example.com:34003"}


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def fixture(root):
    """Minimal ordinary profile; all native/runtime bytes are synthetic."""
    root = Path(root)
    profile = root / "profiles/paper"
    server = root / "instances/alpha"
    settings = root / "settings/alpha.json"
    catalog = {"schema_version": 2, "deployment_id": DEPLOYMENT, "default_instance": "beta",
               "control_dir": "control", "entry": ENTRY, "backup": backup_document(),
               "timeouts": {"announce": 4, "stop": 123, "ready": 177},
               "instances": {name: {"profile": "profiles/paper", "directory": f"instances/{name}",
                                     "settings": f"settings/{name}.json", "java": "jdk/bin/java"}
                             for name in ("alpha", "beta")}}
    descriptor = {"schema_version": 1, "engine": "paper", "minecraft_version": "26.2",
                  "java_major": 25, "jvm_args": ["-Xms2G"]}
    runtime = {"schema_version": 1, "datapack_directories": [], "artifacts": [{
        "id": "paper", "kind": "server", "path": "paper-server.jar", "version": "26.2", "build": "135",
        "source": "https://example.invalid/paper", "sha256": recovery.digest(b"runtime excluded")} ]}
    template = b"source template ${SECRET}"
    config = {"schema_version": 1, "files": [{"path": "server.properties", "class": "source",
               "sha256": recovery.digest(template), "placeholders": [{"name": "SECRET", "default": None}]}]}
    report = b"Synthetic schema evidence only. No native acceptance.\r\n"
    admission = {"schema_version": 2, "profile_sha256": recovery.digest(encoded(descriptor)),
                 "runtime_lock_sha256": recovery.digest(encoded(runtime)),
                 "config_lock_sha256": recovery.digest(encoded(config)), "platforms": ["linux", "windows"],
                 "readiness_adapter": "paper-geyser-nethernet-v1", "evidence": {
                     category: {"path": "profiles/paper/evidence/native.md", "sha256": recovery.digest(report)}
                     for category in EVIDENCE_CATEGORIES}}
    document = {"schema_version": 1, "values": {"SECRET": "env:UNRESOLVED"}}
    for path, payload in {
        profile / "profile.json": encoded(descriptor), profile / "runtime.lock.json": encoded(runtime),
        profile / "config.lock.json": encoded(config), profile / "admission.json": encoded(admission),
        profile / "config/server.properties": template, profile / "evidence/native.md": report,
        settings: encoded(document), root / "settings/beta.json": b'{"schema_version":1,"values":{}}',
        root / "settings/instances.json": encoded(catalog), server / "paper-server.jar": b"runtime excluded",
        server / "world/level.dat": b"native marker", server / "world/playerdata/player.dat": b"player alpha",
    }.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    (root / "instances/beta").mkdir(parents=True)
    tooling_fixture(root)
    tooling = capture_tooling(root)
    mapping = {"schema_version": 2, "deployment_id": DEPLOYMENT, "instance_id": "alpha",
               "instance": catalog["instances"]["alpha"], "entry": ENTRY, "backup": catalog["backup"],
               "backup_resolved_targets": [str(root / "backups")]}
    context = SimpleNamespace(repository=root, catalog_path=root / "settings/instances.json", profile_dir=profile,
                              profile_path=profile / "profile.json", admission_path=profile / "admission.json",
                              settings_path=settings, data_dir=server, control_dir=root / "control")
    sources = {name: (profile / name).read_bytes() for name in ("profile.json", "runtime.lock.json",
                                                              "config.lock.json", "admission.json")}
    sources.update({"settings.json": settings.read_bytes(), "deployment.json": encoded(catalog),
                    "tooling.json": encoded(tooling.document()), "config/server.properties": template,
                    evidence_payload_name("native.md", recovery.digest(report)): report})
    packs = {"schema_version": 1, "slots": derive_slots(document, b""), "assets": []}
    sources["packs.json"] = encoded(packs)
    sources["admission-observation.json"] = encoded(evaluate_observation(sources["admission.json"],
        {"profiles/paper/evidence/native.md": report}, sources, platform="windows" if os.name == "nt" else "linux"))
    sources["recovery.json"] = encoded(recovery.recovery_document(context, sources["config.lock.json"], sources["settings.json"], packs))
    return sources, mapping, tooling


def recapture(sources, mapping, tooling):
    return backup.capture_provenance(sources=sources, generation="generation-a", effective_save="world",
                                     argv=("java", "-jar", "paper-server.jar"),
                                     implementation_revision=tooling.revision, catalog_mapping=mapping)


def refresh_observation(files):
    """An intentional fixture edit supplies a new truthful observation."""
    from admission_observation import recognized_reports, _interpret
    raw = files.get("admission.json")
    document, _, _ = _interpret(raw)
    reports = {}
    for name, expected in recognized_reports(document).items():
        reports[name] = files.get(evidence_payload_name(name, expected))
    files["admission-observation.json"] = encoded(evaluate_observation(raw, reports, files,
        platform="windows" if os.name == "nt" else "linux"))


class BackupRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("recovery-"))
        self.original = self.root / "original"
        self.sources, self.mapping, self.tooling = fixture(self.original)

    def documents(self):
        return dict(recapture(self.sources, self.mapping, self.tooling).files)

    def test_input_inventory_precedence_defaults_and_pack_entry_ownership(self):
        manifest = {"one": {"placeholders": {"LITERAL": None, "ENV": "fallback", "REQUIRED": None,
                    "DEFAULT": "one", "MIXED": "one", "PACK_URL": None, "PAPER_SERVER_PORT": None}},
                    "two": {"placeholders": {"DEFAULT": "two", "MIXED": None}}}
        settings = {"schema_version": 1, "values": {"LITERAL": "sensitive literal", "ENV": "env:SECRET_SOURCE",
                    "PACK_URL": "env:IGNORED_PACK"}, "resource_packs": {"default": None, "worlds": {}}}
        with patch.dict(os.environ, {"SECRET_SOURCE": "never-record-this", "DEFAULT": "override"}):
            inputs = recovery.input_inventory(manifest, settings)
        by_name = {item["name"]: item for item in inputs}
        self.assertEqual({"LITERAL", "ENV", "REQUIRED", "DEFAULT", "MIXED"}, set(by_name))
        self.assertEqual("literal", by_name["LITERAL"]["kind"])
        self.assertEqual("SECRET_SOURCE", by_name["ENV"]["environment"])
        self.assertEqual("ambient-with-default", by_name["DEFAULT"]["kind"])
        self.assertFalse(by_name["MIXED"]["defaults_complete"])
        self.assertEqual("ambient-required", by_name["REQUIRED"]["kind"])
        self.assertNotIn("sensitive literal", json.dumps(inputs))
        self.assertNotIn("never-record-this", json.dumps(inputs))
        del settings["resource_packs"]
        self.assertIn("PACK_URL", {item["name"] for item in recovery.input_inventory(manifest, settings)})

    def test_hash_consistent_incomplete_or_incoherent_sources_refuse(self):
        base = self.documents()
        for name in ("deployment.json", "tooling.json", "recovery.json", "config/server.properties",
                     next(name for name in base if name.startswith("evidence/"))):
            damaged = {key: value for key, value in base.items() if key != name}
            with self.subTest(missing=name), self.assertRaises(VerificationError):
                recovery.validate_provenance(damaged, self.tooling.revision)
        mutations = {
            "deployment.json": lambda value: value.update(default_instance="absent"),
            "recovery.json": lambda value: value.update(inputs=[]),
            "catalog.json": lambda value: value["instance"].update(java="elsewhere/java"),
            "tooling.json": lambda value: value.update(requirements_text="changed"),
            "admission.json": lambda value: value.update(profile_sha256="a" * 64),
        }
        for name, mutate in mutations.items():
            value = json.loads(base[name]); mutate(value)
            with self.subTest(mutation=name), self.assertRaises(VerificationError):
                recovery.validate_provenance({**base, name: encoded(value)}, self.tooling.revision)
        for name in ("evidence/unreferenced.md", "config/extra.properties", "extra.json"):
            with self.subTest(extra=name), self.assertRaises(VerificationError):
                recovery.validate_provenance({**base, name: b"extra"}, self.tooling.revision)

    def test_supported_external_relative_declarations_and_both_archived_flavors(self):
        base = self.documents()
        for flavor, repository in (("posix", "/missing/repository"), ("windows", "Z:\\Missing\\Repository")):
            files = dict(base)
            deployment = json.loads(files["deployment.json"])
            deployment["instances"]["alpha"]["settings"] = "../external/alpha.json"
            deployment["backup"]["targets"] = ["../offline-disk/backups"]
            mapping = json.loads(files["catalog.json"])
            mapping["instance"] = deployment["instances"]["alpha"]
            mapping["backup"] = deployment["backup"]
            document = json.loads(files["recovery.json"])
            path = recovery._path(repository, flavor)
            binding = document["binding"]
            binding.update(path_flavor=flavor, repository=repository,
                           catalog=str(path / "settings/instances.json"), profile_dir=str(path / "profiles/paper"),
                           profile_descriptor=str(path / "profiles/paper/profile.json"),
                           admission=str(path / "profiles/paper/admission.json"),
                           settings=str(path.parent / "external/alpha.json"), data_dir=str(path / "instances/alpha"),
                           control_dir=str(path / "control"), pack_root=str(path / "public/packs"))
            mapping["backup_resolved_targets"] = [str(path.parent / "offline-disk/backups")]
            files.update({"deployment.json": encoded(deployment), "catalog.json": encoded(mapping), "recovery.json": encoded(document)})
            with self.subTest(flavor=flavor), patch.object(Path, "resolve", side_effect=AssertionError("must not resolve host paths")):
                recovery.validate_provenance(files, self.tooling.revision)
            binding["settings"] = str(path / "wrong/settings.json")
            with self.assertRaisesRegex(VerificationError, "binding"):
                recovery.validate_provenance({**files, "recovery.json": encoded(document)}, self.tooling.revision)

    def test_canonical_paths_reject_aliases_and_foreign_forms(self):
        for flavor, values in {
            "posix": ("/repo/../settings", "/repo//settings", "//server/share", "C:/repo", "/repo/a\x7f"),
            "windows": ("C:relative", "\\implicit", "C:\\repo\\NUL.md", "C:\\repo\\foo.",
                        "C:\\repo\\x~1", "C:\\repo\\..\\x", "\\\\server\\share", "C:/repo//a"),
        }.items():
            for value in values:
                with self.subTest(flavor=flavor, value=value), self.assertRaises(VerificationError):
                    recovery._path(value, flavor)

    def test_source_loss_reconstruction_preserves_exact_catalog_reports_and_selected_inputs(self):
        archive_base = self.root / "archives"
        policy = backup_document(targets=[str(archive_base)])
        mapping = {**self.mapping, "backup": policy, "backup_resolved_targets": [str(archive_base)]}
        sources = dict(self.sources)
        deployment = json.loads(sources["deployment.json"]); deployment["backup"] = policy
        sources["deployment.json"] = encoded(deployment)
        captured = recapture(sources, mapping, self.tooling)
        request = backup.SnapshotRequest(DEPLOYMENT, "alpha", self.original / "instances/alpha", (archive_base,),
                                         (self.original,), captured, decode_backup_policy(policy))
        result = backup.create_snapshot(request)
        self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        supplied_tooling = self.root / "external-tooling"
        shutil.copytree(self.original / "scripts", supplied_tooling / "scripts")
        shutil.copyfile(self.original / "requirements.txt", supplied_tooling / "requirements.txt")
        original_bytes = dict(captured.files)
        # Controlled disposable source loss. Absolute resolved boundary is checked
        # before the recursive operation on Windows as well as other platforms.
        original = self.original.resolve()
        self.assertTrue(original.is_relative_to(self.root.resolve()))
        shutil.rmtree(original)
        self.assertFalse(original.exists())
        backup.verify_snapshot(snapshot)
        validate_tooling_current(supplied_tooling, self.tooling)
        restored = self.root / "recovered"
        profile = restored / "profiles/paper"
        for name in ("profile.json", "admission.json", "runtime.lock.json", "config.lock.json"):
            destination = profile / name; destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((snapshot / "provenance" / name).read_bytes())
        for name, payload in original_bytes.items():
            if name.startswith("config/"):
                destination = profile / name; destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(payload)
        admission = json.loads(original_bytes["admission.json"])
        for item in admission["evidence"].values():
            destination = restored / item["path"]; destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(original_bytes[evidence_payload_name(item["path"], item["sha256"])])
        settings = restored / "settings/alpha.json"; settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_bytes(original_bytes["settings.json"])
        evidence_catalog = restored / "deployment-captured.json"
        evidence_catalog.write_bytes(original_bytes["deployment.json"])
        working = json.loads(evidence_catalog.read_bytes())
        working["instances"] = {"alpha": working["instances"]["alpha"]}
        working["default_instance"] = "alpha"
        (settings.parent / "instances.json").write_bytes(encoded(working))
        shutil.copytree(snapshot / "data", restored / "instances/alpha")
        (restored / "instances/alpha/paper-server.jar").write_bytes(b"runtime excluded")
        from instance_context import load_deployment, validate_admission
        from verify_runtime import read_lock, verify
        from apply_config import parse_manifest, plan
        selected = load_deployment(restored).select(for_start=False)
        validate_admission(selected)
        self.assertTrue(all(status == "OK" for status, _, _ in verify(read_lock(profile / "runtime.lock.json"), selected.data_dir)))
        planned = plan(profile / "config", selected.data_dir, parse_manifest(original_bytes["config.lock.json"]),
                       {}, {"SECRET": "explicit-fixture-only"}, environment={})
        self.assertEqual(1, len(planned))
        self.assertEqual(original_bytes["deployment.json"], evidence_catalog.read_bytes())
        self.assertEqual({"alpha", "beta"}, set(json.loads(evidence_catalog.read_bytes())["instances"]))
        self.assertEqual({"alpha"}, set(load_deployment(restored).instances))
        self.assertEqual(original_bytes["settings.json"], settings.read_bytes())

    def test_root_adapter_capture_retains_synthesized_descriptor_and_evidence_binding(self):
        from tests.test_instance_context import fixture as root_fixture, write_admission
        from instance_context import load_deployment, baseline_profile, canonical_json
        root = self.root / "root-adapter"
        root.mkdir()
        root_fixture(root, render_native=False)
        write_admission(root)
        context = replace(load_deployment(root).select(for_start=False), world="world")
        captured = backup.capture_context_provenance(context, generation="fixture-generation", argv=("java",))
        files = dict(captured.files)
        self.assertEqual(canonical_json(baseline_profile()), files["profile.json"])
        document = json.loads(files["recovery.json"])
        self.assertTrue(document["binding"]["root_adapter"])
        self.assertIsNone(document["binding"]["profile_descriptor"])
        self.assertEqual(str(root / "profiles/legacy-root/admission.json"), document["binding"]["admission"])
        recovery.validate_provenance(files, captured.implementation_revision)
        document["binding"]["admission"] = str(root / "admission.json")
        with self.assertRaisesRegex(VerificationError, "binding"):
            recovery.validate_provenance({**files, "recovery.json": encoded(document)}, captured.implementation_revision)

    def test_fresh_capture_rechecks_full_catalog_and_report_bytes_before_returning(self):
        from instance_context import load_deployment
        context = replace(load_deployment(self.original).select("alpha", for_start=False), world="world")
        original_capture = backup.capture_provenance
        for name in ("settings/instances.json", "profiles/paper/evidence/native.md"):
            source = self.original / name
            before = source.read_bytes()
            def mutate(**arguments):
                captured = original_capture(**arguments)
                source.write_bytes(before + b" \n")
                return captured
            with self.subTest(source=name), patch("instance_context.validate_profile_bundle"), \
                    patch.object(backup, "capture_provenance", side_effect=mutate), self.assertRaises(VerificationError):
                backup.capture_context_provenance(context, generation="fixture-generation", argv=("java",), tooling=self.tooling)
            source.write_bytes(before)
        self.assertFalse((self.original / "backups").exists())

    def test_archived_report_paths_cannot_reference_any_declared_data_settings_or_config(self):
        base = self.documents()
        for target in ("instances/beta/log.md", "settings/beta.json", "profiles/paper/config/report.md",
                       "control/report.md", ".tmp/report.md"):
            admission = json.loads(base["admission.json"])
            for item in admission["evidence"].values():
                item["path"] = target
            files = {name: value for name, value in base.items() if not name.startswith("evidence/")}
            files["admission.json"] = encoded(admission)
            item = next(iter(admission["evidence"].values()))
            payload = next(value for name, value in base.items() if name.startswith("evidence/"))
            files[evidence_payload_name(target, item["sha256"])] = payload
            refresh_observation(files)
            with self.subTest(target=target), self.assertRaisesRegex(VerificationError, "protected"):
                recovery.validate_provenance(files, self.tooling.revision)

    def test_archived_report_paths_cannot_alias_selected_profile_sources(self):
        base = self.documents()
        for target in ("profile.json", "runtime.lock.json", "config.lock.json", "admission.json"):
            report_path = "profiles/paper/" + target
            payload = base[target]
            admission = json.loads(base["admission.json"])
            for item in admission["evidence"].values():
                item.update(path=report_path, sha256=recovery.digest(payload))
            files = {name: value for name, value in base.items() if not name.startswith("evidence/")}
            files["admission.json"] = encoded(admission)
            files[evidence_payload_name(report_path, recovery.digest(payload))] = payload
            refresh_observation(files)
            with self.subTest(target=target), self.assertRaisesRegex(VerificationError, "protected"):
                recovery.validate_provenance(files, self.tooling.revision)

    def test_archive_preserves_supported_uppercase_config_digest(self):
        files = self.documents()
        lock = json.loads(files["config.lock.json"])
        lock["files"][0]["sha256"] = lock["files"][0]["sha256"].upper()
        files["config.lock.json"] = encoded(lock)
        admission = json.loads(files["admission.json"])
        admission["config_lock_sha256"] = recovery.digest(files["config.lock.json"])
        files["admission.json"] = encoded(admission)
        refresh_observation(files)
        result = recovery.validate_provenance(files, self.tooling.revision)
        self.assertEqual("alpha", result["instance_id"])
        self.assertEqual(lock["files"][0]["sha256"],
                         json.loads(files["config.lock.json"])["files"][0]["sha256"])

    def test_shared_report_payload_is_deduplicated_and_extra_directories_refuse(self):
        files = self.documents()
        admission = json.loads(files["admission.json"])
        admission["evidence"]["java_login"]["path"] = "reports/another-copy.MD"
        files["admission.json"] = encoded(admission)
        refresh_observation(files)
        result = recovery.validate_provenance(files, self.tooling.revision)
        self.assertEqual(1, result["report_payload_count"])
        request = backup.SnapshotRequest(DEPLOYMENT, "alpha", self.original / "instances/alpha",
                                         (self.original / "backups",), (self.original / "instances/alpha",),
                                         replace(recapture(self.sources, self.mapping, self.tooling), files=tuple(files.items())),
                                         decode_backup_policy(self.mapping["backup"]))
        result = backup.create_snapshot(request); self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        (snapshot / "provenance/evidence/extra-empty").mkdir()
        with self.assertRaisesRegex(VerificationError, "directory coverage"):
            backup.verify_snapshot(snapshot)

    def test_verify_cli_is_readonly_and_does_not_print_values_or_native_argv(self):
        sources = dict(self.sources)
        settings = json.loads(sources["settings.json"]); settings["values"]["SECRET"] = "literal-sensitive-credential"
        sources["settings.json"] = encoded(settings)
        document = json.loads(sources["recovery.json"])
        document["inputs"] = recovery.input_inventory(recovery.config_manifest(sources["config.lock.json"]), settings)
        sources["recovery.json"] = encoded(document)
        captured = replace(recapture(sources, self.mapping, self.tooling), argv=("java", "secret-native-arg"))
        request = backup.SnapshotRequest(DEPLOYMENT, "alpha", self.original / "instances/alpha",
                                         (self.original / "backups",), (self.original / "instances/alpha",),
                                         captured, decode_backup_policy(self.mapping["backup"]))
        result = backup.create_snapshot(request); self.assertTrue(result.success, result.failures)
        snapshot = result.paths[0]
        before = {path.relative_to(snapshot): path.read_bytes() for path in snapshot.rglob("*") if path.is_file()}
        for flags in ([], ["--json"]):
            result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"), str(snapshot), *flags],
                                    capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertNotIn("literal-sensitive-credential", result.stdout + result.stderr)
            self.assertNotIn("secret-native-arg", result.stdout + result.stderr)
            self.assertNotIn("bedrock.example.com", result.stdout + result.stderr)
            if flags:
                self.assertEqual("selected-instance", json.loads(result.stdout)["scope"])
        self.assertEqual(before, {path.relative_to(snapshot): path.read_bytes() for path in snapshot.rglob("*") if path.is_file()})
        (snapshot / "provenance/recovery.json").write_bytes(b'{"secret-corrupt-key":1}')
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/verify_backup.py"), str(snapshot), "--json"],
                                capture_output=True, text=True)
        self.assertEqual(1, result.returncode)
        self.assertNotIn("secret-corrupt-key", result.stdout + result.stderr)
        self.assertFalse(json.loads(result.stdout)["verified"])

    def test_cli_summary_refuses_source_change_after_manifest_verification(self):
        import contextlib
        import io
        import verify_backup
        sources = self.documents()
        metadata = {"source_sha256": {name: recovery.digest(payload) for name, payload in sources.items()},
                    "implementation_revision": self.tooling.revision}
        def changed(snapshot, names):
            return {name: sources[name] + b" " if name == "recovery.json" else sources[name] for name in names}
        output = io.StringIO()
        with patch.object(verify_backup, "verify_snapshot", return_value=metadata), \
                patch.object(verify_backup, "_read_provenance", side_effect=changed), contextlib.redirect_stdout(output):
            self.assertEqual(1, verify_backup.main(["unused", "--json"]))
        self.assertFalse(json.loads(output.getvalue())["verified"])


if __name__ == "__main__":
    unittest.main()
