"""Applying the tracked configuration bundle, using isolated fixture directories only."""

import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests import scratch
from tests.test_instance_context import (
    BASELINE,
    BASELINE_PROFILE_REL,
    baseline_profile,
    declare,
)

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location("apply_config", SCRIPTS / "apply_config.py")
apply_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(apply_config)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def yaml_mapping(path):
    """Read the scalar/list mappings needed by committed Geyser templates."""
    result = {}
    stack = [(-1, result)]
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    indexes = [index for index, raw in enumerate(lines) if raw.strip() and not raw.lstrip().startswith("#")]
    active_lines = [raw for index, raw in enumerate(lines) if index in indexes]
    pending_list = None
    list_indent = None
    for position, raw in enumerate(active_lines):
        line = raw.split("#", 1)[0].rstrip()
        following = active_lines[position + 1] if position + 1 < len(active_lines) else ""
        following_indent = len(following) - len(following.lstrip(" "))
        indent = len(line) - len(line.lstrip(" "))
        key, separator, value = line.strip().partition(":")
        if list_indent is not None and indent == list_indent and line.strip().startswith("- "):
            pending_list[1].append(line.strip()[2:].strip("'\""))
            continue
        if list_indent is not None and indent < list_indent:
            pending_list = None
            list_indent = None
        if not separator:
            raise ValueError(f"unsupported YAML assertion line: {raw}")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if value:
            scalar = value.strip().strip("'\"")
            parent[key] = int(scalar) if scalar.lstrip("-").isdigit() else scalar
        elif pending_list is not None and indent >= pending_list[0] and line.strip().startswith("- "):
            pending_list[1].append(line.strip()[2:].strip("'\""))
        elif following_indent >= indent and following.strip().startswith("- "):
            pending_list = [indent, []]
            list_indent = following_indent
            parent[key] = pending_list[1]
        else:
            child = {}
            parent[key] = child
            stack.append((indent, child))
    return result


