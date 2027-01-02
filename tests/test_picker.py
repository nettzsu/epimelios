import curses
from collections import deque

from epimelios import browse

ROWS = [
    ("agy-a1b2c3d4e5f6", "idle", "Fix auth middleware"),
    ("agy-998877665544", "busy", "Audit cache invalidation"),
    ("codex-112233445566", "manual", "Refactor billing worker"),
]


class FakeScreen:
    def __init__(self, keys):
        self.keys = deque(keys)
        self.refreshes = 0

    def getmaxyx(self):
        return 24, 80

    def erase(self):
        pass

    def addstr(self, y, x, text, attr=0):
        assert 0 <= y < 24 and len(text) < 80

    def refresh(self):
        self.refreshes += 1

    def timeout(self, ms):
        assert 0 < ms <= 3000

    def get_wch(self):
        key = self.keys.popleft()
        if key is None:
            raise curses.error("timeout")
        return key


def test_down_then_enter_takes_selected_row():
    screen = FakeScreen([curses.KEY_DOWN, "\n"])
    assert browse.pick(screen, ROWS, None) == ("take", "agy-998877665544")
    assert not screen.keys
    assert screen.refreshes > 0


def test_enter_on_manual_reattaches():
    screen = FakeScreen(["\n"])
    assert browse.pick(screen, ROWS, "codex-112233445566") == (
        "take",
        "codex-112233445566",
    )
    assert not screen.keys


def test_release_manual_with_confirmation():
    screen = FakeScreen(["r", "y"])
    assert browse.pick(screen, ROWS, "codex-112233445566") == (
        "release",
        "codex-112233445566",
    )
    assert not screen.keys


def test_cancelled_confirmation_and_quit_returns_none():
    screen = FakeScreen(["r", "n", "q"])
    assert browse.pick(screen, ROWS, "codex-112233445566") is None
    assert not screen.keys


def test_slash_filters_substring_then_enter_selects_match():
    screen = FakeScreen(["/", *"9988", "\n"])
    assert browse.pick(screen, ROWS, None) == ("take", "agy-998877665544")
    assert not screen.keys


def test_timer_keeps_selection_when_rows_move(monkeypatch):
    monkeypatch.setattr(browse, "sessions", lambda: ROWS[::-1])
    screen = FakeScreen([None, "\n"])
    assert browse.pick(screen, ROWS) == ("take", ROWS[0][0])


def test_ctrl_r_keeps_filter_and_finds_new_match(monkeypatch):
    monkeypatch.setattr(browse, "sessions", lambda: ROWS)
    screen = FakeScreen(["/", *"cache", "\x12", "\n"])
    assert browse.pick(screen, ROWS[:1]) == ("take", ROWS[1][0])


def test_refresh_cancels_release_if_session_disappears(monkeypatch):
    other = (ROWS[0][0], "manual", "")
    monkeypatch.setattr(browse, "sessions", lambda: [other])
    screen = FakeScreen(["r", None, "y", "q"])
    assert browse.pick(screen, ROWS, ROWS[2][0]) is None


def test_g_no_longer_refreshes():
    screen = FakeScreen(["g", "q"])
    assert browse.pick(screen, ROWS) is None
    assert not screen.keys
