"""Transactional switching checks use real helper children, never Minecraft."""

import threading
import time
import unittest
from unittest.mock import patch

from tests import test_instance_lifecycle as fixtures
from instance_process import Lease, LeaseBusy, alive, root_lease_path


class SwitchTests(unittest.TestCase):
    setUp = fixtures.LifecycleTests.setUp
    cleanup_owner = fixtures.LifecycleTests.cleanup_owner
    start = fixtures.LifecycleTests.start
    def test_switch_orders_exit_snapshot_target_and_rejects_old_console(self):
        outgoing = self.start()
        generation = self.owner.prepared.generation
        result = self.owner.execute("switch", "b")
        self.assertEqual(0, result["code"], result)
        self.assertFalse(alive(outgoing))
        self.assertTrue(alive(self.owner.child.identity))
        self.assertEqual("b", self.owner.prepared.context.instance_id)
        self.assertLess(self.services.events.index(("snapshot", "a")), self.services.events.index(("launch", "b")))
        self.assertFalse(self.owner.console("say stale", generation))
        with Lease(root_lease_path(self.deployment.instances["a"].data_dir)):
            pass

    def test_target_preflight_failure_keeps_original_alive(self):
        outgoing = self.start()
        self.services.preflight_failure = "b"
        result = self.owner.execute("switch", "b")
        self.assertEqual(2, result["code"])
        self.assertTrue(alive(outgoing))
        self.assertEqual("RUNNING", self.owner.phase)
        self.assertNotIn(("snapshot", "a"), self.services.events)

    def test_unsafe_outgoing_snapshot_refuses_before_original_stop(self):
        outgoing = self.start()
        self.services.snapshot_preflight_failure = True
        result = self.owner.execute("switch", "b")
        self.assertEqual(2, result["code"], result)
        self.assertEqual("RUNNING", self.owner.phase)
        self.assertTrue(alive(outgoing))
        self.assertNotIn(("snapshot", "a"), self.services.events)

    def test_foreign_listener_during_target_preflight_keeps_original_alive(self):
        import socket
        from instance_context import Endpoint, EntryContract
        from instance_readiness import assert_endpoints_available
        outgoing = self.start()
        original_prepare = self.services.prepare
        with socket.socket() as foreign:
            foreign.bind(("127.0.0.1", 0))
            foreign.listen()
            endpoint = Endpoint("127.0.0.1", foreign.getsockname()[1])

            def prepare(deployment, instance, world, owned=None):
                prepared = original_prepare(deployment, instance, world, owned)
                prepared.context.entry = EntryContract(endpoint, endpoint, endpoint, "example.com:19132")
                assert_endpoints_available(prepared.context, owned)
                return prepared

            with patch.object(self.services, "prepare", side_effect=prepare):
                result = self.owner.execute("switch", "b")
        self.assertEqual(2, result["code"], result)
        self.assertEqual("RUNNING", self.owner.phase)
        self.assertTrue(alive(outgoing))
        self.assertNotIn(("snapshot", "a"), self.services.events)

    def test_busy_target_refuses_before_original_stop(self):
        outgoing = self.start()
        with Lease(root_lease_path(self.deployment.instances["b"].data_dir)):
            result = self.owner.execute("switch", "b")
        self.assertEqual(3, result["code"])
        self.assertTrue(alive(outgoing))

    def test_required_snapshot_failure_leaves_stopped(self):
        outgoing = self.start()
        self.services.snapshot_failure = True
        result = self.owner.execute("switch", "b")
        self.assertEqual(1, result["code"])
        self.assertEqual("BACKUP_FAILED", self.owner.phase)
        self.assertFalse(alive(outgoing))
        self.assertIsNone(self.owner.child)
        self.assertNotIn(("launch", "b"), self.services.events)

    def test_target_failure_recovers_once_and_reports_failure(self):
        outgoing = self.start()
        old_generation = self.owner.prepared.generation
        self.services.fail_starts.add("b")
        result = self.owner.execute("switch", "b")
        self.assertEqual(1, result["code"], result)
        self.assertEqual("SWITCH_FAILED_RECOVERED", self.owner.phase)
        self.assertFalse(alive(outgoing))
        self.assertTrue(alive(self.owner.child.identity))
        self.assertNotEqual(old_generation, self.owner.prepared.generation)
        self.assertEqual(2, self.services.events.count(("launch", "a")))
        self.assertEqual(1, self.services.events.count(("launch", "b")))
        self.assertFalse(self.owner.finished.is_set())

    def test_failed_recovery_never_retries(self):
        self.start()
        self.services.fail_starts.update(("a", "b"))
        result = self.owner.execute("switch", "b")
        self.assertEqual(1, result["code"])
        self.assertEqual("FAILED", self.owner.phase)
        self.assertTrue(self.owner.finished.is_set())
        self.assertEqual(2, self.services.events.count(("launch", "a")))

    def test_recovery_drift_refuses_restart(self):
        self.start()
        self.services.fail_starts.add("b")
        self.services.drift.add("a")
        result = self.owner.execute("switch", "b")
        self.assertEqual(1, result["code"])
        self.assertEqual("FAILED", self.owner.phase)
        self.assertEqual(1, self.services.events.count(("launch", "a")))

    def test_same_selection_unchanged_and_same_instance_new_save_switches(self):
        outgoing = self.start()
        self.assertEqual("unchanged", self.owner.execute("switch", "a")["message"])
        self.assertTrue(alive(outgoing))
        result = self.owner.execute("switch", "a", "another")
        self.assertEqual(0, result["code"], result)
        self.assertFalse(alive(outgoing))
        self.assertEqual("another", self.owner.prepared.context.world)

    def test_concurrent_mutation_busy_while_both_roots_reserved(self):
        self.start()
        event = threading.Event()
        self.services.block_snapshot = event
        outcome = []
        thread = threading.Thread(target=lambda: outcome.append(self.owner.execute("switch", "b")))
        thread.start()
        try:
            deadline = time.monotonic() + 8
            while self.owner.phase != "SNAPSHOTTING" and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual("SNAPSHOTTING", self.owner.phase)
            self.assertEqual(3, self.owner.execute("stop")["code"])
            for context in self.deployment.instances.values():
                with self.assertRaises(LeaseBusy):
                    Lease(root_lease_path(context.data_dir)).acquire()
        finally:
            event.set()
            thread.join(8)
        self.assertEqual(0, outcome[0]["code"])


if __name__ == "__main__":
    unittest.main()
