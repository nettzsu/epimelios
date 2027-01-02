import logging
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path
from tempfile import mkdtemp
from uuid import uuid4

from hermes_cli import kanban_db as kb
from hermes_cli.kanban_db_connect import connect_closing
from hermes_cli.kanban_db_workspace import resolve_workspace, set_workspace_path
from hermes_cli.profiles_run_elsewhere import profile_exists_here

from epimelios import config, core, executor

log = logging.getLogger(__name__)
BOARD = "herdr"


def agent_uid():
    value = os.environ.get("HERDR_AGENT_UID")
    if value is None:
        uid = config.owner_uid(direct=config.mode(kanban=True) == "direct")
        if uid is not None:
            return uid
    elif value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("Set HERDR_AGENT_UID to a numeric UID")


def exchange(*, create=False):
    value = os.environ.get("HERDR_KANBAN_DIR")
    if value is None and config.mode(kanban=True) == "direct":
        path = Path(config.workdir(direct=True)) / ".epimelios-reviews"
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
        try:
            info = path.lstat()
        except FileNotFoundError:
            if not create and os.access(path.parent, os.W_OK | os.X_OK):
                return path
            raise ValueError(f"Cannot create {path}") from None
        if path.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError(f"Expected a private exchange directory: {path}")
    else:
        path = (
            Path(value)
            if value is not None
            else Path(config.workdir()) / ".epimelios-reviews"
        )
        if value is None and (path.is_symlink() or not path.is_dir()):
            raise ValueError(
                f"Expected a shared directory at {path}. See the Kanban bridge setup guide."
            )
    if (
        not path.is_absolute()
        or not path.is_dir()
        or not os.access(path, os.W_OK | os.X_OK)
    ):
        raise ValueError("HERDR_KANBAN_DIR must be an absolute writable directory")
    return path


class BackendUnavailable(RuntimeError):
    """No card has been claimed. Safe to retry later."""


class AttemptFailed(RuntimeError):
    """Attempt requires attention; never automatically replay it."""


def check_board():
    if not kb.board_exists(BOARD):
        raise RuntimeError("No herdr board. Start epimelios kanban --watch first.")
    if kb.read_board_metadata(BOARD).get("archived"):
        raise RuntimeError(
            "Restore the archived herdr board before starting the worker."
        )


def available_agents():
    return {agent for agent in core.AGENTS if not profile_exists_here(agent)}


def run_once():
    """Claim at most one runnable card in board priority order."""
    check_board()
    eligible = available_agents()
    failures = {}
    with kb.scoped_current_board(BOARD), connect_closing(board=BOARD) as conn:
        for card in kb.list_tasks(conn, status="ready"):
            agent = card.assignee
            if agent not in eligible or agent in failures:
                continue
            try:
                executor.check_ready(config.mode(kanban=True), agent)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                failures[agent] = str(exc)
                continue
            token = f"epimelios:{uuid4().hex}"
            task = kb.claim_task(
                conn, card.id, claimer=token, expect_assignee=agent, ttl_seconds=900
            )
            if task is None:
                continue
            if task.current_run_id is None or task.claim_lock != token:
                raise RuntimeError("Hermes did not return an owned run")
            if not run(Claim(conn, task, token)):
                raise AttemptFailed(f"Check card {task.id} and its exchange directory")
            return True
    if failures:
        raise BackendUnavailable(
            "; ".join(f"{name}: {reason}" for name, reason in failures.items())
        )
    return False


