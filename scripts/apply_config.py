#!/usr/bin/env python3
"""Render the tracked configuration tree into a server directory, and nothing else."""

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from entry_config import RESERVED_ENTRY_NAMES, project_entry, reject_reserved_inputs
from host_settings import ENV_REFERENCE, read_host_settings, validate_pack_url
from verify_runtime import (
    VerificationError,
    relative_path,
    require_text,
    safe_path,
    unique_json_object,
)

PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
SOURCE_ROOT_FILES = {
    "server.properties", "bukkit.yml", "spigot.yml", "commands.yml", "permissions.yml",
}

# Instance state is never written from the bundle. These paths are produced by
# the host while it runs, so a second host legitimately holds different bytes.
INSTANCE_TOP_PREFIXES = (
    "world/",
    "logs/",
    "cache/",
    ".paper/",
    "libraries/",
    "versions/",
    "packs/",
)
INSTANCE_PLUGIN_DIRS = (
    "data/",
    "players/",
    "playerdata/",
    "profiles/",
    "skins/",
    "cache/",
    "tmp/",
    "logs/",
    "nethernet/",
    "locales/",
    "claimdata/",
)
INSTANCE_SUFFIXES = (
    ".db",
    ".db-shm",
    ".db-wal",
    ".sqlite",
    ".sqlite3",
    ".player",
    ".playerskin",
    ".customskin",
    ".lock",
    ".log",
    ".7z",
    ".zip",
)
INSTANCE_BASENAMES = (
    "worlds.yml",
    "anchors.yml",
    "key.pem",
    ".license",
    "ops.json",
    "whitelist.json",
    "banned-ips.json",
    "banned-players.json",
    "usercache.json",
    "eula.txt",
    "start.cmd",
)
INSTANCE_PLUGIN_PATHS = (
    "griefpreventiondata/messages.yml",
    "griefpreventiondata/_schemaversion",
    "griefpreventiondata/softmute.txt",
    "griefpreventiondata/bannedwords.txt",
)


def classify(relative):
    """Return the class of a server-relative path: `source` or `instance`."""
    parts = PurePosixPath(relative).parts
    if not parts:
        return "instance"
    if parts[0] not in {"config", "plugins"} and relative not in SOURCE_ROOT_FILES:
        return "instance"
    # State aliases must be protected on every host, including case-sensitive
    # hosts preparing a Windows bundle. Keep the source-root allowlist above exact.
    if f"{parts[0]}/" in INSTANCE_TOP_PREFIXES:
        return "instance"
    if parts[0] == "plugins":
        if len(parts) < 3:
            return "instance"
        inside = "/".join(parts[2:]).casefold()
        for component in INSTANCE_PLUGIN_DIRS:
            if inside == component or inside.startswith(component):
                return "instance"
        if f"{parts[1].casefold()}/{inside}" in INSTANCE_PLUGIN_PATHS:
            return "instance"
    basename = parts[-1].casefold()
    if basename in INSTANCE_BASENAMES or basename.endswith(INSTANCE_SUFFIXES):
        return "instance"
    return "source"


def read_manifest(path):
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise VerificationError(f"cannot read manifest {path}: {error}") from error
    except UnicodeError as error:
        raise VerificationError("manifest must use UTF-8") from error
    return parse_manifest(raw)


