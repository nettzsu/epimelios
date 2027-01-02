import curses
import sys
import time

from . import config, core

REFRESH_SECONDS = 3


def _put(scr, y, text, w, attr=0):
    if y >= 0 and w > 1:
        try:
            s = text[: w - 1]
            scr.addstr(y, 0, s, attr)
        except curses.error:
            pass


def _key(screen, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None
    screen.timeout(max(1, round(remaining * 1000)))
    try:
        return screen.get_wch()
    except curses.error:
        return None  # get_wch signals a timeout with curses.error


def pick(screen, rows, selected=None):
    deadline = time.monotonic() + REFRESH_SECONDS
    idx = 0
    offset, query, filtering, confirm = 0, "", False, None
    while True:
        vis = [row for row in rows if query.casefold() in " ".join(row).casefold()]
        if selected:
            idx = next((i for i, row in enumerate(vis) if row[0] == selected), idx)
            selected = None
        idx = max(0, min(idx, len(vis) - 1))
        cur = vis[idx] if vis else None
        is_manual = cur and cur[1] == "manual"
        if confirm and (not is_manual or cur[0] != confirm):
            confirm = None
        h, w = screen.getmaxyx()
        screen.erase()
        if h < 4 or w < 32:
            _put(screen, 0, "Enlarge terminal or press q", w)
            screen.timeout(-1)
            if screen.get_wch() == "q":
                return None
            continue
        body_h = h - 2
        offset = min(max(offset, idx - body_h + 1), idx)
        header = f"/{query}" if filtering else f"epimelios  /  sessions ({len(vis)})"
        _put(screen, 0, header, w, curses.A_BOLD)
        for i, (name, state, title) in enumerate(vis[offset : offset + body_h]):
            line = f"{name:21} {state:9} {title}"
            _put(screen, i + 1, line, w, curses.A_REVERSE if offset + i == idx else 0)
        if not vis:
            _put(screen, 1, "No matches", w)
        if confirm:
            hint = f"Release {cur[0]}? [y/N]"
        elif filtering:
            hint = "Enter take   Esc end search   Up/Down move"
        else:
            action = "Enter attach   r release" if is_manual else "Enter take"
            hint = f"{action}   / search   j/k move   Ctrl+R refresh   q quit"
        _put(screen, h - 1, hint, w)
        screen.refresh()
        ch = _key(screen, deadline)
        if ch in (None, "\x12"):
            selected = cur[0] if cur else None
            rows = sessions()
            deadline = time.monotonic() + REFRESH_SECONDS
            continue
        if ch == curses.KEY_RESIZE:
            continue
        if confirm:
            if ch == "y" and is_manual:
                return ("release", cur[0])
            confirm = None
        elif filtering:
            if ch == "\x1b":
                selected, query, filtering = (cur[0] if cur else None), "", False
                idx = 0
            elif ch in ("\n", "\r", curses.KEY_ENTER) and cur:
                return ("take", cur[0])
            elif ch in (curses.KEY_UP, curses.KEY_DOWN):
                idx += -1 if ch == curses.KEY_UP else 1
            elif ch in (curses.KEY_BACKSPACE, "\b", "\x7f"):
                query, idx = query[:-1], 0
            elif isinstance(ch, str) and ch.isprintable():
                query, idx = query + ch, 0
        elif ch in ("q", "\x1b"):
            return None
        elif ch in (curses.KEY_UP, "k", curses.KEY_DOWN, "j"):
            idx += -1 if ch in (curses.KEY_UP, "k") else 1
        elif ch in ("\n", "\r", curses.KEY_ENTER) and cur:
            return ("take", cur[0])
        elif ch == "r" and is_manual:
            confirm = cur[0]
        elif ch == "/":
            filtering = True


def _title(info, status):
    for raw in (status.get("title"), info.get("title")):
        if isinstance(raw, str) and raw.isprintable() and (text := raw.strip()):
            return text[:80]
    return ""


def sessions():
    direct = config.mode() == "direct"
    rows = []
    with core.session_lock(wait=True):
        for name in core.manage(["ls"], direct=direct).splitlines():
            try:
                info, marker, _ = core.lookup(name, direct=direct)
            except ValueError:
                continue
            if info.get("state") != "live":
                continue
            manual = marker.exists()
            status = info.get("status") or {}
            state = "manual" if manual else status.get("state") or "starting"
            if not isinstance(state, str) or not state.isprintable():
                state = "unknown"
            rows.append((name, state[:12], "" if manual else _title(info, status)))
    return rows


def run():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("browse requires an interactive terminal")
    selected = None
    try:
        while True:
            rows = sessions()
            if not rows:
                print("No managed sessions")
                return
            if not (choice := curses.wrapper(pick, rows, selected)):
                return
            action, selected = choice
            core.handoff(action, selected)
    except curses.error as exc:
        raise ValueError("browse requires a terminal with curses support") from exc
    except KeyboardInterrupt:
        return
