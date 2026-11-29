"""Pure layout5 recovery evidence validation, without consulting recorded hosts.

All paths in these documents are evidence. This module never opens them, resolves
environment variables, restores files, or treats retained admission as new-host
acceptance. Its settings/catalog rules describe this archive version.
"""

import hashlib
import json
import os
from pathlib import PurePosixPath, PureWindowsPath
import re
from uuid import UUID

from backup_policy import decode_backup_policy, validate_recorded_bases
from entry_config import RESERVED_ENTRY_NAMES
from safe_paths import WINDOWS_DEVICE
from verify_runtime import VerificationError, parse_lock, relative_path, unique_json_object


SHA256 = re.compile(r"[0-9a-f]{64}")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]*")
BINDING_KEYS = frozenset(("path_flavor", "repository", "catalog", "profile_dir",
                          "profile_descriptor", "admission", "settings", "data_dir",
                          "control_dir", "root_adapter", "pack_root"))
EXTERNAL_ASSETS = {
    "implementation": {"status": "external", "reference": "tooling.json"},
    "python": {"status": "external", "reference": "tooling.json"},
    "java": {"status": "external", "reference": "profile.json"},
    "runtime-artifacts": {"status": "external", "reference": "runtime.lock.json"},
    "entry-services": {"status": "not-captured"},
}
SOURCE_NAMES = frozenset(("profile.json", "admission-observation.json", "packs.json", "runtime.lock.json",
                          "config.lock.json", "settings.json", "catalog.json",
                          "deployment.json", "tooling.json", "recovery.json"))


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def object_fields(document, required, optional=(), label="recovery document"):
    if (not isinstance(document, dict) or not set(required) <= document.keys()
            or document.keys() - set(required) - set(optional)):
        raise VerificationError(f"{label} fields are incomplete or unknown")


def decode_json(payload, label):
    def invalid_constant(_value):
        raise ValueError("non-JSON number")

    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_json_object,
                           parse_constant=invalid_constant)
    except (UnicodeError, ValueError, VerificationError) as error:
        # Keys or malformed content may contain credentials; do not echo them.
        raise VerificationError(f"invalid {label} JSON") from error
    if not isinstance(value, dict):
        raise VerificationError(f"{label} must be an object")
    return value


def _text(value, label):
    if (not isinstance(value, str) or not value.strip()
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise VerificationError(f"{label} must be a nonblank literal string")
    return value


def _id(value):
    if (not isinstance(value, str) or not IDENTIFIER.fullmatch(value)
            or WINDOWS_DEVICE.fullmatch(value)):
        raise VerificationError("catalog instance/profile identifier is invalid")
    return value


def _path(value, flavor, *, canonical=True):
    """Parse a local path under the recorded flavor; no host Path operations."""
    _text(value, "recorded path")
    if flavor not in ("posix", "windows"):
        raise VerificationError("recorded path_flavor is invalid")
    if value.startswith(("//", "\\\\")):
        raise VerificationError("recorded network/device paths are unsupported")
    path = (PureWindowsPath if flavor == "windows" else PurePosixPath)(value)
    if flavor == "windows":
        if path.drive and not re.fullmatch(r"[A-Za-z]:", path.drive):
            raise VerificationError("recorded Windows drive is invalid")
        if (path.drive and not path.is_absolute()) or (path.root and not path.drive):
            raise VerificationError("recorded Windows path must not be drive-relative or drive-implicit")
        components = path.parts[1:] if path.anchor else path.parts
        for part in components:
            if not canonical and part in (".", ".."):
                continue
            if (part.endswith((" ", ".")) or any(c in ':*?"<>|' for c in part)
                    or re.search(r"~[0-9]+(?:\.|$)", part)
                    or WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" "))):
                raise VerificationError("recorded Windows path contains an alias or reserved component")
    elif "\\" in value or PureWindowsPath(value).drive:
        raise VerificationError("recorded POSIX path has foreign syntax")
    if canonical and (not path.is_absolute() or ".." in path.parts
                      or value not in {str(path), path.as_posix()}):
        raise VerificationError("recorded binding must be a canonical absolute path")
    return path