class Claim:
    def __init__(self, conn, task, token):
        self.conn = conn
        self.task = task
        self.task_id = task.id
        self.run_id = task.current_run_id
        self.token = token

    def assignment(self):
        text = f"{self.task.title}\n\n{self.task.body or ''}\n"
        # Do not share unrelated profile history or other tasks with the agent.
        for run in reversed(
            kb.list_runs(self.conn, self.task_id, include_active=False)
        ):
            if run.outcome == "review_requested":
                break
            if run.outcome == "changes_requested":
                return text + f"\nReviewer requested changes:\n{run.summary}\n"
        return text

    def prepare(self):
        expected = kb.workspaces_root(board=BOARD) / self.task_id
        if (
            self.task.workspace_kind != "scratch"
            or (self.task.workspace_path and Path(self.task.workspace_path) != expected)
            or expected.is_symlink()
        ):
            raise RuntimeError("Use a managed scratch workspace")
        workspace = resolve_workspace(self.task, board=BOARD)
        set_workspace_path(self.conn, self.task_id, workspace)
        return workspace

    def heartbeat(self, note):
        log.debug("%s: %s", self.task_id, note)
        return kb.heartbeat_claim(
            self.conn, self.task_id, claimer=self.token, ttl_seconds=900
        )

    def block(self, reason):
        return kb.block_task(
            self.conn, self.task_id, reason=reason, expected_run_id=self.run_id
        )

    def request_review(self, summary, *, metadata):
        self.previous = {
            item.id for item in kb.list_attachments(self.conn, self.task_id)
        }
        return kb.request_review(
            self.conn,
            self.task_id,
            summary=summary,
            metadata=metadata,
            expected_run_id=self.run_id,
        )

    def verified(self, report):
        root = kb.task_attachments_dir(self.task_id, board=BOARD)
        for item in kb.list_attachments(self.conn, self.task_id):
            path = Path(item.stored_path)
            if (
                item.id not in self.previous
                and item.uploaded_by == "kanban_request_review"
                and path.parent == root
                and re.fullmatch(r"result(?:_\d+)?\.md", path.name)
                and not path.is_symlink()
                and path.is_file()
                and path.stat().st_size == len(report)
                and path.read_bytes() == report
            ):
                return True
        return False

    def warn(self):
        kb.add_comment(
            self.conn,
            self.task_id,
            "epimelios",
            f"Run {self.run_id}: report delivery unverified. Inspect task-{self.task_id}/result.md before approving.",
        )


class ClaimLost(Exception):
    pass


def run(claim):
    try:
        return _review(claim, claim.task.assignee)
    except ClaimLost:
        log.warning("Claim lost for %s; inspect session before retrying", claim.task_id)
        return False
    except sqlite3.Error:
        log.exception(
            "Kanban unavailable for %s; leaving attempt intact", claim.task_id
        )
        return False


def _review(claim, agent):
    label = core.AGENTS[agent].LABEL

    def progress(session, state):
        if not claim.heartbeat(f"{session}: {state}"):
            raise ClaimLost

    try:
        if not claim.heartbeat(f"Preparing {label} session"):
            return False
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", claim.task_id):
            raise ValueError("Invalid task ID")
        folder = exchange(create=True) / f"task-{claim.task_id}"
        workspace = claim.prepare()
        result = executor.execute(
            claim.assignment(),
            agent=agent,
            directory=folder,
            agent_uid=agent_uid(),
            progress=progress,
            mode=config.mode(kanban=True),
        )
        artifact = Path(mkdtemp(dir=workspace, prefix="review-")) / "result.md"
        artifact.write_bytes(result.report)
        accepted = claim.request_review(
            f"{label} review finished. Check the report before approving.",
            metadata={
                "artifacts": [str(artifact)],
                "session": result.session,
                "turn": result.turn,
            },
        )
    except executor.ExistingAttempt:
        claim.block(f"Inspect the previous attempt at {folder} before retrying.")
        return False
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        claim.block(
            f"{label}: {reason}. Check task-{claim.task_id}/session before retrying."
        )
        return False
    if not accepted:
        log.warning("Review rejected for %s; retained %s", claim.task_id, folder)
        claim.block(f"Review rejected. Inspect {folder} before retrying.")
        return False
    try:
        verified = claim.verified(result.report)
    except (OSError, sqlite3.Error):
        log.exception("Failed to read attachment for %s", claim.task_id)
        verified = False
    if not verified:
        log.error("Report unverified for %s; retained %s", claim.task_id, folder)
        claim.warn()
        return False
    try:
        shutil.rmtree(folder)
    except OSError:
        log.exception("Cannot clean up %s after review", folder)
    return True
