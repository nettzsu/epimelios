import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from epimelios import executor


def dict_status(state, turn, app="antigravity"):
    return {
        "state": "live",
        "manual": state == "manual",
        "turn": turn,
        "status": None if state == "manual" else {"app": app, "state": state},
    }


class Execution(unittest.TestCase):
    def setUp(self):
        self.shared = Path(self.enterContext(TemporaryDirectory()))
        self.folder = self.shared / "attempt"

    def execute(self, **kwargs):
        kwargs.setdefault("agent", "antigravity")
        return executor.execute(
            "Report broken links.",
            directory=self.folder,
            agent_uid=os.getuid(),
            **kwargs,
        )

    def test_codex_review(self):
        name = "codex-123456abcdef"

        def request(op, *args):
            if op == "start":
                self.assertEqual(args, ("codex",))
                return name
            if op == "status":
                done = (self.folder / "result.md").exists()
                row = dict_status("done" if done else "idle", int(done))
                row["status"]["app"] = "codex"
                return json.dumps(row)
            if op == "send":
                self.assertEqual(args[0], name)
                self.assertIn("read-only file commands", args[1])
                (self.folder / "result.md").write_text("Checked")
            return ""

        with (
            patch.object(executor, "_bridge", side_effect=request),
            patch("time.sleep"),
        ):
            self.assertEqual(self.execute(agent="codex").report, b"Checked")

    def test_wrong_agent_session_is_not_used(self):
        with (
            patch.object(
                executor, "_bridge", return_value="agy-123456abcdef"
            ) as request,
            self.assertRaisesRegex(ValueError, "Invalid session"),
        ):
            self.execute(agent="codex")
        request.assert_called_once_with("start", "codex")

    def test_direct_requires_owner(self):
        with (
            patch.object(executor.config, "is_owner", return_value=False),
            self.assertRaises(PermissionError),
        ):
            self.execute(mode="direct")
        self.assertFalse(self.folder.exists())

    def test_direct_uses_owner_runtime_without_socket(self):
        session = "agy-123456abcdef"
        terminal = {
            "name": session,
            "labels": {"owner": "epimelios"},
            "argv": ["/opt/bin/agy", "--sandbox"],
            "state": "live",
            "turn": 0,
            "status": {"app": "antigravity", "state": "idle"},
        }

        def hc(op, *_):
            if op == "get":
                return json.dumps(terminal)
            if op == "send":
                terminal["turn"] = 1
                terminal["status"]["state"] = "done"
                (self.folder / "result.md").write_text("Review")
            if op == "ls":
                return '{"terminals": []}'
            return ""

        with (
            patch.object(executor.core.antigravity, "new_name", return_value=session),
            patch.object(executor.core, "call", side_effect=hc) as calls,
            patch.object(
                executor.server, "request", side_effect=AssertionError("socket used")
            ),
            patch("time.sleep"),
        ):
            self.assertEqual(self.execute(mode="direct").report, b"Review")
        self.assertEqual(
            [c.args[0] for c in calls.call_args_list],
            ["run", "get", "get", "send", "get", "get", "kill", "rm", "ls"],
        )

    def test_direct_take_and_release_during_turn(self):
        name = "agy-123456abcdef"
        states = []
        terminal = dict_status("idle", 0)
        terminal.update(
            name=name, labels={"owner": "epimelios"}, argv=["/opt/bin/agy", "--sandbox"]
        )

        def hc(op, *args):
            if op == "get":
                return json.dumps(terminal)
            if op == "ls":
                return '{"terminals":[]}'
            return ""

        def takeover(_):
            if states == ["idle"]:
                executor.core.handoff("take", name)
            elif states == ["idle", "manual"]:
                terminal.update(dict_status("done", 1))
                (self.folder / "result.md").write_text("Reviewed")
                executor.core.handoff("release", name)
            else:
                self.fail("Unexpected poll")

        with (
            patch.object(executor.core.antigravity, "new_name", return_value=name),
            patch.object(executor.core, "call", side_effect=hc) as calls,
            patch("subprocess.Popen") as attach,
            patch("time.sleep", side_effect=takeover),
            patch.object(
                executor.server,
                "request",
                side_effect=AssertionError("unexpected bridge"),
            ),
        ):
            attach.return_value.wait.return_value = 0
            result = self.execute(
                mode="direct", progress=lambda _, state: states.append(state)
            )
        self.assertEqual(states, ["idle", "manual", "done"])
        self.assertEqual(result.report, b"Reviewed")
        self.assertEqual([x.args[0] for x in calls.call_args_list].count("send"), 1)
        attach.assert_called_once()

    def test_persistent_block_waits_for_intervention(self):
        clock = [0]

        def tick(_):
            clock[0] += 30

        with (
            patch("time.sleep", side_effect=tick),
            patch("time.monotonic", side_effect=lambda: clock[0]),
            patch.object(
                executor,
                "_bridge",
                side_effect=["agy-123456abcdef"]
                + [json.dumps(dict_status("blocked", 0))] * 5,
            ),
            self.assertRaisesRegex(RuntimeError, "Agent blocked"),
        ):
            self.execute()
        self.assertEqual(clock[0], 120)

    def test_invalid_mode_has_no_side_effects(self):
        with (
            patch.object(
                executor.server,
                "request",
                side_effect=AssertionError("unexpected request"),
            ),
            self.assertRaises(ValueError),
        ):
            self.execute(mode="auto")
        self.assertFalse(self.folder.exists())

    def test_socket_failure_never_falls_back_to_direct(self):
        with (
            patch.object(
                executor.server, "request", side_effect=ConnectionRefusedError
            ),
            patch.object(executor.core, "manage") as direct,
            self.assertRaises(ConnectionRefusedError),
        ):
            self.execute()
        direct.assert_not_called()

    def test_submit_once_and_collect_only_a_new_turn(self):
        states = iter(
            [("blocked", 3), ("idle", 3), ("idle", 3), ("done", 3), ("done", 4)]
        )
        sent = []

        def bridge(op, *args):
            if op == "start":
                return "agy-123456abcdef"
            if op == "status":
                state, turn = next(states)
                if turn == 4:
                    run_dir = next(self.shared.iterdir())
                    (run_dir / "result.md").write_text("# Findings\nNo broken links.")
                return json.dumps(
                    {
                        "manual": False,
                        "state": "live",
                        "turn": turn,
                        "status": {"app": "antigravity", "state": state},
                    }
                )
            if op == "send":
                path = next(self.shared.iterdir()) / "task.md"
                self.assertIn(str(path), args[1])
                self.assertIn("Report broken links.", path.read_text())
                sent.append(args)
            return ""

        with (
            patch.object(executor, "_bridge", side_effect=bridge) as calls,
            patch("time.sleep"),
        ):
            result = self.execute()
        self.assertEqual(len(sent), 1)
        self.assertEqual(result.session, "agy-123456abcdef")
        self.assertEqual(result.turn, 4)
        self.assertEqual(result.report, b"# Findings\nNo broken links.")
        calls.assert_any_call("stop", result.session)
        self.assertTrue(self.folder.exists())

    def test_pause_extends_active_deadline(self):
        states = iter(
            [("idle", 2), ("manual", 2), ("manual", 2), ("blocked", 2), ("done", 3)]
        )
        elapsed = [0]
        events = []

        def sleep(seconds):
            elapsed[0] += 200 if events and events[-1] == "manual" else seconds

        def request(op, *args):
            if op == "start":
                return "agy-123456abcdef"
            if op == "status":
                state, turn = next(states)
                if state == "done":
                    (self.folder / "result.md").write_text("Accepted")
                return json.dumps(dict_status(state, turn))
            return ""

        with (
            patch.object(executor, "_bridge", side_effect=request) as calls,
            patch("time.sleep", side_effect=sleep),
            patch("time.monotonic", side_effect=lambda: elapsed[0]),
        ):
            self.assertEqual(
                self.execute(progress=lambda _, state: events.append(state)).turn, 3
            )
        self.assertEqual(events, ["idle", "manual", "manual", "blocked", "done"])
        self.assertEqual([x.args[0] for x in calls.call_args_list].count("send"), 1)

    def test_invalid_turn_never_sends(self):
        for turn in (None, False, -1, "0"):
            with (
                self.subTest(turn=turn),
                patch("time.sleep"),
                patch.object(
                    executor,
                    "_bridge",
                    side_effect=[
                        "agy-123456abcdef",
                        json.dumps(dict_status("idle", turn)),
                        AssertionError("sent"),
                    ],
                ),
                self.assertRaisesRegex(RuntimeError, "turn"),
            ):
                self.execute()
            self.folder = self.folder.with_name(self.folder.name + "x")

    def test_manual_timeout_preserves_session(self):
        clock = [0]

        def tick(_):
            clock[0] += 100

        def bridge(op, *args):
            if op == "start":
                return "agy-123456abcdef"
            self.assertEqual(op, "status")
            return json.dumps(dict_status("manual", 0))

        with (
            patch.object(executor, "_bridge", side_effect=bridge),
            patch("time.sleep", side_effect=tick),
            patch("time.monotonic", side_effect=lambda: clock[0]),
            self.assertRaisesRegex(TimeoutError, "manual"),
        ):
            self.execute()
        self.assertTrue(300 < clock[0] <= 1100)

    def test_failed_marker_open_prevents_launch(self):
        original = Path.open

        def fail(path, *args, **kwargs):
            if path.name == "session":
                raise OSError("disk error")
            return original(path, *args, **kwargs)

        with (
            patch.object(Path, "open", fail),
            patch.object(
                executor, "_bridge", return_value="agy-123456abcdef"
            ) as bridge,
            self.assertRaises(OSError),
        ):
            self.execute()
        bridge.assert_not_called()

    def test_marker_sync_failure_reports_identity(self):
        with (
            patch("os.fsync", side_effect=OSError("disk error")),
            patch.object(
                executor, "_bridge", return_value="agy-123456abcdef"
            ) as bridge,
            self.assertRaisesRegex(RuntimeError, "agy-123456abcdef"),
        ):
            self.execute()
        bridge.assert_called_once_with("start", "antigravity")

    def test_busy_read_retries_but_not_send(self):
        with (
            patch("time.sleep"),
            patch.object(
                executor,
                "_bridge",
                side_effect=[
                    "agy-123456abcdef",
                    BlockingIOError(),
                    json.dumps(dict_status("idle", 0)),
                    BlockingIOError(),
                ],
            ) as bridge,
            self.assertRaises(BlockingIOError),
        ):
            self.execute()
        self.assertEqual(
            [c.args[0] for c in bridge.call_args_list],
            ["start", "status", "status", "send"],
        )

    def test_ambiguous_turn_after_takeover(self):
        replies = [
            "agy-123456abcdef",
            json.dumps(dict_status("idle", 0)),
            "",
            json.dumps(dict_status("manual", 1)),
            json.dumps(dict_status("done", 2)),
        ]
        with (
            patch("time.sleep"),
            patch.object(executor, "_bridge", side_effect=replies),
            self.assertRaisesRegex(RuntimeError, "turn"),
        ):
            self.execute()

    def test_bad_reports(self):
        result = self.shared / "result.md"
        for data in (b"", b" ", b"x" * 65537, b"\xff", b"\x00"):
            result.write_bytes(data)
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                executor.read_report(self.shared, os.getuid())
        result.write_text("valid")
        with self.assertRaises(ValueError):
            executor.read_report(self.shared, os.getuid() + 1)
        result.unlink()
        result.symlink_to(__file__)
        with self.assertRaises(OSError):
            executor.read_report(self.shared, os.getuid())

    def test_interrupted_send_is_not_retried(self):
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
                executor,
                "_bridge",
                side_effect=["agy-123456abcdef", ready, TimeoutError()],
            ) as bridge,
            self.assertRaises(TimeoutError),
        ):
            self.execute()
        self.assertEqual(
            [c.args[0] for c in bridge.call_args_list], ["start", "status", "send"]
        )
        self.assertTrue((self.folder / "session").exists())

    def test_completion_requires_a_new_turn_and_an_agent_specific_state(self):
        for agent, state, turn, valid in (
            ("opencode", "idle", 3, True),
            ("opencode", "done", 3, True),
            ("opencode", "idle", 2, False),
            ("codex", "idle", 3, False),
            ("antigravity", "idle", 3, False),
        ):
            with self.subTest(agent=agent, state=state, turn=turn):
                self._completion(agent, state, turn, valid)

    def _completion(self, agent, state, turn, valid):
        name = executor.core.AGENTS[agent].new_name()
        request = unittest.mock.Mock(
            side_effect=[
                json.dumps(dict_status("idle", 2, agent)),
                "",
                json.dumps(dict_status(state, turn, agent)),
                json.dumps(dict_status(state, turn, agent)),
            ]
        )
        with (
            patch("time.sleep"),
            patch("time.monotonic", side_effect=[0, 1, 2, 301]),
        ):
            args = (name, self.folder / "task.md", None, request, agent)
            if valid:
                self.assertEqual(executor._collect(*args), turn)
            else:
                with self.assertRaisesRegex(TimeoutError, "No new completed turn"):
                    executor._collect(*args)
        self.assertEqual([c.args[0] for c in request.call_args_list].count("send"), 1)
