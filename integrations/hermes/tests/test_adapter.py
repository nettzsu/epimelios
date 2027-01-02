import json
import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from epimelios import executor
from epimelios import kanban as plugin


class Adapter(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch(
                "epimelios.server.request",
                side_effect=AssertionError("Unexpected CLI call"),
            )
        )
        root = Path(self.enterContext(TemporaryDirectory()))
        self.shared = root / "shared"
        self.shared.mkdir()
        self.enterContext(
            patch.dict(
                os.environ,
                HERDR_KANBAN_DIR=str(self.shared),
                EPIMELIOS_KANBAN_MODE="bridge",
                HERDR_AGENT_UID=str(os.getuid()),
            )
        )
        self.claim = Mock(task_id="t_abc", run_id=7, workspace=str(root))
        self.claim.task.assignee = "antigravity"
        self.claim.prepare.return_value = root
        self.claim.assignment.return_value = "Inspect docs\n\nReport broken links.\n"
        self.claim.heartbeat.return_value = True

    def test_db_failure_while_blocking_is_logged(self):
        self.claim.block.side_effect = sqlite3.OperationalError("busy")
        with (
            patch.object(executor, "execute", side_effect=TimeoutError()),
            self.assertLogs(plugin.log, "ERROR"),
        ):
            plugin.run(self.claim)
        self.claim.block.assert_called_once()

    def test_rejected_review_keeps_attempt(self):
        folder = self.shared / "task-t_abc"
        folder.mkdir()
        self.claim.request_review.return_value = False
        with (
            patch.object(
                executor,
                "execute",
                return_value=executor.Result("agy-123456abcdef", 1, b"Report"),
            ),
            self.assertLogs(plugin.log, "WARNING"),
        ):
            plugin.run(self.claim)
        self.assertTrue(folder.is_dir())
        self.claim.block.assert_called_once()

    def test_direct_mode_is_explicit(self):
        with (
            patch.dict(os.environ, EPIMELIOS_KANBAN_MODE="direct"),
            patch.object(executor, "execute", side_effect=TimeoutError()) as launch,
        ):
            plugin.run(self.claim)
        self.assertEqual(launch.call_args.kwargs["mode"], "direct")

    def test_shared_direct_mode(self):
        del os.environ["EPIMELIOS_KANBAN_MODE"]
        with (
            patch.dict(os.environ, EPIMELIOS_MODE="direct"),
            patch.object(executor, "execute", side_effect=TimeoutError()) as launch,
        ):
            plugin.run(self.claim)
        self.assertEqual(launch.call_args.kwargs["mode"], "direct")

    def test_expired_claim_does_not_launch(self):
        self.claim.heartbeat.return_value = False
        with patch.object(executor, "_bridge") as bridge:
            plugin.run(self.claim)
        bridge.assert_not_called()
        self.claim.block.assert_not_called()

    def test_review_handoff(self):
        def execute(assignment, *, directory, agent_uid, progress, mode, agent):
            self.assertEqual(agent, "antigravity")
            self.assertEqual(mode, "bridge")
            self.assertEqual(assignment, "Inspect docs\n\nReport broken links.\n")
            self.assertEqual(agent_uid, os.getuid())
            directory.mkdir()
            progress("agy-123456abcdef", "working")
            return executor.Result(
                "agy-123456abcdef", 4, b"# Findings\nNo broken links."
            )

        with patch.object(executor, "execute", side_effect=execute):
            plugin.run(self.claim)
        self.claim.heartbeat.assert_called_with("agy-123456abcdef: working")
        self.claim.request_review.assert_called_once()
        review = self.claim.request_review.call_args.kwargs
        self.assertNotIn("reviewer", review)
        self.assertEqual(review["metadata"]["turn"], 4)
        self.assertEqual(
            Path(review["metadata"]["artifacts"][0]).read_text(),
            "# Findings\nNo broken links.",
        )
        self.assertFalse(list(self.shared.iterdir()))

    def test_manual_pause_heartbeats_until_claim_lost(self):
        status = json.dumps(
            {"manual": True, "state": "live", "status": None, "turn": 0}
        )
        self.claim.heartbeat.side_effect = [True, True, False]
        with (
            patch.object(
                executor, "_bridge", side_effect=["agy-123456abcdef", status, status]
            ) as bridge,
            patch("time.sleep"),
            self.assertLogs(plugin.log, "WARNING"),
        ):
            plugin.run(self.claim)
        self.claim.heartbeat.assert_called_with("agy-123456abcdef: manual")
        self.assertEqual(bridge.call_count, 3)
        self.claim.block.assert_not_called()
        self.claim.request_review.assert_not_called()

    def test_unverified_delivery_preserves_exchange(self):
        folder = self.shared / "task-t_abc"
        folder.mkdir()
        self.claim.verified.return_value = False
        with (
            patch.object(
                executor,
                "execute",
                return_value=executor.Result("agy-123456abcdef", 1, b"Checked."),
            ),
            self.assertLogs(plugin.log, "ERROR"),
        ):
            self.assertFalse(plugin.run(self.claim))
        self.assertTrue(folder.is_dir())
        self.claim.block.assert_not_called()

    def test_existing_attempt_is_not_replayed(self):
        (self.shared / "task-t_abc").mkdir()
        with patch.object(executor, "_bridge") as bridge:
            plugin.run(self.claim)
        bridge.assert_not_called()
        self.claim.block.assert_called_once()
        self.assertIn("previous attempt", self.claim.block.call_args.args[0])

    def test_lost_ownership_does_not_send_or_block(self):
        self.claim.heartbeat.side_effect = [True, False]
        ready = json.dumps(
            {
                "manual": False,
                "state": "live",
                "turn": 0,
                "status": {"app": "antigravity", "state": "idle"},
            }
        )
        with (
            patch.object(
                executor, "_bridge", side_effect=["agy-123456abcdef", ready]
            ) as bridge,
            self.assertLogs(plugin.log, "WARNING"),
        ):
            plugin.run(self.claim)
        self.assertEqual(bridge.call_count, 2)
        self.claim.block.assert_not_called()
        self.claim.request_review.assert_not_called()


