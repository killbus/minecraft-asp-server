"""Whole-instance restore contracts: plan, extract, validate, swap and roll back."""

import gzip
import os
import shutil
import stat
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import instance_context as contexts
import instance_restore as restore
from instance_process import Lease, LeaseBusy, root_lease_path
from verify_runtime import VerificationError

from tests import scratch
from tests.test_instance_context import fixture, fixture_plan


class RestoreFixtureTests(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(scratch.directory("instance-restore-"))
        fixture(self.root, render_native=False)
        selected = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        self.context = contexts.load_deployment(self.root).select()
        self.storage = self.root / "backups/duplicacy"
        self.storage.mkdir(parents=True, exist_ok=True)

    def plan_kwargs(self, **changes):
        values = {"revision": None, "target_index": 0, "to_dir": None,
                  "dry_run": False, "chunks": False}
        values.update(changes)
        return values

    def fake_plan(self, context=None, revision=3):
        context = context or self.context
        return (str(self.storage), "duplicacy", {}, False, revision, False)

    # ---- planning gates -------------------------------------------------

    def test_target_index_and_revision_bounds_are_usage_errors(self):
        for kwargs in ({"target_index": 1}, {"target_index": -1}, {"revision": 0}, {"revision": -3}):
            with self.subTest(**kwargs), self.assertRaisesRegex(VerificationError, "range|positive"):
                restore.dispatch_restore(self.context, **self.plan_kwargs(**kwargs))

    def test_to_dir_rejects_existing_nonempty_and_overlapping_targets(self):
        occupied = self.root / "occupied"
        occupied.mkdir()
        (occupied / "data").write_bytes(b"present")
        with self.assertRaisesRegex(VerificationError, "empty"):
            restore.dispatch_restore(self.context, **self.plan_kwargs(to_dir=str(occupied)))
        file_target = self.root / "target-file"
        file_target.write_bytes(b"file")
        with self.assertRaisesRegex(VerificationError, "not a directory"):
            restore.dispatch_restore(self.context, **self.plan_kwargs(to_dir=str(file_target)))
        # Empty or absent paths that overlap protected roots still refuse.
        for protected in (str(self.root / "server/nested-target"),
                          str(self.root / "var/instance-control/inner"),
                          str(self.root / "backups/duplicacy")):
            with self.subTest(protected=protected), self.assertRaisesRegex(VerificationError, "overlaps"):
                restore.dispatch_restore(self.context, **self.plan_kwargs(to_dir=protected))
        # A fresh non-overlapping directory passes planning and extraction setup.
        clean = self.root / "extract-here"
        with patch.object(restore, "_plan", return_value=self.fake_plan()), \
                patch.object(restore, "_duplicacy_stage") as stage, \
                patch.object(restore, "_validate_staging", return_value="world"):
            result = restore.dispatch_restore(self.context, **self.plan_kwargs(to_dir=str(clean)))
        self.assertEqual(0, result["code"])
        stage.assert_called_once()

    def test_dry_run_holds_no_lease_and_writes_nothing(self):
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch.object(restore, "_plan", return_value=self.fake_plan()), \
                patch.object(restore.Lease, "acquire", side_effect=AssertionError("dry run took a lease")):
            result = restore.dispatch_restore(self.context, **self.plan_kwargs(dry_run=True))
        self.assertEqual(0, result["code"])
        self.assertEqual("dry_run", result["mode"])
        self.assertIsNone(result["stash_path"])
        after = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_revision_resolution_uses_latest_or_rejects_unknown(self):
        with patch.object(restore, "list_storage_revisions", return_value=[2, 5, 9]), \
                patch.object(restore, "verify_storage", return_value={"chunks_verified": False}), \
                patch.object(restore, "resolve_duplicacy_binary", return_value="duplicacy"), \
                patch.object(restore, "_password_env", return_value={}):
            result = restore.dispatch_restore(self.context, **self.plan_kwargs(dry_run=True))
            self.assertEqual(9, result["revision"])
            picked = restore.dispatch_restore(self.context, **self.plan_kwargs(dry_run=True, revision=5))
            self.assertEqual(5, picked["revision"])
            with self.assertRaisesRegex(restore.RestoreFailure, "no revision 4"):
                restore.dispatch_restore(self.context, **self.plan_kwargs(dry_run=True, revision=4))
        with patch.object(restore, "list_storage_revisions", return_value=[]), \
                patch.object(restore, "resolve_duplicacy_binary", return_value="duplicacy"), \
                patch.object(restore, "_password_env", return_value={}), \
                self.assertRaisesRegex(restore.RestoreFailure, "holds no snapshots"):
            restore.dispatch_restore(self.context, **self.plan_kwargs(dry_run=True))

    # ---- staging validation ---------------------------------------------

    def test_staging_validation_rejects_dirty_duplicacy_and_bad_level_dat(self):
        with scratch.directory("staging-") as work:
            staging = work / "staging"
            staging.mkdir()
            (staging / ".duplicacy").mkdir()
            with self.assertRaisesRegex(restore.RestoreFailure, ".duplicacy"):
                restore._validate_staging(staging)
            shutil.rmtree(staging / ".duplicacy")
            (staging / "world").mkdir()
            (staging / "world/level.dat").write_bytes(b"plain text, not gzip")
            with self.assertRaisesRegex(restore.RestoreFailure, "gzip"):
                restore._validate_staging(staging)
            (staging / "world/level.dat").write_bytes(gzip.compress(b"level bytes"))
            self.assertEqual("world", restore._validate_staging(staging))
            # A second native save violates per-world per-instance even in history.
            (staging / "other").mkdir()
            (staging / "other/level.dat").write_bytes(gzip.compress(b"other"))
            with self.assertRaisesRegex(restore.RestoreFailure, "single-world invariant"):
                restore._validate_staging(staging)

    def test_staging_validation_reads_declared_level_name(self):
        with scratch.directory("staging-name-") as work:
            staging = work / "staging"
            (staging / "My Save").mkdir(parents=True)
            (staging / "My Save/level.dat").write_bytes(gzip.compress(b"level bytes"))
            (staging / "server.properties").write_bytes(b"level-name=My Save\n")
            self.assertEqual("My Save", restore._validate_staging(staging))
            # Missing marker in the declared save refuses.
            (staging / "My Save/level.dat").unlink()
            with self.assertRaisesRegex(restore.RestoreFailure, "missing level.dat"):
                restore._validate_staging(staging)
            # An empty marker is not a valid gzip stream and refuses.
            (staging / "My Save/level.dat").write_bytes(b"")
            with self.assertRaisesRegex(restore.RestoreFailure, "gzip|empty"):
                restore._validate_staging(staging)

    def test_staging_level_name_follows_shared_properties_parser(self):
        """Latin-1, escapes, continuations and last-definition match the shared parser."""
        from select_resource_pack import parse_properties

        with scratch.directory("staging-parse-") as work:
            staging = work / "staging"

            def fresh_staging():
                if staging.exists():
                    shutil.rmtree(staging)
                staging.mkdir()

            def add_save(name):
                save = staging / name
                save.mkdir(parents=True, exist_ok=True)
                (save / "level.dat").write_bytes(gzip.compress(b"level bytes"))

            # Latin-1 native bytes: the shared parser falls back to iso-8859-1.
            fresh_staging()
            add_save("wörld")
            (staging / "server.properties").write_bytes("level-name=wörld\n".encode("iso-8859-1"))
            self.assertEqual("wörld", restore._validate_staging(staging))
            # Escaped/continued level-name decodes to one native name with spaces.
            fresh_staging()
            add_save("My World")
            (staging / "server.properties").write_bytes(b"level-name=My \\\n  World\n")
            self.assertEqual("My World", restore._validate_staging(staging))
            # The native last-value rule: a repeated level-name wins on the last line.
            fresh_staging()
            add_save("second")
            (staging / "server.properties").write_bytes(
                b"level-name=first\nmotd=hello\nlevel-name=second\n")
            self.assertEqual("second", restore._validate_staging(staging))
            # Escaped sequences decode through the shared unescaper.
            fresh_staging()
            add_save("v=1")
            (staging / "server.properties").write_bytes(b"level-name=\\u0076\\u003d1\n")
            self.assertEqual("v=1", restore._validate_staging(staging))
            # The shared parser itself agrees with the last-definition rule above.
            self.assertEqual("second", parse_properties(
                b"level-name=first\nlevel-name=second\n").get("level-name"))
            # Path-like and reserved names refuse through the shared native rules.
            for name, payload in (("escape", b"level-name=../escape\n"),
                                  ("reserved", b"level-name=plugins\n")):
                with self.subTest(name=name):
                    fresh_staging()
                    (staging / "server.properties").write_bytes(payload)
                    with self.assertRaisesRegex(
                            (restore.RestoreFailure, VerificationError), "non-reserved|native save"):
                        restore._validate_staging(staging)

    def test_staging_gate_2_accepts_posix_directory_links_and_rejects_symlinks(self):
        """Directories never take the file hard-link rule; links refuse outright."""
        with scratch.directory("staging-links-") as work:
            staging = work / "staging"
            (staging / "world/region").mkdir(parents=True)
            (staging / "world/level.dat").write_bytes(gzip.compress(b"level bytes"))
            (staging / "server.properties").write_bytes(b"level-name=world\n")
            if os.name != "nt":
                # Ordinary POSIX directories report st_nlink >= 2; gate 2 passes.
                self.assertGreaterEqual((staging / "world").stat().st_nlink, 2)
            self.assertEqual("world", restore._validate_staging(staging))
            # A symlinked entry is refused through the shared path contract.
            outside = work / "outside"
            outside.mkdir()
            (outside / "level.dat").write_bytes(gzip.compress(b"sneaky"))
            link = staging / "sneaky-save"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("OS does not permit symlink creation")
            with self.assertRaisesRegex(restore.RestoreFailure, "unsafe"):
                restore._validate_staging(staging, strip_excluded=True)

    def test_staging_rejects_windows_junction(self):
        if os.name != "nt":
            self.skipTest("NTFS junctions are Windows-specific")
        import _winapi

        with scratch.directory("staging-junction-") as work:
            staging = work / "staging"
            (staging / "world").mkdir(parents=True)
            (staging / "world/level.dat").write_bytes(gzip.compress(b"level bytes"))
            (staging / "server.properties").write_bytes(b"level-name=world\n")
            target = work / "outside-target"
            target.mkdir()
            (target / "level.dat").write_bytes(gzip.compress(b"sneaky"))
            junction = staging / "junction-save"
            _winapi.CreateJunction(str(target), str(junction))
            with self.assertRaisesRegex(restore.RestoreFailure, "unsafe"):
                restore._validate_staging(staging, strip_excluded=True)

    def test_staging_gate_2_uses_lstat_hardlink_rule_for_files_only(self):
        """A fabricated st_nlink >= 2 directory passes; a shared regular file refuses."""
        with scratch.directory("staging-nlink-") as work:
            staging = work / "staging"
            (staging / "world").mkdir(parents=True)
            (staging / "world/level.dat").write_bytes(gzip.compress(b"level bytes"))
            (staging / "server.properties").write_bytes(b"level-name=world\n")
            real_lstat = Path.lstat

            class FabricatedDirectoryLinks:
                """Simulate a POSIX directory stat reporting st_nlink >= 2."""

                def __init__(self, inner, nlink):
                    self._inner = inner
                    self._nlink = nlink

                def __getattr__(self, name):
                    if name == "st_nlink":
                        return self._nlink
                    return getattr(self._inner, name)

            def posix_like_lstat(path, **kwargs):
                metadata = real_lstat(path, **kwargs)
                if stat.S_ISDIR(metadata.st_mode):
                    return FabricatedDirectoryLinks(metadata, 2)
                return metadata

            with patch.object(Path, "lstat", posix_like_lstat):
                # The directory hard-link rule no longer applies: gate 2 passes.
                self.assertEqual("world", restore._validate_staging(staging))
            # A hard-linked regular file refuses on both platforms.
            os.link(staging / "world/level.dat", work / "shared-level.dat")
            with self.assertRaisesRegex(restore.RestoreFailure, "regular unshared"):
                restore._validate_staging(staging)

    # ---- swap and rollback -----------------------------------------------

    def prepared_instance(self):
        """Instance directory with runtime state plus plugin JARs and data."""
        data = self.context.data_dir
        (data / "paper-server.jar").write_bytes(b"runtime jar")
        (data / ".instance-control").mkdir(exist_ok=True)
        (data / ".instance-control/lease.lock").write_bytes(b"")
        (data / "logs").mkdir(exist_ok=True)
        (data / "logs/latest.log").write_bytes(b"log")
        (data / "cache").mkdir(exist_ok=True)
        (data / "cache/mojang.bin").write_bytes(b"cache")
        (data / "plugins/GriefPrevention").mkdir(parents=True, exist_ok=True)
        (data / "plugins/GriefPrevention.jar").write_bytes(b"plugin jar")
        (data / "plugins/GriefPrevention/Config.yml").write_bytes(b"plugin data")
        (data / "world/level.dat").write_bytes(gzip.compress(b"old level"))
        (data / "world/old.dat").write_bytes(b"old state")
        (data / "server.properties").write_bytes(b"level-name=world\n")
        return data

    def staging_copy(self, work, data):
        staging = work / "staging"
        shutil.copytree(data, staging,
                        ignore=shutil.ignore_patterns(".instance-control", "logs", "cache"))
        (staging / "world/level.dat").write_bytes(gzip.compress(b"restored level"))
        (staging / "world/new.dat").write_bytes(b"restored state")
        (staging / "plugins/GriefPrevention/Database.db").write_bytes(b"restored plugin data")
        (staging / "plugins/GriefPrevention.jar").write_bytes(b"staged jar (ignored)")
        return staging

    def test_swap_preserves_runtime_and_plugin_jars_moves_state(self):
        with scratch.directory("swap-") as work:
            data = self.prepared_instance()
            staging = self.staging_copy(work, data)
            stash = work / "stash"
            restored, preserved = restore._swap_into_place(data, staging, stash)
            self.assertIn("world", restored)
            self.assertIn("server.properties", restored)
            # Runtime entries and plugin JARs stayed exactly in place.
            self.assertEqual(b"runtime jar", (data / "paper-server.jar").read_bytes())
            self.assertEqual(b"plugin jar", (data / "plugins/GriefPrevention.jar").read_bytes())
            self.assertTrue((data / ".instance-control/lease.lock").exists())
            self.assertIn("plugins/GriefPrevention.jar", preserved)
            self.assertIn("logs", preserved)
            # Restored state arrived from staging (level.dat stays a gzip stream).
            self.assertEqual(b"restored level",
                             gzip.decompress((data / "world/level.dat").read_bytes()))
            self.assertEqual(b"restored state", (data / "world/new.dat").read_bytes())
            self.assertEqual(b"restored plugin data",
                             (data / "plugins/GriefPrevention/Database.db").read_bytes())
            # Pre-swap state is preserved inside the stash.
            self.assertEqual(b"old state", (stash / "world/old.dat").read_bytes())
            self.assertEqual(b"plugin data", (stash / "plugins/GriefPrevention/Config.yml").read_bytes())

    def test_swap_rollback_restores_previous_state_and_reports_stash(self):
        with scratch.directory("rollback-") as work:
            data = self.prepared_instance()
            staging = self.staging_copy(work, data)
            stash = work / "stash"
            real_replace = os.replace
            def failing_replace(source, destination):
                # Fail only the Phase B move that would bring the staged world
                # in; stash-ward moves and the rollback moves must all pass.
                if str(source).startswith(str(staging)) and destination.name == "world":
                    raise OSError("simulated swap failure")
                return real_replace(source, destination)
            with patch.object(restore.os, "replace", side_effect=failing_replace), \
                    self.assertRaisesRegex(restore.RestoreFailure, "stash") as caught:
                restore._swap_into_place(data, staging, stash)
            self.assertIn(str(stash), str(caught.exception))
            # The original state is back in place after rollback.
            self.assertEqual(b"old state", (data / "world/old.dat").read_bytes())
            self.assertEqual(b"old level",
                             gzip.decompress((data / "world/level.dat").read_bytes()))
            self.assertEqual(b"plugin data",
                             (data / "plugins/GriefPrevention/Config.yml").read_bytes())
            self.assertEqual(b"runtime jar", (data / "paper-server.jar").read_bytes())

    def test_in_place_requires_both_leases_and_reports_lease_busy(self):
        data = self.context.data_dir
        with Lease(root_lease_path(data)), self.assertRaises(LeaseBusy), \
                patch.object(restore, "_plan", return_value=self.fake_plan()):
            restore.dispatch_restore(self.context, **self.plan_kwargs())

    def test_in_place_success_cleans_staging_and_keeps_stash(self):
        """design.md §7.4.3: staging cleanup runs in finally on success too."""
        with scratch.directory("in-place-ok-"):
            data = self.prepared_instance()
            (data / "server.properties").write_bytes(b"level-name=world\n")
            parent = data.parent
            staged = {"staging": None, "stash": None}

            def fake_stage(binary, staging_dir, pref_root, storage, instance_id, revision,
                           encrypted, zstd, environment):
                staged["staging"] = staging_dir
                shutil.copytree(data, staging_dir,
                                ignore=shutil.ignore_patterns(".instance-control", "logs",
                                                              "cache", ".duplicacy"),
                                dirs_exist_ok=True)
                (staging_dir / "world/level.dat").write_bytes(gzip.compress(b"restored"))
                # A dirty historical snapshot: gate 1 strips both excluded names.
                (staging_dir / ".duplicacy").mkdir()
                (staging_dir / ".duplicacy/cache").write_bytes(b"dirty")
                (staging_dir / ".instance-control").mkdir()
                (staging_dir / ".instance-control/lease.lock").write_bytes(b"stale")

            def fake_swap(data_dir, staging_dir, stash_dir):
                staged["stash"] = stash_dir
                stash_dir.mkdir(parents=True, exist_ok=True)
                staging_dir.rename(stash_dir / "captured")  # keep a handle on names
                return ["world"], ["logs"]

            with patch.object(restore, "_plan", return_value=self.fake_plan()), \
                    patch.object(restore, "_duplicacy_stage", side_effect=fake_stage), \
                    patch.object(restore, "_swap_into_place", side_effect=fake_swap):
                result = restore.dispatch_restore(self.context, **self.plan_kwargs())
            self.assertEqual(0, result["code"])
            self.assertEqual(str(staged["stash"]), result["stash_path"])
            # Staging was removed in the finally block on the success path...
            self.assertIsNone(
                next((entry for entry in parent.iterdir()
                      if entry.name.startswith(restore.RESTORE_STAGING_PREFIX)), None))
            # ...and the stash path reported by the result survives.
            self.assertTrue((Path(result["stash_path"]) / "captured").exists())

    def test_in_place_failure_cleans_staging_and_keeps_stash(self):
        with scratch.directory("in-place-fail-"):
            data = self.prepared_instance()
            (data / "server.properties").write_bytes(b"level-name=world\n")
            parent = data.parent

            def failing_swap(data_dir, staging_dir, stash_dir):
                # Mirrors the real swap: the stash directory exists once Phase A ran.
                stash_dir.mkdir(parents=True, exist_ok=True)
                raise restore.RestoreFailure("simulated swap failure")

            def make_staging(binary, staging_dir, *rest):
                staging_dir.mkdir(parents=True, exist_ok=True)

            with patch.object(restore, "_plan", return_value=self.fake_plan()), \
                    patch.object(restore, "_duplicacy_stage", side_effect=make_staging), \
                    patch.object(restore, "_swap_into_place", side_effect=failing_swap), \
                    self.assertRaisesRegex(restore.RestoreFailure, "simulated swap failure"):
                restore.dispatch_restore(self.context, **self.plan_kwargs())
            self.assertIsNone(
                next((entry for entry in parent.iterdir()
                      if entry.name.startswith(restore.RESTORE_STAGING_PREFIX)), None))
            self.assertTrue(any(parent.glob(f"{restore.RESTORE_STASH_PREFIX}*")))

    def test_extract_mode_leaves_instance_untouched_and_target_has_no_duplicacy(self):
        data = self.context.data_dir
        before = {str(p.relative_to(data)): p.read_bytes() for p in data.rglob("*") if p.is_file()}
        target = self.root / "extracted"
        target.mkdir()
        with patch.object(restore, "_plan", return_value=self.fake_plan()), \
                patch.object(restore, "_duplicacy_stage") as stage:
            def fake_stage(binary, staging_dir, pref_root, storage, instance_id, revision,
                           encrypted, zstd, environment):
                (staging_dir / "world").mkdir()
                (staging_dir / "world/level.dat").write_bytes(gzip.compress(b"extracted"))
                (staging_dir / "server.properties").write_bytes(b"level-name=world\n")
                # A dirty historical snapshot; the validator strips it.
                (staging_dir / ".duplicacy").mkdir()
                (staging_dir / ".duplicacy/cache").write_bytes(b"dirty")
                (staging_dir / "paper-server.jar").write_bytes(b"staged runtime")
            stage.side_effect = fake_stage
            result = restore.dispatch_restore(self.context, **self.plan_kwargs(to_dir=str(target)))
        self.assertEqual(0, result["code"])
        self.assertEqual("extract", result["mode"])
        self.assertEqual("world", result["level_name"])
        self.assertEqual(b"extracted", gzip.decompress((target / "world/level.dat").read_bytes()))
        self.assertFalse((target / ".duplicacy").exists())
        self.assertFalse((target / "paper-server.jar").exists())
        after = {str(p.relative_to(data)): p.read_bytes() for p in data.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


@unittest.skipUnless(shutil.which("duplicacy"), "duplicacy CLI not installed")
class LiveDuplicacyRestoreTests(unittest.TestCase):
    """Real duplicacy round trip: backup -> verify -> restore --to -> compare bytes."""

    def setUp(self):
        self.root = self.enterContext(scratch.directory("live-restore-"))
        fixture(self.root, render_native=False)
        selected = contexts.load_deployment(self.root).select(for_start=False)
        for _, _, destination, payload in fixture_plan(selected):
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        self.context = contexts.load_deployment(self.root).select()
        data = self.context.data_dir
        (data / "world/level.dat").write_bytes(gzip.compress(b"live level bytes"))
        (data / "world/extra.dat").write_bytes(b"live extra")
        (data / "plugins/GriefPrevention").mkdir(parents=True, exist_ok=True)
        (data / "plugins/GriefPrevention.jar").write_bytes(b"live plugin jar")
        (data / "plugins/GriefPrevention/Data.db").write_bytes(b"live plugin data")

    def test_end_to_end_backup_then_extract_restore_matches_bytes(self):
        from instance_backup import create_snapshot, verify_storage
        result = create_snapshot(self.context, operation="manual")
        self.assertTrue(result.success, result.failures)
        revision = result.revision
        verification = verify_storage(str(self.root / "backups/duplicacy"),
                                      self.context.instance_id, revision=revision, chunks=True)
        self.assertTrue(verification["verified"])
        target = self.root / "restored-copy"
        result = restore.dispatch_restore(self.context, revision=revision, target_index=0, to_dir=str(target), dry_run=False, chunks=True)
        self.assertEqual(0, result["code"], result)
        self.assertEqual("extract", result["mode"])
        original = self.context.data_dir
        for relative in ("world/level.dat", "world/extra.dat", "server.properties"):
            self.assertEqual((original / relative).read_bytes(),
                             (target / relative).read_bytes(), relative)
        self.assertFalse((target / ".duplicacy").exists())


if __name__ == "__main__":
    unittest.main()