class ArtifactConfigTests(unittest.TestCase):
    """Generic renderer inputs are explicitly read-only and catalog-independent."""

    def setUp(self):
        self.directory = self.enterContext(scratch.directory("artifact-config-"))
        self.config = self.directory / "config"
        self.config.mkdir()
        self.server = self.directory / "server"
        self.lock_path = self.directory / "config.lock.json"
        self.settings_path = self.directory / "settings.json"
        self.files = []
        self.enterContext(patch.dict(os.environ, {}, clear=True))

    def add(self, relative, payload, placeholders=(), classification="source"):
        path = self.config / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        self.files.append({"path": relative, "class": classification,
                           "sha256": digest(payload), "placeholders": list(placeholders)})
        self.lock_path.write_text(json.dumps({"schema_version": 1, "files": self.files}), encoding="utf-8")
        return path

    def settings(self, values, **extra):
        self.settings_path.write_text(json.dumps({"schema_version": 1, "values": values, **extra}), encoding="utf-8")

    def run_tool(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        arguments = ["--artifact", "--config-dir", str(self.config), "--lock", str(self.lock_path),
                     "--server-dir", str(self.server), *args]
        if "--check" not in args and "--dry-run" not in args:
            arguments.append("--dry-run")
        if self.settings_path.exists():
            arguments.extend(["--settings", str(self.settings_path)])
        with redirect_stdout(output), redirect_stderr(errors):
            code = apply_config.main(arguments)
        return code, output.getvalue(), errors.getvalue()

    def test_previews_need_no_catalog_and_do_not_create_destination(self):
        self.add("server.properties", b"resource-pack=${PACK_URL}\n", [{"name": "PACK_URL"}])
        for catalog in (None, "{"):
            if catalog is not None:
                (self.directory / "settings").mkdir()
                (self.directory / "settings/instances.json").write_text(catalog, encoding="utf-8")
            before = sorted(str(path.relative_to(self.directory)) for path in self.directory.rglob("*"))
            for flag, expected in (("--dry-run", 0), ("--check", 1)):
                code, output, errors = self.run_tool(flag, "--set", "PACK_URL=")
                self.assertEqual(expected, code, errors)
                self.assertIn("artifact comparison", output)
                self.assertIn("CREATE", output)
                self.assertEqual(before, sorted(str(path.relative_to(self.directory)) for path in self.directory.rglob("*")))

    def test_check_compares_rendered_bytes(self):
        self.add("server.properties", b"port=${PORT}\r\n", [{"name": "PORT"}])
        self.server.mkdir()
        target = self.server / "server.properties"
        for payload, expected, status in ((b"port=1\r\n", 0, "UNCHANGED"), (b"port=2\r\n", 1, "UPDATE")):
            target.write_bytes(payload)
            code, output, errors = self.run_tool("--check", "--set", "PORT=1")
            self.assertEqual(expected, code, errors)
            self.assertIn(status, output)
            self.assertEqual(payload, target.read_bytes())

    def test_ordinary_precedence_and_settings_references(self):
        self.add("server.properties", b"key=${KEY}\n", [{"name": "KEY"}])
        self.server.mkdir()
        for overrides, settings, environment, expected in (
                ({"KEY": "cli"}, {"KEY": "settings"}, {"KEY": "env"}, "cli"),
                ({}, {"KEY": "settings"}, {"KEY": "env"}, "settings"),
                ({}, {}, {"KEY": "env"}, "env"),
                ({}, {"KEY": "env:SOURCE"}, {"SOURCE": "credential"}, "credential")):
            with self.subTest(expected=expected), patch.dict(os.environ, environment, clear=True):
                self.settings(settings)
                (self.server / "server.properties").write_bytes(f"key={expected}\n".encode())
                arguments = [item for name, value in overrides.items() for item in ("--set", f"{name}={value}")]
                code, output, errors = self.run_tool("--check", *arguments)
                self.assertEqual(0, code, errors)
                self.assertNotIn("credential", output + errors)

    def test_pack_policy_owns_canonical_slot_and_ignores_unused_reference(self):
        self.add("server.properties", b"resource-pack=${PACK_URL}\n", [{"name": "PACK_URL"}])
        self.settings({"PACK_URL": "env:ABSENT"}, resource_packs={"default": None, "worlds": {}})
        self.server.mkdir()
        (self.server / "server.properties").write_bytes(b"resource-pack=\n")
        with patch.dict(os.environ, {"PACK_URL": "invalid unused URL"}):
            code, _, errors = self.run_tool("--check")
            self.assertEqual(0, code, errors)
        code, _, errors = self.run_tool("--set", "PACK_URL=https://conflict.example/a.zip")
        self.assertEqual(2, code)
        self.assertIn("conflicts", errors)

    def test_properties_escaping_crlf_and_control_rejection(self):
        payload = b"secret=${SECRET}\r\n"
        rendered = apply_config.render(payload, "server.properties", {"SECRET": None},
                                       {"SECRET": r"token\segment"}, {}, {})
        self.assertEqual(b"secret=token\\\\segment\r\n", rendered)
        for value in ("new\nsetting=true", "bad\rvalue", "bad\tvalue", "bad\x00value"):
            with self.assertRaisesRegex(apply_config.VerificationError, "control character"):
                apply_config.render(payload, "server.properties", {"SECRET": None}, {"SECRET": value}, {}, {})

    def test_pack_urls_and_empty_value(self):
        for value in ("", "https://host/a.zip", "http://127.0.0.1:8000/a.zip", "http://[::1]/a.zip"):
            self.assertEqual(value, apply_config.resolve("PACK_URL", {"PACK_URL": value}, None, {}, {}))
        for value in (" ", "https://", "http://public/a.zip", "https://host:bad/a.zip", "https://host/a\t.zip"):
            with self.assertRaisesRegex(apply_config.VerificationError, "must be https"):
                apply_config.resolve("PACK_URL", {"PACK_URL": value}, None, {}, {})

    def test_default_and_unused_ordinary_cli_values(self):
        self.add("plugins/bStats/config.yml", b"serverUuid: ${BSTATS_SERVER_UUID}\n",
                 [{"name": "BSTATS_SERVER_UUID", "default": "11111111-2222"}])
        code, _, errors = self.run_tool("--set", "UNUSED=${X}")
        self.assertEqual(0, code, errors)

    def test_input_errors_are_redacted_and_no_write(self):
        self.add("server.properties", b"secret=${SECRET}\n", [{"name": "SECRET"}])
        for values, arguments, expected in (
                ({}, (), "no value"),
                ({"SECRET": "env:ABSENT_VARIABLE"}, (), "ABSENT_VARIABLE"),
                ({"TYPO": "x"}, (), "no template declares"),
                ({"SECRET": ""}, (), "nonblank"),
                ({"SECRET": "sensitive-${VALUE}"}, (), "must not hold"),
                ({"SECRET": "env:sensitive-not-a-name"}, (), "must be env"),
                ({}, ("--set", "sensitive-bad-assignment"), "NAME=VALUE"),
                ({}, ("--set", "SECRET=x", "--set", "SECRET=y"), "twice"),
                ({}, ("--set", "SECRET=sensitive-${VALUE}"), "still contains")):
            with self.subTest(expected=expected):
                self.settings(values)
                code, _, errors = self.run_tool(*arguments)
                self.assertEqual(2, code)
                self.assertIn(expected, errors)
                self.assertNotIn("sensitive-", errors)
                self.assertFalse(self.server.exists())

    def test_shared_settings_invalid_shapes(self):
        self.add("server.properties", b"port=1\n")
        valid = {"schema_version": 1, "values": {}}
        for document in (None, [], {}, {**valid, "schema_version": True},
                         {**valid, "values": []}, {**valid, "unknown": 1},
                         {**valid, "resource_packs": None},
                         {**valid, "values": {"BAD NAME": "x"}},
                         {**valid, "values": {"SECRET": 123}}):
            self.settings_path.write_text(json.dumps(document), encoding="utf-8")
            code, _, errors = self.run_tool()
            self.assertEqual(2, code, errors)
            self.assertFalse(self.server.exists())
        for payload in (b'{"schema_version":1,"values":{"X":"a","X":"b"}}', b"not json", b"\xff"):
            self.settings_path.write_bytes(payload)
            self.assertEqual(2, self.run_tool()[0])

    def test_reserved_inputs_refuse_even_unused_equal_empty_and_before_secrets(self):
        from entry_config import RESERVED_ENTRY_NAMES
        self.add("server.properties", b"secret=${SECRET}\n", [{"name": "SECRET"}])
        for name in RESERVED_ENTRY_NAMES:
            for value in ("", "19132", "env:UNSET_RETIRED"):
                for origin in ("settings", "cli", "environment"):
                    with self.subTest(name=name, value=value, origin=origin):
                        self.settings({"SECRET": "env:UNRELATED_SECRET", **({name: value} if origin == "settings" else {})})
                        arguments = ("--set", f"{name}={value}") if origin == "cli" else ()
                        with patch.dict(os.environ, {name: value} if origin == "environment" else {}, clear=True):
                            code, _, errors = self.run_tool(*arguments)
                        self.assertEqual(2, code)
                        self.assertIn(name, errors)
                        self.assertIn("remove", errors)
                        self.assertNotIn("UNRELATED_SECRET", errors)
                        self.assertNotIn("UNSET_RETIRED", errors)

    def test_reserved_template_manifest_and_defaults_refuse(self):
        from entry_config import RESERVED_ENTRY_NAMES
        for name in RESERVED_ENTRY_NAMES:
            for payload, placeholders in ((f"# ${{{name}}}\n".encode(), []),
                                          (b"x=1\n", [{"name": name}]),
                                          (b"x=${X}\n", [{"name": "X", "default": f"${{{name}}}"}])):
                self.files = []
                self.add("server.properties", payload, placeholders)
                code, _, errors = self.run_tool()
                self.assertEqual(2, code, errors)
                self.assertFalse(self.server.exists())

    def test_manifest_tree_and_path_errors_refuse(self):
        path = self.add("server.properties", b"port=1\n")
        path.write_bytes(b"changed")
        self.assertIn("drifted", self.run_tool()[2])
        path.unlink()
        self.assertIn("missing from", self.run_tool()[2])
        path.write_bytes(b"port=1\n")
        stray = self.config / "stray.yml"
        stray.write_bytes(b"x")
        self.assertIn("not in the manifest", self.run_tool()[2])
        stray.unlink()
        self.lock_path.write_text('{"files":[],"files":[]}', encoding="utf-8")
        self.assertIn("duplicate JSON key", self.run_tool()[2])
        self.lock_path.write_text(json.dumps({"files": [{"path": "../outside", "class": "source", "sha256": "x"}]}), encoding="utf-8")
        self.assertEqual(2, self.run_tool()[0])
        self.assertFalse(self.server.exists())

    def test_invalid_manifest_encoding_and_placeholder_shapes_refuse(self):
        self.add("server.properties", b"port=1\n")
        self.lock_path.write_bytes(b"\xff")
        code, _, errors = self.run_tool()
        self.assertEqual(2, code)
        self.assertIn("UTF-8", errors)
        for placeholders in (1, "sensitive-not-an-array", {}, True):
            document = {"files": [{"path": "server.properties", "class": "source",
                                   "sha256": digest(b"port=1\n"), "placeholders": placeholders}]}
            self.lock_path.write_text(json.dumps(document), encoding="utf-8")
            code, _, errors = self.run_tool()
            self.assertEqual(2, code)
            self.assertIn("array", errors)
            self.assertNotIn("sensitive-", errors)
            self.assertFalse(self.server.exists())

    def test_artifact_destination_link_into_native_save_refuses(self):
        self.add("config/paper-global.yml", b"replacement")
        native = self.server / "Adventure_A"
        (native / "config").mkdir(parents=True)
        (native / "level.dat").write_bytes(b"native marker")
        destination = native / "config/paper-global.yml"
        destination.write_bytes(b"original")
        try:
            (self.server / "config").symlink_to(native / "config", target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        code, _, errors = self.run_tool()
        self.assertEqual(2, code)
        self.assertIn("inside a native save", errors)
        self.assertEqual(b"original", destination.read_bytes())

    def test_server_root_file_refuses_read_only_comparison(self):
        self.add("server.properties", b"port=1\n")
        self.server.write_bytes(b"ordinary file")
        code, _, errors = self.run_tool()
        self.assertEqual(2, code)
        self.assertIn("not a directory", errors)
        self.assertEqual(b"ordinary file", self.server.read_bytes())

    def test_instance_paths_and_native_save_are_protected(self):
        for relative, classification, expected in (("plugins/Multiverse-Core/worlds.yml", "instance", "only source"),
                ("plugins/Multiverse-Core/worlds.yml", "source", "instance state"),
                ("Adventure_A/data/scoreboard.dat", "source", "instance state")):
            self.files = []
            self.add(relative, b"replacement", classification=classification)
            # Use the pure plan for classification; stale unrelated templates are immaterial here.
            with self.assertRaisesRegex(apply_config.VerificationError, expected):
                apply_config.plan(self.config, self.server, apply_config.read_manifest(self.lock_path), {}, {},
                                  payloads={relative: b"replacement"}, environment={})
        self.server.mkdir()
        (self.server / "config").mkdir()
        (self.server / "config/level.dat").write_bytes(b"native marker")
        manifest = {"config/paper-global.yml": {"path": "config/paper-global.yml", "class": "source",
                                              "sha256": digest(b"x"), "placeholders": {}}}
        with self.assertRaisesRegex(apply_config.VerificationError, "inside a native save"):
            apply_config.plan(self.config, self.server, manifest, {}, {}, payloads={"config/paper-global.yml": b"x"})


class SelectedConfigTests(unittest.TestCase):
    """Complete profiles exercise the operational writer and its safety seams."""

    def setUp(self):
        self.root = self.enterContext(scratch.directory("selected-config-"))
        self.settings = self.root / "settings/minecraft-server.json"
        self.catalog = declare(self.root, settings=self.settings)
        self.profile = self.root / BASELINE_PROFILE_REL
        self.settings.write_text(json.dumps({
            "schema_version": 1, "values": {"MANAGEMENT_SERVER_SECRET": "env:SECRET"},
            "resource_packs": {"default": None, "worlds": {}},
        }), encoding="utf-8")
        self.server = self.root / "server"
        self.enterContext(patch.object(apply_config, "__file__", str(self.root / "scripts/apply_config.py")))
        self.enterContext(patch("instance_guard.__file__", str(self.root / "scripts/instance_guard.py")))
        self.enterContext(patch.dict(os.environ, {"SECRET": "fixture-secret"}, clear=True))

    def run_tool(self, *args, raw=False):
        output, errors = io.StringIO(), io.StringIO()
        selector = (["--server-dir", str(self.server), "--config-dir", str(self.profile / "config"),
                     "--lock", str(self.profile / "config.lock.json"), "--settings", str(self.settings)]
                    if raw else ["--instance", "legacy"])
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                code = apply_config.main([*selector, *args])
            except SystemExit as error:
                code = error.code
        return code, output.getvalue(), errors.getvalue()

    def save_catalog(self):
        (self.root / "settings/instances.json").write_text(json.dumps(self.catalog), encoding="utf-8")

    def yaml(self, path):
        return yaml_mapping(path)

    def context(self):
        from instance_context import load_deployment
        return load_deployment(self.root).select("legacy", for_start=False)

    def inventory(self, *, held_lease=None):
        result = {}
        for path in self.root.rglob("*"):
            if path == held_lease:
                # Windows LockFileEx also blocks reads of the leased byte.
                # Check this known lease's identity without opening its payload.
                info = path.stat()
                value = (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                         info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            else:
                value = path.read_bytes() if path.is_file() else None
            result[str(path.relative_to(self.root))] = value
        return result

    def test_entry_derives_distinct_ports_advertise_and_repeated_apply(self):
        from select_resource_pack import read_properties
        self.catalog["entry"] = {"java_target": "127.0.0.1:28001", "signalling_target": "127.0.0.1:28002",
                                 "media_target": "127.0.0.1:28003", "geyser_advertise_address": "edge.example:34009"}
        self.save_catalog()
        code, _, errors = self.run_tool()
        self.assertEqual(0, code, errors)
        properties = read_properties(self.server / "server.properties")
        bedrock = self.yaml(self.server / "plugins/Geyser-Spigot/config.yml")["bedrock"]
        self.assertEqual("28001", properties["server-port"])
        self.assertEqual((28002, 28003), (bedrock["port"], bedrock["webrtc-port"]))
        self.assertEqual(["edge.example:34009"], bedrock["signaling"]["advertise-addresses"])
        code, output, errors = self.run_tool()
        self.assertEqual(0, code, errors)
        self.assertNotIn("UPDATE", output)
        self.assertNotIn("CREATE", output)
        self.assertFalse(self.server.joinpath("paper-server.jar").exists())
        self.assertFalse(self.server.joinpath("world").exists())
        self.assertFalse(self.root.joinpath("profiles/legacy-root/admission.json").exists())

    def test_gp_case_aliases_in_source_manifest_refuse_without_writing_state(self):
        from instance_context import validate_profile_bundle

        player = "069a79f4-44e9-4726-a5be-fca90238a0ea"
        cases = (
            ("ClaimData/123.yml", "claimdata/123.yml"),
            ("ClaimData/_nextClaimID", "claimdata/_NEXTCLAIMID"),
            (f"PlayerData/{player}", f"pLaYeRdAtA/{player}"),
            ("messages.yml", "MESSAGES.YML"),
            ("_schemaVersion", "_SCHEMAVERSION"),
            ("softMute.txt", "SOFTMUTE.TXT"),
            ("bannedWords.txt", "BANNEDWORDS.TXT"),
        )
        state = self.server / "plugins/GriefPreventionData"
        for native, _ in cases:
            target = state / native
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(f"existing instance state: {native}\n".encode())
        lock = self.profile / "config.lock.json"
        original_lock = lock.read_bytes()

        def native_files():
            # An offline writer may create its permanent lease even on refusal.
            lease = self.server / ".instance-control/lease.lock"
            return {path: path.read_bytes() for path in self.server.rglob("*")
                    if path.is_file() and path != lease}

        for _, alias in cases:
            with self.subTest(alias=alias):
                relative = f"plugins/GriefPreventionData/{alias}"
                template = self.profile / "config" / relative
                template.parent.mkdir(parents=True, exist_ok=True)
                payload = b"replacement must never reach instance state\n"
                template.write_bytes(payload)
                manifest = json.loads(original_lock)
                manifest["files"].append({
                    "path": relative, "class": "source", "sha256": digest(payload),
                    "placeholders": [],
                })
                lock.write_text(json.dumps(manifest), encoding="utf-8")
                try:
                    with self.assertRaisesRegex(apply_config.VerificationError, "profile template is not source configuration"):
                        validate_profile_bundle(self.context())
                    before = native_files()
                    for args in (("--check",), ()):
                        code, _, errors = self.run_tool(*args)
                        self.assertEqual(2, code, errors)
                        self.assertIn("is instance state", errors)
                        self.assertIn(relative, errors)
                        self.assertEqual(before, native_files())
                finally:
                    template.unlink()
                    lock.write_bytes(original_lock)

    def test_separate_profile_uses_its_own_templates_and_captures_descriptor(self):
        profile = self.root / "profiles/alternate"
        shutil.copytree(self.profile / "config", profile / "config")
        for name in ("config.lock.json", "runtime.lock.json"):
            shutil.copyfile(self.profile / name, profile / name)
        (profile / "profile.json").write_text(json.dumps(baseline_profile()), encoding="utf-8")
        self.catalog["instances"]["legacy"]["profile"] = "profiles/alternate"
        self.save_catalog()
        # The unselected profile is deliberately damaged; selection must ignore it.
        (self.profile / "config/server.properties").write_bytes(b"not the selected source")
        code, _, errors = self.run_tool()
        self.assertEqual(0, code, errors)
        self.assertIn(b"server-port=25565", (self.server / "server.properties").read_bytes())
        capture = apply_config.capture_sources

        def changed(context):
            sources = capture(context)
            path = profile / "profile.json"
            path.write_bytes(path.read_bytes() + b"\n")
            return sources

        before = (self.server / "server.properties").read_bytes()
        with patch.object(apply_config, "capture_sources", changed):
            code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("changed", errors)
        self.assertEqual(before, (self.server / "server.properties").read_bytes())

    def test_held_root_lease_refuses_mutation_but_preview_remains_read_only(self):
        from instance_process import Lease, root_lease_path
        lease_path = root_lease_path(self.server)
        with Lease(lease_path):
            before = self.inventory(held_lease=lease_path)
            code, _, errors = self.run_tool()
            self.assertEqual(2, code, errors)
            self.assertFalse((self.server / "server.properties").exists())
            self.assertEqual(0, self.run_tool("--dry-run")[0])
            self.assertEqual(before, self.inventory(held_lease=lease_path))

    def test_stopped_b_applies_while_a_owns_deployment_and_its_root(self):
        from instance_context import load_deployment
        from instance_process import Lease, deployment_lease_path, root_lease_path
        profile = self.root / "profiles/secondary"
        shutil.copytree(self.profile / "config", profile / "config")
        for name in ("config.lock.json", "runtime.lock.json"):
            shutil.copyfile(self.profile / name, profile / name)
        (profile / "profile.json").write_text(json.dumps(baseline_profile()), encoding="utf-8")
        settings_b = self.root / "settings/secondary.json"
        settings_b.write_bytes(self.settings.read_bytes())
        self.catalog["instances"]["secondary"] = {
            "profile": "profiles/secondary", "directory": "instances/secondary",
            "settings": "settings/secondary.json", "java": str(self.root / "java"),
        }
        self.save_catalog()
        selected = load_deployment(self.root).select("secondary", for_start=False)
        output, errors = io.StringIO(), io.StringIO()
        with Lease(deployment_lease_path(selected.control_dir)), Lease(root_lease_path(self.server)), \
                redirect_stdout(output), redirect_stderr(errors):
            code = apply_config.main(["--instance", "secondary"])
            self.assertEqual(0, code, errors.getvalue())
        self.assertIn(b"server-port=25565", (selected.data_dir / "server.properties").read_bytes())
        self.assertFalse((self.server / "server.properties").exists())

    def test_selected_and_raw_previews_agree_without_any_writes(self):
        before = self.inventory()
        for flag, expected in (("--check", 1), ("--dry-run", 0)):
            selected = self.run_tool(flag)
            raw = self.run_tool(flag, raw=True)
            self.assertEqual(expected, selected[0], selected[2])
            self.assertEqual(selected, raw)
            self.assertEqual(before, self.inventory())
        self.assertFalse(self.server.exists())

    def test_selectors_and_preview_flags_are_exclusive(self):
        for arguments in (("--settings", str(self.settings)), ("--server-dir", str(self.server)),
                          ("--lock", str(self.profile / "config.lock.json")),
                          ("--config-dir", str(self.profile / "config")), ("--artifact",),
                          ("--check", "--dry-run")):
            self.assertEqual(2, self.run_tool(*arguments)[0])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(2, apply_config.main(["--artifact"]))

    def test_raw_preview_requires_exact_settings_and_sources(self):
        for flag, path in (("--settings", self.root / "other.json"),
                           ("--config-dir", self.root / "other-config"),
                           ("--lock", self.root / "other.lock.json"),
                           ("--server-dir", self.root / "undeclared")):
            code, _, errors = self.run_tool("--dry-run", flag, str(path), raw=True)
            self.assertEqual(2, code, errors)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(2, apply_config.main(["--dry-run"]))
        self.assertFalse(self.server.exists())

    def test_broken_missing_or_old_catalog_has_no_artifact_fallback(self):
        path = self.root / "settings/instances.json"
        for payload in (None, "{", '{"schema_version":1}'):
            if payload is None:
                path.unlink()
            else:
                path.write_text(payload, encoding="utf-8")
            for raw in (True, False):
                code, output, errors = self.run_tool("--dry-run", raw=raw)
                self.assertEqual(2, code, errors)
                self.assertNotIn("artifact comparison", output)
            self.assertFalse(self.server.exists())

    def test_conflicts_precede_missing_credentials_and_do_not_leak_values(self):
        from entry_config import RESERVED_ENTRY_NAMES
        document = json.loads(self.settings.read_text(encoding="utf-8"))
        for name in RESERVED_ENTRY_NAMES:
            for origin in ("settings", "cli", "environment"):
                with self.subTest(name=name, origin=origin), patch.dict(os.environ, {}, clear=True):
                    changed = {**document, "values": dict(document["values"])}
                    if origin == "settings":
                        changed["values"][name] = "env:RETIRED_UNSET"
                    self.settings.write_text(json.dumps(changed), encoding="utf-8")
                    if origin == "environment":
                        os.environ[name] = ""
                    code, _, errors = self.run_tool("--dry-run", *(('--set', f'{name}=') if origin == 'cli' else ()))
                    self.assertEqual(2, code)
                    self.assertIn(name, errors)
                    self.assertIn("remove", errors)
                    self.assertNotIn("needs SECRET", errors)
                    self.assertNotIn("RETIRED_UNSET", errors)

    def test_selected_native_save_link_is_refused_before_writing(self):
        native = self.server / "Adventure_A"
        (native / "config").mkdir(parents=True)
        (native / "level.dat").write_bytes(b"native marker")
        destination = native / "config/paper-global.yml"
        destination.write_bytes(b"original")
        try:
            (self.server / "config").symlink_to(native / "config", target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertEqual(b"original", destination.read_bytes())
        self.assertFalse((self.server / "server.properties").exists())

    def test_render_consumes_captured_template_bytes_without_rereading(self):
        selected = self.context()
        sources = apply_config.capture_sources(selected)
        changed = self.profile / "config/server.properties"
        changed.write_bytes(b"changed after capture")
        # Isolate the pure byte-plan seam; selected build separately rechecks and
        # refuses this drift. Rendering itself must consume the captured bytes.
        values, settings = apply_config._ordinary_inputs(selected.settings_document, {}, {"SECRET": "fixture-secret"})
        from entry_config import project_entry
        with patch.object(Path, "read_bytes", side_effect=AssertionError("template reread")):
            results = apply_config.plan(selected.config_dir, selected.data_dir, sources.manifest,
                                        values, settings, payloads=sources.payloads,
                                        environment={"SECRET": "fixture-secret"}, generated=project_entry(selected.entry))
        rendered = {relative: payload for _, relative, _, payload in results}
        self.assertIn(b"server-port=25565", rendered["server.properties"])
        self.assertNotIn(b"changed after capture", rendered["server.properties"])

    def test_source_changes_while_waiting_for_lease_refuse_before_native_replacement(self):
        from instance_guard import offline_writer
        for relative in ("settings/instances.json", "settings/minecraft-server.json",
                         f"{BASELINE_PROFILE_REL}/runtime.lock.json",
                         f"{BASELINE_PROFILE_REL}/config.lock.json",
                         f"{BASELINE_PROFILE_REL}/config/server.properties",
                         f"{BASELINE_PROFILE_REL}/config/new.yml"):
            path = self.root / relative
            old = path.read_bytes() if path.exists() else None

            # The factory binds the loop variables; the patched callable itself
            # must keep the original (*args, **kwargs) passthrough signature.
            def make_changed_while_waiting(_path=path, _old=old):
                def changed_while_waiting(*args, **kwargs):
                    @contextmanager
                    def effect():
                        _path.write_bytes((_old or b"value: true") + b"\n")
                        with offline_writer(*args, **kwargs) as fresh:
                            yield fresh
                    return effect()
                return changed_while_waiting

            with self.subTest(relative=relative), patch("instance_guard.offline_writer",
                                                        make_changed_while_waiting()):
                code, _, errors = self.run_tool()
                self.assertEqual(2, code, errors)
                self.assertIn("changed", errors)
                self.assertFalse((self.server / "server.properties").exists())
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)

    def test_context_change_after_capture_refuses_without_refreshing_snapshot(self):
        capture = apply_config.capture_sources

        def changed(context):
            sources = capture(context)
            self.catalog["entry"]["java_target"] = "127.0.0.1:28001"
            self.save_catalog()
            return sources

        with patch.object(apply_config, "capture_sources", changed):
            code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("changed", errors)
        self.assertFalse((self.server / "server.properties").exists())

    def test_capture_rechecks_sources_already_observed(self):
        original = Path.read_bytes
        template = self.profile / "config/server.properties"

        def read(path):
            payload = original(path)
            if path == template:
                lock = self.profile / "config.lock.json"
                lock.write_bytes(original(lock) + b"\n")
            return payload

        with patch.object(Path, "read_bytes", read):
            code, _, errors = self.run_tool("--dry-run")
        self.assertEqual(2, code, errors)
        self.assertIn("changed", errors)
        self.assertFalse(self.server.exists())

    def test_render_uses_frozen_environment(self):
        capture = apply_config.capture_sources

        def changed(context):
            sources = capture(context)
            os.environ["SECRET"] = "changed-secret"
            return sources

        with patch.object(apply_config, "capture_sources", changed):
            code, _, errors = self.run_tool()
        self.assertEqual(0, code, errors)
        self.assertIn(b"fixture-secret", (self.server / "server.properties").read_bytes())
        self.assertNotIn(b"changed-secret", (self.server / "server.properties").read_bytes())

    def test_sources_changed_during_plan_refuse_before_any_native_write(self):
        render = apply_config.render
        changed = False

        def rendering(*args, **kwargs):
            nonlocal changed
            result = render(*args, **kwargs)
            if not changed:
                changed = True
                path = self.profile / "config/server.properties"
                path.write_bytes(path.read_bytes() + b"\n")
            return result

        with patch.object(apply_config, "render", rendering):
            code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("changed", errors)
        self.assertFalse((self.server / "server.properties").exists())

    def test_later_replacement_failure_reports_partial_application(self):
        replace = os.replace
        calls = 0

        def failing(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("controlled publication failure")
            return replace(source, target)

        with patch.object(apply_config.os, "replace", failing):
            code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("partially applied", errors)
        self.assertIn("reapply and --check", errors)
        self.assertEqual(1, len([path for path in self.server.rglob("*")
                                 if path.is_file() and ".instance-control" not in path.parts]))

    def test_existing_temporary_file_is_not_overwritten_or_removed(self):
        first = next(iter(apply_config.read_manifest(self.profile / "config.lock.json")))
        destination = self.server / first
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f"{destination.name}.tmp.{os.getpid()}")
        temporary.write_bytes(b"unowned temporary content")
        code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("no native files were replaced", errors)
        self.assertEqual(b"unowned temporary content", temporary.read_bytes())
        self.assertFalse(destination.exists())

    def test_source_edit_between_replacements_refuses_partial_publication(self):
        replace = os.replace
        changed = False

        def changing(source, target):
            nonlocal changed
            result = replace(source, target)
            if not changed:
                changed = True
                path = self.profile / "config.lock.json"
                path.write_bytes(path.read_bytes() + b"\n")
            return result

        with patch.object(apply_config.os, "replace", changing):
            code, _, errors = self.run_tool()
        self.assertEqual(2, code, errors)
        self.assertIn("partially applied", errors)


class ClassificationTests(unittest.TestCase):
    def test_source_and_instance_boundary(self):
        source = (
            "server.properties",
            "bukkit.yml",
            "config/paper-global.yml",
            "plugins/GrimAC/config.yml",
            "plugins/GrimAC/databases/mysql.yml",
            "plugins/GriefPreventionData/config.yml",
        )
        instance = (
            "world/level.dat",
            "Adventure_A/level.dat",
            "Puzzle-2/playerdata/player.dat",
            "Adventure_A/data/scoreboard.dat",
            "settings/host.json",
            "logs/latest.log",
            "cache/foo",
            ".paper/x",
            "libraries/a.jar",
            "versions/a.jar",
            "packs/pack-a.zip",
            "plugins/Multiverse-Core/worlds.yml",
            "plugins/Multiverse-Core/anchors.yml",
            "plugins/Multiverse-Inventories/profiles/group/player.json",
            "plugins/floodgate/key.pem",
            "plugins/CoreProtect/.license",
            "plugins/CoreProtect/database.db",
            "plugins/GrimAC/data/history.v1.db",
            "plugins/Geyser-Spigot/nethernet/identity.pem",
            "plugins/SkinsRestorer/players/a.player",
            "plugins/SkinsRestorer/skins/b.playerskin",
            "plugins/SkinsRestorer/cache/x",
            "plugins/GriefPreventionData/PlayerData/069a79f4-44e9-4726-a5be-fca90238a0ea",
            "plugins/GriefPreventionData/ClaimData/123.yml",
            "plugins/GriefPreventionData/ClaimData/_nextClaimID",
            "plugins/GriefPreventionData/messages.yml",
            "plugins/GriefPreventionData/_schemaVersion",
            "plugins/GriefPreventionData/softMute.txt",
            "plugins/GriefPreventionData/bannedWords.txt",
            "ops.json",
            "usercache.json",
            "eula.txt",
            "world.7z",
        )
        for relative in source:
            self.assertEqual("source", apply_config.classify(relative), relative)
        for relative in instance:
            root, separator, inside = relative.partition("/")
            for variant in (relative, relative.lower(), root + separator + inside.swapcase()):
                with self.subTest(relative=variant):
                    self.assertEqual("instance", apply_config.classify(variant))

    def test_mixed_case_state_rules_do_not_broaden_source_roots(self):
        for relative in ("Server.Properties", "Bukkit.yml", "Config/paper-global.yml",
                         "Plugins/GriefPreventionData/config.yml"):
            with self.subTest(relative=relative):
                self.assertEqual("instance", apply_config.classify(relative))

    def test_generated_state_refusal_is_path_specific_not_extension_wide(self):
        # A global messages.yml rule would outlaw plugins/GrimAC/messages.yml,
        # which is a legitimate shipped template; only the GriefPreventionData
        # generated paths are instance state (plugin-integration.md §3).
        self.assertEqual("source", apply_config.classify("plugins/GrimAC/messages.yml"))
        self.assertEqual("source", apply_config.classify("plugins/grimac/MESSAGES.YML"))
        self.assertEqual("source", apply_config.classify("plugins/griefpreventiondata/CONFIG.YML"))
        self.assertEqual(
            "instance", apply_config.classify("plugins/GriefPreventionData/messages.yml"))

    def test_manifest_labelling_generated_state_source_is_refused(self):
        with scratch.directory("gp-refusal-") as directory:
            config = directory / "config"
            (config / "plugins/GriefPreventionData").mkdir(parents=True)
            payload = b"plugin-generated bytes\n"
            (config / "plugins/GriefPreventionData/messages.yml").write_bytes(payload)
            manifest = {
                "plugins/GriefPreventionData/messages.yml": {
                    "path": "plugins/GriefPreventionData/messages.yml",
                    "class": "source",
                    "sha256": digest(payload),
                    "placeholders": {},
                },
            }
            with self.assertRaisesRegex(apply_config.VerificationError, "instance state"):
                apply_config.plan(config, directory / "server", manifest, {}, {})


class RepositoryConfigTests(unittest.TestCase):
    """The committed bundle applies idempotently without touching instance state."""

    @classmethod
    def setUpClass(cls):
        cls.repository = Path(__file__).resolve().parents[1]

    def yaml(self, path):
        return yaml_mapping(path)

    def test_templates_request_the_proxy_header_the_mux_sends(self):
        # The scene's Java backend always carries send-proxy-v2. Paper and
        # Geyser must accept that header, or every Java connection dies on
        # the first bytes. Both sides move together, so pin them here.
        paper = (BASELINE / "config/config/paper-global.yml").read_text(
            encoding="utf-8"
        )
        geyser = (
            BASELINE / "config/plugins/Geyser-Spigot/config.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("  proxy-protocol: true", paper)
        self.assertIn("    use-haproxy-protocol: true", geyser)

    def test_gp_template_holds_every_design_section_7_value(self):
        mapping = self.yaml(
            BASELINE / "config/plugins/GriefPreventionData/config.yml")
        claims = mapping["GriefPrevention"]["Claims"]
        self.assertEqual("Survival", claims["Mode"]["world"])
        self.assertEqual(100, claims["InitialBlocks"])
        self.assertEqual(100, claims["Claim Blocks Accrued Per Hour"]["Default"])
        self.assertEqual(80000, claims["Max Accrued Claim Blocks"]["Default"])
        self.assertEqual(0, claims["MaximumNumberOfClaimsPerPlayer"])
        self.assertEqual(4, claims["AutomaticNewPlayerClaimsRadius"])
        for key in ("PreventTheft", "PreventButtonsSwitches", "LockFenceGates",
                    "ProtectCreatures", "ProtectHorses", "ProtectDonkeys",
                    "ProtectLlamas", "VillagerTradingRequiresPermission",
                    "EnderPearlsRequireAccessTrust", "RaidTriggersRequireBuildTrust",
                    "PreventGlobalMonsterEggs"):
            self.assertEqual("true", claims[key], key)
        for key in ("LockWoodenDoors", "LockTrapDoors"):
            self.assertEqual("false", claims[key], key)
        pvp = mapping["GriefPrevention"]["PvP"]
        self.assertEqual("true", pvp["RulesEnabledInWorld"]["world"])
        self.assertEqual("false", pvp["PunishLogout"])
        land_claims = pvp["ProtectPlayersInLandClaims"]
        for key in ("PlayerOwnedClaims", "AdministrativeClaims",
                    "AdministrativeSubdivisions"):
            self.assertEqual("true", land_claims[key], key)
        for key in ("BlockLandClaimExplosions", "BlockSurfaceCreeperExplosions",
                    "BlockSurfaceOtherExplosions"):
            self.assertEqual("true", mapping["GriefPrevention"][key], key)

    def test_gp_player_commands_and_aliases_include_namespaced_forms(self):
        commands = self.yaml(BASELINE / "config/plugins/CommandWhitelist/config.yml")["groups"]["default"]["commands"]
        # GP 16.18.7 plugin.yml: ordinary-player commands and their declared aliases.
        # Explicit groups prevent a missing bare alias and its namespace from
        # silently passing a parity-only assertion.
        player_commands = (
            ("claim", "createclaim", "makeclaim", "newclaim"),
            ("abandonclaim", "unclaim", "declaim", "removeclaim", "disclaim"),
            ("abandontoplevelclaim",), ("abandonallclaims",),
            ("basicclaims", "bc"), ("extendclaim", "expandclaim", "resizeclaim"),
            ("subdivideclaims", "sc", "subdivideclaim"), ("restrictsubclaim", "rsc"),
            ("trust", "tr"), ("untrust", "ut"), ("trustlist",),
            ("containertrust", "ct"), ("accesstrust", "at"), ("permissiontrust", "pt"),
            ("claimslist", "claimlist", "listclaims"), ("claimexplosions", "claimexplosion"),
            ("trapped",), ("siege",), ("unlockdrops",), ("givepet",),
            ("ignoreplayer", "ignore"), ("unignoreplayer", "unignore"),
            ("ignoredplayerlist", "ignorelist", "ignores", "ignored", "ignoredlist",
             "listignores", "listignored", "ignoring"),
        )
        expected_namespaced = set()
        for group in player_commands:
            for label in group:
                with self.subTest(label=label):
                    self.assertIn(label, commands)
                    self.assertIn(f"griefprevention:{label}", commands)
                expected_namespaced.add(f"griefprevention:{label}")
        self.assertEqual(expected_namespaced, {
            label for label in commands if label.startswith("griefprevention:")})
        self.assertEqual(len(commands), len(set(commands)))

    def test_gp_admin_and_economy_commands_stay_out_of_player_allowlist(self):
        commands = self.yaml(BASELINE / "config/plugins/CommandWhitelist/config.yml")["groups"]["default"]["commands"]
        restricted = (
            "adjustbonusclaimblocks", "acb", "adjustbonusclaimblocksall", "acball",
            "setaccruedclaimblocks", "scb", "deleteclaim", "deleteallclaims",
            "deleteclaimsinworld", "deleteallclaimsinworld", "clearclaimsinworld", "clearallclaimsinworld",
            "deleteuserclaimsinworld", "deletealluserclaimsinworld", "clearuserclaimsinworld", "clearalluserclaimsinworld",
            "adminclaims", "ac", "adminclaimslist", "deletealladminclaims",
            "restorenature", "rn", "restorenatureaggressive", "rna", "restorenaturefill", "rnf",
            "ignoreclaims", "ic", "transferclaim", "giveclaim", "softmute", "gpreload", "gpblockinfo",
            "separate", "unseparate", "claimbook", "buyclaimblocks", "buyclaim", "sellclaimblocks", "sellclaim",
        )
        for label in restricted:
            with self.subTest(label=label):
                self.assertNotIn(label, commands)
                self.assertNotIn(f"griefprevention:{label}", commands)

    def run_tool(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = apply_config.main(list(args))
        return code, output.getvalue(), errors.getvalue()

    def test_committed_bundle_preserves_instance_state_on_repeated_apply(self):
        with scratch.directory("repository-") as temporary:
            server = temporary / "server"
            protected = (
                "Adventure_A/level.dat", "Adventure_A/data/scoreboard.dat",
                "Puzzle-2/playerdata/player.dat", "ops.json", "whitelist.json",
                "plugins/CoreProtect/database.db", "plugins/Multiverse-Core/worlds.yml",
                "plugins/Multiverse-Inventories/profiles/group/player.json",
                "plugins/GriefPreventionData/ClaimData/123.yml",
                "plugins/GriefPreventionData/ClaimData/_nextClaimID",
                "plugins/GriefPreventionData/PlayerData/069a79f4-44e9-4726-a5be-fca90238a0ea",
                "plugins/GriefPreventionData/messages.yml",
                "plugins/GriefPreventionData/_schemaVersion",
                "plugins/GriefPreventionData/softMute.txt",
                "plugins/GriefPreventionData/bannedWords.txt",
            )
            for relative in protected:
                destination = server / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(b"instance bytes")
            settings = temporary / "minecraft-server.json"
            settings.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "values": {
                            "MANAGEMENT_SERVER_SECRET": "env:MANAGEMENT_SERVER_SECRET",
                        },
                        "resource_packs": {"default": None, "worlds": {}},
                    }
                ),
                encoding="utf-8",
            )
            original_settings = settings.read_bytes()
            declare(temporary, settings=settings)
            with patch.dict(os.environ, {"MANAGEMENT_SERVER_SECRET": "fixture-secret"}), \
                    patch.object(apply_config, "__file__", str(temporary / "scripts/apply_config.py")), \
                    patch("instance_guard.__file__", str(temporary / "scripts/instance_guard.py")):
                profile = temporary / BASELINE_PROFILE_REL
                arguments = ["--server-dir", str(server), "--settings", str(settings),
                             "--config-dir", str(profile / "config"), "--lock", str(profile / "config.lock.json")]
                code, _, errors = self.run_tool(*arguments)
                self.assertEqual(0, code, errors)
                code, output, errors = self.run_tool(*arguments)
                self.assertEqual(0, code, errors)
                self.assertNotIn("CREATE", output)
                self.assertNotIn("UPDATE", output)
                code, output, errors = self.run_tool(
                    "--check", *arguments
                )
            self.assertEqual(0, code, errors)
            self.assertNotIn("CREATE", output)
            self.assertNotIn("UPDATE", output)
            manifest = apply_config.read_manifest(BASELINE / "config.lock.json")
            self.assertEqual(len(manifest), output.count("UNCHANGED"))
            self.assertIn(b"resource-pack=", (server / "server.properties").read_bytes().splitlines())
            self.assertEqual(original_settings, settings.read_bytes())
            for relative in protected:
                self.assertEqual(b"instance bytes", (server / relative).read_bytes(), relative)
            for plugin in ("Multiverse-Core", "PackManagerPro"):
                self.assertNotIn(f"plugins/{plugin}/config.yml", manifest)
                self.assertFalse((server / f"plugins/{plugin}/config.yml").exists())

    def test_committed_manifest_holds_gp_config_and_excludes_generated_state(self):
        manifest = apply_config.read_manifest(BASELINE / "config.lock.json")
        self.assertIn("plugins/GriefPreventionData/config.yml", manifest)
        self.assertEqual(
            "8c09443223984bf4f4802d5d87e21b9b580eca96786808fe22e7a3b304fe9573",
            manifest["plugins/GriefPreventionData/config.yml"]["sha256"])
        sentinel = manifest["plugins/SkinsRestorer/noautoupdate.txt"]
        self.assertEqual("source", sentinel["class"])
        self.assertEqual(
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            sentinel["sha256"])
        self.assertEqual(
            0, (BASELINE / "config/plugins/SkinsRestorer/noautoupdate.txt").stat().st_size)
        for relative in (
                "plugins/GriefPreventionData/messages.yml",
                "plugins/GriefPreventionData/PlayerData/069a79f4-44e9-4726-a5be-fca90238a0ea",
                "plugins/GriefPreventionData/ClaimData/123.yml",
                "plugins/GriefPreventionData/ClaimData/_nextClaimID",
                "plugins/GriefPreventionData/_schemaVersion",
                "plugins/GriefPreventionData/softMute.txt",
                "plugins/GriefPreventionData/bannedWords.txt"):
            self.assertNotIn(relative, manifest, relative)
        # The GriefPreventionData template directory ships exactly one file.
        shipped = sorted(
            path.relative_to(BASELINE / "config").as_posix()
            for path in (BASELINE / "config/plugins/GriefPreventionData").rglob("*"))
        self.assertEqual(["plugins/GriefPreventionData/config.yml"], shipped)


if __name__ == "__main__":
    unittest.main()