def resolve_declared(repository, value, flavor):
    """Lexically normalize supported declarations, including external ../ paths."""
    raw = _path(value, flavor, canonical=False)
    combined = raw if raw.is_absolute() else repository / raw
    parts = []
    for component in combined.parts[1:]:
        if component == "..":
            if parts:
                parts.pop()
        elif component != ".":
            parts.append(component)
    resolved = type(repository)(combined.anchor, *parts)
    return _path(str(resolved), flavor)


def _overlaps(first, second):
    a, b = (tuple(part.casefold() for part in path.parts) for path in (first, second))
    return a[:len(b)] == b or b[:len(a)] == a


def _entry(document):
    from instance_context import parse_endpoint

    object_fields(document, ("java_target", "signalling_target", "media_target",
                             "geyser_advertise_address"), label="catalog entry")
    endpoints = [parse_endpoint(document[name], "catalog entry", local=True)
                 for name in ("java_target", "signalling_target", "media_target")]
    advertised = str(parse_endpoint(document["geyser_advertise_address"], "catalog entry"))
    if endpoints[0].port in {endpoints[1].port, 25566, 25567, 25564, 8000} or any(
            endpoint.port in {25566, 25567, 25564, 8000} for endpoint in endpoints[1:]):
        raise VerificationError("catalog entry ports conflict")
    return dict(zip(("java_target", "signalling_target", "media_target",
                     "geyser_advertise_address"), [*(str(item) for item in endpoints), advertised]))