class Defaults(unittest.TestCase):
    def test_direct_exchange(self):
        from epimelios.kanban.runner import check_settings

        with (
            TemporaryDirectory() as project,
            patch.dict(
                os.environ,
                {"EPIMELIOS_MODE": "direct", "EPIMELIOS_CWD": project},
                clear=True,
            ),
            patch.object(executor.config, "DEFAULT_CONFIG", Path(project) / "missing"),
        ):
            path = Path(project) / ".epimelios-reviews"
            check_settings()
            self.assertFalse(path.exists())
            check_settings(create=True)
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
            self.assertEqual(plugin.agent_uid(), os.getuid())
            path.chmod(0o755)
            with self.assertRaises(ValueError):
                check_settings()
            path.rmdir()
            path.symlink_to(project)
            with self.assertRaises(ValueError):
                check_settings(create=True)

    def test_bridge_uses_existing_exchange_in_project(self):
        with (
            TemporaryDirectory() as project,
            patch.dict(
                os.environ,
                {"EPIMELIOS_MODE": "bridge", "EPIMELIOS_CWD": project, "HOME": project},
                clear=True,
            ),
        ):
            path = Path(project) / ".epimelios-reviews"
            with self.assertRaises(ValueError):
                plugin.exchange(create=True)
            path.mkdir()
            self.assertEqual(plugin.exchange(), path)
            path.rmdir()
            path.symlink_to(project)
            with self.assertRaises(ValueError):
                plugin.exchange()

    def test_bridge_never_defaults_to_worker(self):
        from epimelios.kanban.runner import check_settings

        with (
            TemporaryDirectory() as project,
            patch.dict(
                os.environ,
                {"HERDR_KANBAN_DIR": project, "EPIMELIOS_MODE": "bridge"},
                clear=True,
            ),
            patch.object(executor.config, "DEFAULT_CONFIG", Path(project) / "missing"),
        ):
            with self.assertRaisesRegex(ValueError, "HERDR_AGENT_UID"):
                check_settings()
            os.environ["EPIMELIOS_UID"] = "1234"
            check_settings()
            self.assertEqual(plugin.agent_uid(), 1234)