def parse_manifest(raw):
    """Decode exactly the manifest bytes captured for this rendering operation."""
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        manifest = json.loads(raw, object_pairs_hook=unique_json_object)
    except (ValueError, UnicodeError) as error:
        raise VerificationError(f"manifest is not valid JSON: {error}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
        raise VerificationError("manifest must hold a `files` list")
    entries = {}
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise VerificationError("manifest entry must be an object")
        for key in ("path", "class", "sha256"):
            if key not in entry:
                raise VerificationError(f"manifest entry is missing {key!r}")
        relative = relative_path(entry["path"], "manifest path").as_posix()
        if relative in entries:
            raise VerificationError(f"manifest declares {relative} twice")
        specs = {}
        placeholders = entry.get("placeholders", [])
        if placeholders is None:
            placeholders = []
        if not isinstance(placeholders, list):
            raise VerificationError(f"{relative}: placeholders must be an array")
        for placeholder in placeholders:
            if not isinstance(placeholder, dict):
                raise VerificationError(f"{relative}: a placeholder must be an object")
            name = require_text(placeholder.get("name"), "placeholder name")
            if name in specs:
                raise VerificationError(f"{relative} declares ${{{name}}} twice")
            default = placeholder.get("default")
            if default is not None and not isinstance(default, str):
                raise VerificationError(f"{relative}: default for {name} must be a string")
            specs[name] = default
        entries[relative] = {
            "path": relative,
            "class": require_text(entry["class"], "manifest class"),
            "sha256": require_text(entry["sha256"], "manifest sha256"),
            "placeholders": specs,
        }
    return entries


def fingerprint(path):
    digest = hashlib.sha256()
    try:
        with Path(path).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as error:
        raise VerificationError(f"cannot read template {path}: {error}") from error
    return digest.hexdigest()


def read_values(assignments):
    values = {}
    for assignment in assignments:
        name, separator, value = assignment.partition("=")
        if not separator or not name:
            raise VerificationError("--set expects NAME=VALUE")
        if name in values:
            raise VerificationError(f"--set names {name} twice")
        values[name] = value
    return values


def read_settings(path):
    """Read host values and resolve their credential references for deployment."""
    return resolve_settings(read_host_settings(path))


def resolve_settings(settings, environment=None):
    environment = os.environ if environment is None else environment
    resolved = {}
    for name, value in settings["values"].items():
        if name == "PACK_URL" and "resource_packs" in settings:
            resolved[name] = ""
        elif value.startswith(ENV_REFERENCE):
            variable = value[len(ENV_REFERENCE):]
            if variable not in environment:
                raise VerificationError(
                    f"settings value {name} needs {variable} in the environment"
                )
            resolved[name] = environment[variable]
        else:
            resolved[name] = value
    return resolved


def resolve(name, values, default, settings, environment=None):
    environment = os.environ if environment is None else environment
    if name in values:
        value = values[name]
    elif name in settings:
        value = settings[name]
    elif name in environment:
        value = environment[name]
    elif default is not None:
        value = default
    else:
        value = None
    if value is None:
        raise VerificationError(
            f"no value for ${{{name}}}; pass --set {name}=VALUE or export {name}"
        )
    if "${" in value:
        raise VerificationError(
            f"value for {name} still contains a placeholder"
        )
    if name == "PACK_URL":
        validate_pack_url(value)
    return value


def render(payload, relative, specs, values, settings, environment=None, generated=None):
    generated = {} if generated is None else generated
    def replace(match):
        name = match.group(1)
        if name not in specs:
            raise VerificationError(
                f"{relative} uses ${{{name}}}, which the manifest does not declare"
            )
        if name in RESERVED_ENTRY_NAMES:
            if name not in generated:
                raise VerificationError(f"{name} requires selected catalog entry generation")
            value = generated[name]
        else:
            value = resolve(name, values, specs[name], settings, environment)
        if relative.endswith(".properties"):
            if any(ord(character) < 32 or ord(character) == 127 for character in value):
                raise VerificationError(f"value for {name} contains a control character")
            value = value.replace("\\", "\\\\")
            if value.startswith(" "):
                value = "\\" + value
        return value

    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise VerificationError(f"{relative} is not UTF-8: {error}") from error
    rendered = PLACEHOLDER.sub(replace, text)
    return rendered.encode("utf-8")


def plan(config_dir, server_dir, manifest, values, settings, *, payloads=None,
         environment=None, generated=None):
    """Return [(status, relative, destination, payload)] without writing anything."""
    root = Path(server_dir)
    if root.exists() and not root.is_dir():
        raise VerificationError(f"server directory is not a directory: {server_dir}")
    root = root.resolve()
    try:
        native_saves = [directory.resolve() for directory in root.iterdir()
                        if directory.is_dir() and (directory / "level.dat").is_file()] if root.exists() else []
    except (OSError, RuntimeError) as error:
        raise VerificationError(f"cannot inspect native saves: {error}") from error
    declared = {name for entry in manifest.values() for name in entry["placeholders"]}
    unknown = sorted(set(settings) - declared)
    if unknown:
        raise VerificationError(
            f"settings names {unknown[0]}, which no template declares"
        )
    results = []
    for relative, entry in manifest.items():
        if entry["class"] != "source":
            raise VerificationError(
                f"{relative} is classed {entry['class']!r}; only source may be applied"
            )
        if classify(relative) != "source":
            raise VerificationError(
                f"{relative} is instance state; it is never applied from the bundle"
            )
        if payloads is None:
            template = safe_path(Path(config_dir).resolve(), relative)
            if not template.is_file():
                raise VerificationError(f"{relative} is in the manifest but missing from {config_dir}")
            template_payload = template.read_bytes()
        else:
            template_payload = payloads[relative]
        actual = hashlib.sha256(template_payload).hexdigest()
        if actual != entry["sha256"].lower():
            raise VerificationError(
                f"{relative} drifted from the manifest:"
                f" expected={entry['sha256'].lower()} actual={actual}"
            )
        destination = safe_path(root, relative)
        if any(destination.resolve().is_relative_to(save) for save in native_saves):
            raise VerificationError(f"{relative} is inside a native save; it is never applied")
        payload = render(
            template_payload, relative, entry["placeholders"], values, settings,
            environment, generated,
        )
        if not destination.exists():
            results.append(("CREATE", relative, destination, payload))
        elif destination.is_file() and destination.read_bytes() == payload:
            results.append(("UNCHANGED", relative, destination, payload))
        else:
            results.append(("UPDATE", relative, destination, payload))

    declared = {str(entry["path"]) for entry in manifest.values()}
    for path in sorted(Path(config_dir).rglob("*")) if payloads is None else ():
        if not path.is_file():
            continue
        relative = path.relative_to(config_dir).as_posix()
        if relative not in declared:
            raise VerificationError(
                f"{relative} is in {config_dir} but not in the manifest"
            )
    return results


def apply(results, before_replace=None):
    published = 0
    for status, relative, destination, payload in results:
        if status == "UNCHANGED":
            continue
        temporary = destination.with_name(f"{destination.name}.tmp.{os.getpid()}")
        created = False
        try:
            if before_replace is not None:
                before_replace(relative, destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Never follow or truncate a pre-existing temporary path (including
            # a link left by another writer). Cleanup owns only our new file.
            with temporary.open("xb") as stream:
                created = True
                stream.write(payload)
            os.replace(temporary, destination)
            published += 1
        except (OSError, VerificationError, RuntimeError) as error:
            if created:
                try:
                    temporary.unlink()
                except OSError:
                    pass
            recovery = ("; configuration may be partially applied; reapply and --check after correcting the cause"
                        if published else "; no native files were replaced")
            raise VerificationError(f"cannot write {relative}: {error}{recovery}") from error


def _reject_inputs(values, environment):
    try:
        reject_reserved_inputs(values, "--set")
        reject_reserved_inputs(environment, "render environment")
    except ValueError as error:
        raise VerificationError(str(error)) from error


def _members(config_dir, *, selected=False):
    """Observe all members, including empty directories, without creating paths."""
    from instance_context import checked_path

    members = []
    for path in sorted(Path(config_dir).rglob("*")):
        if selected:
            checked_path(path, directory=path.is_dir())
        members.append((path.relative_to(config_dir).as_posix(), path.is_dir()))
    return tuple(members)


@dataclass(frozen=True)
class SourceSnapshot:
    context: object
    files: object
    members: tuple
    manifest: object
    payloads: object
    runtime_lock: object


def capture_sources(context):
    """Capture before a lease; all later planning uses these exact source bytes."""
    from instance_context import checked_path, freeze
    from verify_runtime import parse_lock

    files = {}
    for path in (context.catalog_path, context.settings_path, context.profile_path,
                 context.runtime_lock_path, context.config_lock_path):
        files[path] = checked_path(path, directory=False).read_bytes()
    manifest = parse_manifest(files[context.config_lock_path])
    runtime_lock = parse_lock(files[context.runtime_lock_path], str(context.runtime_lock_path))
    members = _members(context.config_dir, selected=True)
    payloads = {}
    for relative, directory in members:
        if not directory:
            path = checked_path(context.config_dir / relative, directory=False)
            payloads[relative] = files[path] = path.read_bytes()
    sources = SourceSnapshot(context, MappingProxyType(files), members,
                             freeze(manifest), MappingProxyType(payloads), freeze(runtime_lock))
    recheck_sources(context, sources)
    return sources


def recheck_sources(context, sources):
    """Refuse changed bindings or observed source bytes, never refresh a baseline."""
    from instance_context import checked_path, validate_sources

    if context != sources.context:
        raise VerificationError("instance binding changed after source capture")
    validate_sources(context)
    for path, payload in sources.files.items():
        if checked_path(path, directory=False).read_bytes() != payload:
            raise VerificationError(f"configuration source changed after capture: {path}")
    if _members(context.config_dir, selected=True) != sources.members:
        raise VerificationError("configuration template membership changed after capture")


def _ordinary_inputs(document, values, environment):
    # Ownership conflicts precede unrelated credential resolution.
    _reject_inputs(values, environment)
    try:
        reject_reserved_inputs(document["values"], "settings values")
    except ValueError as error:
        raise VerificationError(str(error)) from error
    values = dict(values)
    if "resource_packs" in document:
        if values.get("PACK_URL", "") != "":
            raise VerificationError("--set PACK_URL conflicts with settings resource_packs; configure the policy instead")
        values["PACK_URL"] = ""
    return values, resolve_settings(document, environment)


def build_selected_plan(context, sources, values, environment):
    """Internal no-write builder shared by selected CLI and isolated test setup."""
    from instance_context import validate_profile_runtime

    _reject_inputs(values, environment)
    recheck_sources(context, sources)
    validate_profile_runtime(context, sources.runtime_lock)
    manifest, payloads = sources.manifest, sources.payloads
    missing = set(manifest) - set(payloads)
    if missing:
        raise VerificationError(f"{sorted(missing)[0]} is in the manifest but missing from {context.config_dir}")
    extra = set(payloads) - set(manifest)
    if extra:
        raise VerificationError(f"{sorted(extra)[0]} is in {context.config_dir} but not in the manifest")
    values, settings = _ordinary_inputs(context.settings_document, values, environment)
    results = plan(context.config_dir, context.data_dir, manifest, values, settings,
                   payloads=payloads, environment=environment, generated=project_entry(context.entry))
    for _, relative, destination, _ in results:
        if _destination(context, relative) != destination:
            raise VerificationError("configuration destination changed during planning")
    recheck_sources(context, sources)
    return results


def _destination(context, relative):
    """Repeat containment and native-save checks immediately before replacement."""
    from instance_context import checked_path

    root = checked_path(context.data_dir)
    destination = checked_path(safe_path(root, relative), directory=False)
    if root.exists():
        for child in root.iterdir():
            if child.is_dir() and (child / "level.dat").is_file() and destination.is_relative_to(child.resolve()):
                raise VerificationError(f"{relative} is inside a native save; it is never applied")
    return destination


def _build_artifact_plan(args, values, environment):
    manifest = read_manifest(args.lock)
    # Inspect the complete tree before resolving any credentials, including tokens
    # in comments and unlisted members. Artifact mode never owns entry inputs.
    for entry in manifest.values():
        try:
            reject_reserved_inputs(entry["placeholders"], "artifact manifest")
        except ValueError as error:
            raise VerificationError(str(error)) from error
        for default in entry["placeholders"].values():
            if default is not None and RESERVED_ENTRY_NAMES.intersection(PLACEHOLDER.findall(default)):
                raise VerificationError("artifact defaults must not reference catalog entry inputs")
    payloads = {}
    for relative, directory in _members(args.config_dir):
        if not directory:
            payload = safe_path(args.config_dir.resolve(), relative).read_bytes()
            if any(("${" + name + "}").encode() in payload for name in RESERVED_ENTRY_NAMES):
                raise VerificationError("artifact templates must not reference catalog entry inputs")
            payloads[relative] = payload
    if set(manifest) - set(payloads):
        raise VerificationError(f"{sorted(set(manifest) - set(payloads))[0]} is in the manifest but missing from {args.config_dir}")
    if set(payloads) - set(manifest):
        raise VerificationError(f"{sorted(set(payloads) - set(manifest))[0]} is in {args.config_dir} but not in the manifest")
    document = read_host_settings(args.settings)
    values, settings = _ordinary_inputs(document, values, environment)
    return plan(args.config_dir, args.server_dir, manifest, values, settings,
                payloads=payloads, environment=environment)


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\n")


def main(argv=None):
    repository = Path(__file__).resolve().parent.parent
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", type=Path)
    parser.add_argument("--lock", type=Path)
    parser.add_argument("--server-dir", type=Path)
    parser.add_argument("--settings", type=Path, default=None)
    parser.add_argument("--instance")
    parser.add_argument("--artifact", action="store_true")
    parser.add_argument("--set", dest="values", action="append", default=[], metavar="NAME=VALUE")
    preview = parser.add_mutually_exclusive_group()
    preview.add_argument("--dry-run", action="store_true")
    preview.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw_flags = (args.config_dir, args.lock, args.server_dir, args.settings)
        if args.instance is not None and (args.artifact or any(path is not None for path in raw_flags)):
            raise VerificationError("--instance cannot be combined with --artifact or explicit raw path flags")
        if args.artifact and not (args.check or args.dry_run):
            raise VerificationError("--artifact requires --check or --dry-run; artifact application is not supported")
        if args.instance is None:
            missing = [flag for flag, value in (
                ("--config-dir", args.config_dir),
                ("--lock", args.lock),
                ("--server-dir", args.server_dir),
            ) if value is None]
            if missing:
                raise VerificationError(
                    f"pass --instance ID or explicit {', '.join(missing)}"
                )
        values = read_values(args.values)
        environment = MappingProxyType(dict(os.environ))
        _reject_inputs(values, environment)
        if args.artifact:
            results = _build_artifact_plan(args, values, environment)
            print("artifact comparison (read-only; no deployment claim)")
            return _report(args, results)

        from instance_context import load_deployment
        from instance_guard import (
            declared_context,
            offline_writer,
            validate_selected_paths,
        )
        if args.instance is not None:
            context = load_deployment(repository).select(args.instance, for_start=False)
            args.settings = context.settings_path
        else:
            context = declared_context(args.server_dir, repository)
            validate_selected_paths(context, config_dir=args.config_dir, config_lock=args.lock,
                                    settings=args.settings)
        sources = capture_sources(context)
        if args.check or args.dry_run:
            return _report(args, build_selected_plan(context, sources, values, environment))
        with offline_writer(context.data_dir, config_dir=context.config_dir,
                            config_lock=context.config_lock_path, settings=context.settings_path,
                            repository=context.repository) as fresh:
            results = build_selected_plan(fresh, sources, values, environment)

            def before_replace(relative, destination):
                recheck_sources(fresh, sources)
                if _destination(fresh, relative) != destination:
                    raise VerificationError("configuration destination changed before publication")

            apply(results, before_replace)
            return _report(args, results)
    except (VerificationError, OSError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


def _report(args, results):
    if args.settings is not None:
        print(f"settings   {args.settings}")
    for status, relative, _, _ in results:
        print(f"{status:<9} {relative}")
    if args.check:
        return int(any(status != "UNCHANGED" for status, _, _, _ in results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