def validate_catalog(deployment, mapping, binding):
    """Validate schema2 as captured data and bind every selected path lexically."""
    object_fields(binding, BINDING_KEYS, label="recovery binding")
    if type(binding["root_adapter"]) is not bool:
        raise VerificationError("recovery root_adapter must be boolean")
    flavor = binding["path_flavor"]
    paths = {name: _path(value, flavor) for name, value in binding.items()
             if name not in {"path_flavor", "root_adapter", "profile_descriptor"}}
    descriptor = binding["profile_descriptor"]
    if descriptor is not None:
        descriptor = _path(descriptor, flavor)
    root = paths["repository"]
    if paths["pack_root"] != root / "public/packs":
        raise VerificationError("recovery pack root differs from deployment publication store")
    object_fields(deployment, ("schema_version", "deployment_id", "default_instance", "control_dir",
                               "entry", "instances", "backup"), ("timeouts",), "deployment catalog")
    if type(deployment["schema_version"]) is not int or deployment["schema_version"] != 2:
        raise VerificationError("deployment catalog schema_version must be 2")
    try:
        identity = UUID(deployment["deployment_id"])
        if not identity.int or str(identity) != deployment["deployment_id"]:
            raise ValueError("noncanonical UUID")
    except (ValueError, AttributeError, TypeError) as error:
        raise VerificationError("deployment catalog identity is invalid") from error
    object_fields(mapping, ("schema_version", "deployment_id", "instance_id", "instance", "entry",
                            "backup", "backup_resolved_targets"), label="selected catalog mapping")
    if (type(mapping["schema_version"]) is not int or mapping["schema_version"] != 2
            or mapping["deployment_id"] != deployment["deployment_id"]):
        raise VerificationError("selected catalog identity/schema differs from full catalog")
    instance_id = _id(mapping["instance_id"])
    default = _id(deployment["default_instance"])
    declarations = deployment["instances"]
    if (not isinstance(declarations, dict) or not declarations or default not in declarations
            or instance_id not in declarations):
        raise VerificationError("deployment catalog must contain selected and default instances")
    timeouts = deployment.get("timeouts", {})
    object_fields(timeouts, (), ("announce", "stop", "ready"), "catalog timeouts")
    for name, value in timeouts.items():
        minimum, maximum = (0, 300) if name == "announce" else (1, 3600)
        if type(value) is not int or not minimum <= value <= maximum:
            raise VerificationError("catalog timeouts value is invalid")
    if _entry(deployment["entry"]) != mapping["entry"]:
        raise VerificationError("selected entry differs from full catalog")
    policy = decode_backup_policy(deployment["backup"])
    if mapping["backup"] != deployment["backup"]:
        raise VerificationError("selected backup policy differs from full catalog")
    validate_recorded_bases(mapping["backup_resolved_targets"], policy)
    bases = [_path(value, flavor) for value in mapping["backup_resolved_targets"]]
    if bases != [resolve_declared(root, value, flavor) for value in policy.targets]:
        raise VerificationError("selected backup targets differ from declared targets")
    if paths["control_dir"] != resolve_declared(root, deployment["control_dir"], flavor):
        raise VerificationError("catalog control path differs from recovery binding")
    source_paths = [paths["catalog"], root / "settings", root / "profiles", root / "config",
                    root / "runtime.lock.json", root / "config.lock.json", root / ".tmp/startup",
                    paths["pack_root"]]
    if any(_overlaps(paths["pack_root"], path) for path in [paths["control_dir"], *source_paths[:-1]]):
        raise VerificationError("deployment publication store overlaps source/control paths")
    evidence_excluded = [paths["catalog"], paths["control_dir"], root / "settings", root / ".tmp",
                         root / "config", root / "runtime.lock.json", root / "config.lock.json",
                         paths["pack_root"]]
    instance_paths = {}
    for name, declaration in declarations.items():
        _id(name)
        object_fields(declaration, ("profile", "directory", "settings", "java"), label="catalog declaration")
        if declaration["profile"] == ".":
            if name != "legacy" or declaration["directory"] != "server":
                raise VerificationError("catalog root adapter must be legacy/server")
            profile = root
        else:
            value = _text(declaration["profile"], "catalog profile")
            parts = value.split("/")
            if len(parts) != 2 or parts[0] != "profiles":
                raise VerificationError("catalog profile must be profiles/ID")
            _id(parts[1])
            profile = root / value
        data, settings, _java = [resolve_declared(root, declaration[key], flavor)
                                 for key in ("directory", "settings", "java")]
        if _overlaps(settings, paths["pack_root"]):
            raise VerificationError("catalog settings overlap deployment publication store")
        instance_paths[name] = (profile, data, settings)
        source_paths.append(settings)
        evidence_excluded.extend((data, settings, profile / "config"))
    settings_paths = [item[2] for item in instance_paths.values()]
    for index, first in enumerate(settings_paths):
        if any(_overlaps(first, second) for second in settings_paths[index + 1:]):
            raise VerificationError("catalog settings paths overlap")
    if any(_overlaps(paths["control_dir"], source) for source in source_paths):
        raise VerificationError("catalog control/source paths overlap")
    data_paths = []
    for _profile, data, _settings in instance_paths.values():
        if any(_overlaps(data, protected) for protected in [paths["control_dir"], *source_paths, *data_paths]):
            raise VerificationError("catalog data/source paths overlap")
        data_paths.append(data)
    protected = [paths["control_dir"], *source_paths, *data_paths]
    if any(_overlaps(base, source) for base in bases for source in protected):
        raise VerificationError("catalog backup targets overlap protected paths")
    selected = declarations[instance_id]
    if mapping["instance"] != selected:
        raise VerificationError("selected declaration differs from full catalog")
    profile, data, settings = instance_paths[instance_id]
    root_adapter = selected["profile"] == "."
    expected_descriptor = None if root_adapter else profile / "profile.json"
    admission = root / "profiles/legacy-root/admission.json" if root_adapter else profile / "admission.json"
    if (binding["root_adapter"] != root_adapter or descriptor != expected_descriptor
            or (paths["profile_dir"], paths["data_dir"], paths["settings"]) != (profile, data, settings)
            or paths["admission"] != admission):
        raise VerificationError("selected paths differ from recovery binding")
    evidence_excluded.extend((admission, profile / "runtime.lock.json", profile / "config.lock.json"))
    if descriptor is not None:
        evidence_excluded.append(descriptor)
    return root, flavor, evidence_excluded


def settings_document(payload):
    """Layout5 unresolved settings schema; never resolve credentials."""
    settings = decode_json(payload, "settings")
    object_fields(settings, ("schema_version", "values"), ("resource_packs",), "settings")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise VerificationError("archived settings schema_version must be 1")
    values = settings["values"]
    if not isinstance(values, dict):
        raise VerificationError("archived settings values must be an object")
    for name, value in values.items():
        if not VARIABLE.fullmatch(name) or name in RESERVED_ENTRY_NAMES:
            raise VerificationError("archived settings input name is invalid or catalog-owned")
        if (not isinstance(value, str) or (not value.strip() and not (name == "PACK_URL" and value == ""))
                or "${" in value or (value.startswith("env:") and not VARIABLE.fullmatch(value[4:]))):
            raise VerificationError("archived settings input value is invalid")
    if "resource_packs" in settings:
        # This validates only unresolved syntax; no URL is opened or printed.
        from host_settings import validate_resource_packs
        validate_resource_packs(settings["resource_packs"])
    return settings


