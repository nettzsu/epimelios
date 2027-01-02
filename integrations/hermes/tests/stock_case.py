import os
from pathlib import Path
from unittest.mock import patch

from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_connect as db
from hermes_cli import kanban_db_dispatch as disp
from hermes_constants import get_hermes_home

from epimelios import cli, executor, kanban
from epimelios.kanban.runner import run_worker

assert get_hermes_home() == Path(os.environ["TMPDIR"]) / ".hermes"
kb.init_db()

current = kb.get_current_board()
assert not kb.board_exists("herdr")
run_worker(watch=False)
assert kb.board_exists("herdr") and kb.get_current_board() == current
kb.create_board("herdr", name="Custom name")
run_worker(watch=False)
assert kb.read_board_metadata("herdr")["name"] == "Custom name"
with (
    db.connect_closing(board="herdr") as c,
    patch.object(executor, "_bridge", return_value=""),
):

    def create(who="antigravity"):
        return kb.create_task(
            c, title="Inspect docs", assignee=who, workspace_kind="scratch"
        )

    other = create("elsewhere")
    tid = create()
    with patch("sys.argv", ["epimelios", "doctor", "--kanban"]):
        cli.main()
    assert kb.get_task(c, tid).status == "ready"
    assert not kb.list_runs(c, tid)

    def execute(assignment, *, directory, progress, **kwargs):
        directory.mkdir()
        (directory / "result.md").write_bytes(b"Checked.")
        name = {
            "antigravity": "agy-123456abcdef",
            "codex": "codex-123456abcdef",
            "opencode": "opencode-123456abcdef",
        }[kwargs["agent"]]
        progress(name, "working")
        return executor.Result(name, 1, b"Checked.")

    with (
        patch.object(executor, "_bridge", side_effect=ConnectionRefusedError),
        patch.object(
            executor, "execute", side_effect=AssertionError("unexpected launch")
        ),
    ):
        try:
            kanban.run_once()
        except kanban.BackendUnavailable:
            pass
        assert kb.get_task(c, tid).status == "ready"
        assert not kb.list_runs(c, tid)
    with patch.object(executor, "execute", side_effect=execute) as launch:

        def forbidden(*args, **kwargs):
            raise AssertionError("stock dispatcher took a reserved card")

        disp.dispatch_once(c, board="herdr", spawn_fn=forbidden)
        assert kanban.run_once()
        assert not kanban.run_once()
        launch.assert_called_once()
        task = kb.get_task(c, tid)
        assert (task.status, task.assignee) == ("review", "antigravity"), task
        handoff = [e for e in kb.list_events(c, tid) if e.kind == "review_requested"]
        assert handoff[0].payload["reviewer"] is None
        disp.dispatch_once(c, board="herdr", spawn_fn=forbidden)
        reviewer = kb.claim_review_task(c, tid)
        assert kb.request_changes(
            c,
            tid,
            reason="Cite the broken link.",
            expected_run_id=reviewer.current_run_id,
        )[0]
        assert kanban.run_once()
        assert "Cite the broken link." in launch.call_args.args[0]
        assert len(kb.list_attachments(c, tid)) == 2
    task = kb.get_task(c, tid)
    assert (task.status, task.assignee) == ("review", "antigravity"), task
    assert (
        kb.task_attachments_dir(tid, board="herdr") / "result.md"
    ).read_bytes() == b"Checked."
    assert kb.get_task(c, other).status == "ready"
    disp.dispatch_once(c, board="herdr", spawn_fn=forbidden)
    assert kb.get_task(c, tid).status == "review"
    assert not kanban.run_once()

    def check_optional_agent(agent):
        card = create(agent)
        fallback = create()

        def available(op, *args):
            if args == (agent,):
                raise ValueError("not enabled")
            return ""

        with (
            patch.object(executor, "_bridge", side_effect=available),
            patch.object(executor, "execute", side_effect=execute) as launch,
        ):
            assert kanban.run_once()
            assert launch.call_args.kwargs["agent"] == "antigravity"
            assert kb.get_task(c, fallback).status == "review"
            try:
                kanban.run_once()
            except kanban.BackendUnavailable:
                pass
            else:
                raise AssertionError("disabled agent was accepted")
        assert kb.get_task(c, card).status == "ready" and not kb.list_runs(c, card)
        with patch.object(
            kanban, "profile_exists_here", side_effect=lambda name: name == agent
        ):
            assert not kanban.run_once()
        with patch.object(executor, "execute", side_effect=execute) as launch:
            with patch("sys.argv", ["epimelios", "doctor", "--kanban"]):
                cli.main()
            assert not kb.list_runs(c, card)
            with patch("sys.argv", ["epimelios", "kanban"]):
                cli.main()
            assert launch.call_args.kwargs["agent"] == agent
            assert not kanban.run_once()
        assert not kb.list_runs(c, other)
        task = kb.get_task(c, card)
        assert (task.status, task.assignee) == ("review", agent)
        assert len(kb.list_attachments(c, card)) == 1
        assert (
            kb.task_attachments_dir(card, board="herdr") / "result.md"
        ).read_bytes() == b"Checked."
        disp.dispatch_once(c, board="herdr", spawn_fn=forbidden)

    check_optional_agent("codex")
    check_optional_agent("opencode")
    race = create()
    first = kb.claim_task(c, race, claimer="first", ttl_seconds=10)
    owner = kanban.Claim(c, first, "first")
    assert owner.heartbeat("working")
    assert kb.get_task(c, race).claim_expires > first.claim_expires
    assert kb.reclaim_task(c, race)
    second = kb.claim_task(c, race, claimer="second")
    assert second.current_run_id != first.current_run_id
    assert not owner.heartbeat("lost")
    assert not owner.block("late failure")
    assert not owner.request_review("late report", metadata={})
    assert kb.get_task(c, race).current_run_id == second.current_run_id
    wrong = kb.create_task(
        c,
        title="Not scratch",
        assignee="antigravity",
        workspace_kind="dir",
        workspace_path=os.environ["HOME"],
    )
    with patch.object(
        executor, "execute", side_effect=AssertionError("unexpected launch")
    ):
        try:
            kanban.run_once()
        except kanban.AttemptFailed:
            pass
        assert kb.get_task(c, wrong).status == "blocked"
        assert not kanban.run_once()
    rejected = create()
    with (
        patch.object(executor, "execute", side_effect=execute),
        patch.object(kb, "request_review", return_value=False),
    ):
        try:
            kanban.run_once()
        except kanban.AttemptFailed:
            pass
        assert kb.get_task(c, rejected).status == "blocked"
        assert (Path(os.environ["HERDR_KANBAN_DIR"]) / f"task-{rejected}").exists()
    request = kb.request_review
    for fault in ("missing", "corrupt"):
        damaged = create()

        def damage(*args, damaged=damaged, fault=fault, **kwargs):
            accepted = request(*args, **kwargs)
            path = kb.task_attachments_dir(damaged, board="herdr") / "result.md"
            if fault == "missing":
                path.unlink()
            else:
                path.write_bytes(b"Changed!")
            return accepted

        with (
            patch.object(executor, "execute", side_effect=execute),
            patch.object(kb, "request_review", side_effect=damage),
        ):
            try:
                kanban.run_once()
            except kanban.AttemptFailed:
                pass
            else:
                raise AssertionError("unverified attachment accepted")
        assert kb.get_task(c, damaged).status == "review"
        assert kb.list_comments(c, damaged)
        assert (
            Path(os.environ["HERDR_KANBAN_DIR"]) / f"task-{damaged}" / "result.md"
        ).read_bytes() == b"Checked."

kb.remove_board("herdr", archive=True)
try:
    run_worker(watch=False)
except RuntimeError as exc:
    assert "herdr" in str(exc)
else:
    raise AssertionError("worker reopened an archived board")