def input_inventory(manifest, settings):
    occurrences = {}
    for entry in manifest.values():
        for name, default in entry["placeholders"].items():
            if not VARIABLE.fullmatch(name):
                raise VerificationError("config placeholder name is invalid")
            occurrences.setdefault(name, []).append(default)
    if set(settings["values"]) - occurrences.keys():
        raise VerificationError("archived settings contains undeclared inputs")
    inputs = []
    for name, defaults in sorted(occurrences.items()):
        if name in RESERVED_ENTRY_NAMES or (name == "PACK_URL" and "resource_packs" in settings):
            continue
        complete = all(value is not None for value in defaults)
        if name in settings["values"]:
            value = settings["values"][name]
            kind, environment = (("environment-reference", value[4:]) if value.startswith("env:")
                                 else ("literal", None))
        else:
            kind, environment = ("ambient-with-default" if complete else "ambient-required"), name
        inputs.append({"name": name, "kind": kind, "environment": environment, "defaults_complete": complete})
    return inputs


def config_manifest(payload):
    from apply_config import parse_manifest

    document = decode_json(payload, "config lock")
    object_fields(document, ("schema_version", "files"), ("notes",), "config lock")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise VerificationError("config lock schema_version must be 1")
    return parse_manifest(payload)


def external_assets(packs):
    assets = json.loads(json.dumps(EXTERNAL_ASSETS))
    slots = [{"kind": row["kind"], "name": row["name"]}
             for row in packs["slots"] if row["mode"] == "external"]
    assets["resource-packs"] = {"status": "external" if slots else "none", "reference": "packs.json", "slots": slots}
    return assets


def recovery_document(context, config_bytes, settings_bytes, packs):
    binding = {"path_flavor": "windows" if os.name == "nt" else "posix",
               "repository": str(context.repository), "catalog": str(context.catalog_path),
               "profile_dir": str(context.profile_dir),
               "profile_descriptor": str(context.profile_path) if context.profile_path is not None else None,
               "admission": str(context.admission_path), "settings": str(context.settings_path),
               "data_dir": str(context.data_dir), "control_dir": str(context.control_dir),
               "root_adapter": context.profile_path is None,
               "pack_root": str(context.repository / "public/packs")}
    return {"schema_version": 2, "scope": "selected-instance", "binding": binding,
            "inputs": input_inventory(config_manifest(config_bytes), settings_document(settings_bytes)),
            "external_assets": external_assets(packs),
            "admission": {"reference": "admission-observation.json"}, "packs": {"reference": "packs.json"}}


def validate_provenance(files, implementation_revision, *, native_properties=b"", generation=None):
    """Check exact bytes and semantic relations, returning safe CLI summaries."""
    from admission_observation import validate_archived_observation
    from resource_pack_assets import validate_pack_manifest
    from apply_config import classify, PLACEHOLDER
    from instance_context import _descriptor, baseline_profile, canonical_json, BASELINE_SHA256
    from tooling_provenance import validate_tooling

    if not SOURCE_NAMES <= files.keys() or any(not isinstance(value, bytes) for value in files.values()):
        raise VerificationError("snapshot lacks complete immutable source provenance")
    recovery = decode_json(files["recovery.json"], "recovery")
    object_fields(recovery, ("schema_version", "scope", "binding", "inputs", "external_assets", "admission", "packs"))
    packs = decode_json(files["packs.json"], "pack inventory")
    settings = settings_document(files["settings.json"])
    validate_pack_manifest(packs, settings, native_properties)
    if (type(recovery["schema_version"]) is not int or recovery["schema_version"] != 2
            or recovery["scope"] != "selected-instance" or recovery["external_assets"] != external_assets(packs)
            or recovery["admission"] != {"reference": "admission-observation.json"}
            or recovery["packs"] != {"reference": "packs.json"}):
        raise VerificationError("recovery version, scope or external asset categories are invalid")
    mapping = decode_json(files["catalog.json"], "selected catalog")
    deployment = decode_json(files["deployment.json"], "deployment catalog")
    root, flavor, excluded = validate_catalog(deployment, mapping, recovery["binding"])
    profile = _descriptor(decode_json(files["profile.json"], "profile"))
    runtime = parse_lock(files["runtime.lock.json"])
    server = next(item for item in runtime["artifacts"] if item["kind"] == "server")
    if server["version"] != profile["minecraft_version"] or not server.get("build"):
        raise VerificationError("archived profile/runtime release or build differs")
    if recovery["binding"]["root_adapter"] and (
            files["profile.json"] != canonical_json(baseline_profile())
            or (server["version"], server["build"], server["sha256"].lower()) != ("26.2", "135", BASELINE_SHA256)):
        raise VerificationError("archived root adapter differs from baseline")
    manifest = config_manifest(files["config.lock.json"])
    expected_names = set(SOURCE_NAMES)
    template_aliases = set()
    for name, entry in manifest.items():
        relative = relative_path(name, "config template")
        if (name.casefold() in template_aliases or any(WINDOWS_DEVICE.fullmatch(part.partition(".")[0]) for part in relative.parts)
                or entry["class"] != "source" or classify(name) != "source"):
            raise VerificationError("archived config template scope or alias is invalid")
        template_aliases.add(name.casefold())
        expected_names.add("config/" + name)
        payload = files.get("config/" + name)
        if payload is None or not SHA256.fullmatch(entry["sha256"].lower()) or digest(payload) != entry["sha256"].lower():
            raise VerificationError("archived config template differs from config lock")
        try:
            declared = set(entry["placeholders"])
            actual = set(PLACEHOLDER.findall(payload.decode("utf-8")))
        except UnicodeError as error:
            raise VerificationError("archived config template must use UTF-8") from error
        if declared != actual:
            raise VerificationError("archived config placeholders differ from config lock")
    expected_inputs = input_inventory(manifest, settings)
    inputs = recovery["inputs"]
    if not isinstance(inputs, list):
        raise VerificationError("recovery inputs must be an array")
    for item in inputs:
        object_fields(item, ("name", "kind", "environment", "defaults_complete"), label="recovery input")
        if type(item["defaults_complete"]) is not bool:
            raise VerificationError("recovery input defaults_complete must be boolean")
    if inputs != expected_inputs:
        raise VerificationError("recovery input inventory differs from captured lock/settings")
    def check_report(relative):
        path = resolve_declared(root, relative, flavor)
        if any(_overlaps(path, protected) for protected in excluded):
            raise VerificationError("archived admission report overlaps protected source/data paths")
    observation = decode_json(files["admission-observation.json"], "admission observation")
    report_names = validate_archived_observation(observation, files.get("admission.json"), files, files,
                                                  validate_path=check_report)
    if generation is not None and observation["status"] != "valid":
        raise VerificationError("generation snapshot requires valid launch admission observation")
    expected_names.update(report_names)
    if "admission.json" in files:
        expected_names.add("admission.json")
    if set(files) != expected_names:
        raise VerificationError("snapshot provenance does not have exact source/evidence coverage")
    tooling = validate_tooling(decode_json(files["tooling.json"], "tooling"))
    if tooling.revision != implementation_revision:
        raise VerificationError("snapshot implementation revision differs from tooling manifest")
    pack_count = sum(row["mode"] != "disabled" for row in packs["slots"])
    return {"scope": "selected-instance", "deployment_id": mapping["deployment_id"],
            "instance_id": mapping["instance_id"], "catalog_instance_count": len(deployment["instances"]),
            "report_payload_count": len(report_names), "inputs": inputs,
            "admission_status": observation["status"], "admission_reasons": observation["reasons"],
            "local_pack_asset_count": len(packs["assets"]),
            "external_pack_slot_count": sum(row["mode"] == "external" for row in packs["slots"]),
            "external_assets": recovery["external_assets"], "java_major": profile["java_major"],
            "runtime_artifact_count": len(runtime["artifacts"]), "enabled_pack_declaration_count": pack_count,
            "tooling_manifest_sha256": tooling.document()["manifest_sha256"],
            "tooling_git_match": tooling.document()["git_match"]}
