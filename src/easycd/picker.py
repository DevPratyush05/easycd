"""Inline directory picker.

Pure windowing logic (:class:`Window`) is separated from the terminal loop
(:func:`run_picker`) so scrolling can be unit-tested. The picker reads raw keys
from a tty, renders inline below the cursor on the same tty, never uses an
alternate screen, preserves scrollback, restores cursor + termios, hides then
restores the cursor, and clears its own lines on exit.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence

from . import render
from .keys import (
    BACKSPACE,
    CTRL_C,
    CTRL_D,
    DOWN,
    END,
    ENTER,
    ESC,
    HOME,
    LEFT,
    PGDN,
    PGUP,
    RIGHT,
    SHIFT_TAB,
    SPACE,
    TAB,
    UP,
    CHAR,
    read_key,
)
from .dirs import PARENT
from .tty import raw_mode, terminal_size, write

HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"

# Picker result actions
PICK_SELECT = "select"
PICK_CANCEL = "cancel"
PICK_SPACE = "space"
PICK_BACKSPACE = "backspace"

DEFAULT_VISIBLE = 5


class Window:
    """Scrolling window state for a list; pure + testable."""

    def __init__(self, total: int, visible: int):
        self.total = max(0, total)
        self.visible = max(1, visible)
        self.selected = 0
        self.scroll = 0
        self._clamp()

    def _clamp(self) -> None:
        if self.total <= 0:
            self.selected = 0
            self.scroll = 0
            return
        if self.selected < 0:
            self.selected = 0
        if self.selected > self.total - 1:
            self.selected = self.total - 1
        max_scroll = max(0, self.total - self.visible)
        # Keep selected within [scroll, scroll+visible)
        if self.selected < self.scroll:
            self.scroll = self.selected
        if self.selected >= self.scroll + self.visible:
            self.scroll = self.selected - self.visible + 1
        if self.scroll < 0:
            self.scroll = 0
        if self.scroll > max_scroll:
            self.scroll = max_scroll

    def move(self, delta: int) -> None:
        self.selected += delta
        self._clamp()

    def move_page(self, direction: int) -> None:
        self.selected += direction * self.visible
        self._clamp()

    def home(self) -> None:
        self.selected = 0
        self._clamp()

    def end(self) -> None:
        self.selected = self.total - 1 if self.total else 0
        self._clamp()

    def set_visible(self, visible: int) -> None:
        self.visible = max(1, visible)
        self._clamp()

    def visible_window(self) -> range:
        return range(self.scroll, min(self.total, self.scroll + self.visible))


class PickerResult:
    __slots__ = ("action", "selection")

    def __init__(self, action: str, selection: Optional[str] = None):
        self.action = action
        self.selection = selection

    def __repr__(self):  # pragma: no cover
        return "PickerResult(%r, %r)" % (self.action, self.selection)

    def __eq__(self, other):
        return (
            isinstance(other, PickerResult)
            and self.action == other.action
            and self.selection == other.selection
        )


def clamp_visible(requested: int, total: int, term_rows: int, reserve: int = 1) -> int:
    """Visible row count = min(requested, total, available terminal rows)."""
    requested = max(1, int(requested))
    total = max(1, total)
    usable = max(1, term_rows - max(0, reserve))
    return max(1, min(requested, total, usable))


def run_picker(
    fd: int,
    entries: Sequence[str],
    *,
    visible: int = DEFAULT_VISIBLE,
    color: Optional[bool] = None,
    unicode_ok: Optional[bool] = None,
    vi_keys: bool = False,
    initial: int = 0,
) -> PickerResult:
    """Run the inline picker on *fd*; return a :class:`PickerResult`.

    ``entries`` is the full ordered list (``..`` first). Never raises on key
    errors; always restores terminal state. Empty ``entries`` → cancel.
    """
    entries = list(entries)
    if not entries:
        return PickerResult(PICK_CANCEL)

    if color is None:
        color = render.supports_color(env=None) and _isatty(fd)
    if unicode_ok is None:
        unicode_ok = render.supports_unicode()

    cols, rows = terminal_size(fd)
    vis = clamp_visible(visible, len(entries), rows)
    width = max(1, cols - 1)

    win = Window(len(entries), vis)
    win.selected = max(0, min(initial, len(entries) - 1))
    win._clamp()

    write_fn: Callable[[str], None] = lambda s: write(fd, s)

    prev_count = 0
    result = PickerResult(PICK_CANCEL)

    with raw_mode(fd):
        write(fd, HIDE_CURSOR)
        try:
            # initial render
            prev_count = _render(write_fn, entries, win, width, color, unicode_ok, prev_count)
            while True:
                key = read_key(fd)
                name = key.name

                if name == ENTER:
                    result = PickerResult(PICK_SELECT, entries[win.selected])
                    break
                if name in (ESC, CTRL_C, CTRL_D):
                    result = PickerResult(PICK_CANCEL)
                    break
                if name == SPACE:
                    result = PickerResult(PICK_SPACE)
                    break
                if name == BACKSPACE:
                    result = PickerResult(PICK_BACKSPACE)
                    break

                moved = False
                if name == UP or (vi_keys and name == CHAR and key.char == "k"):
                    win.move(-1); moved = True
                elif name == DOWN or (vi_keys and name == CHAR and key.char == "j"):
                    win.move(1); moved = True
                elif name in (LEFT, SHIFT_TAB):
                    win.move(-1); moved = True
                elif name in (RIGHT, TAB):
                    win.move(1); moved = True
                elif name == PGUP:
                    win.move_page(-1); moved = True
                elif name == PGDN:
                    win.move_page(1); moved = True
                elif name == HOME or (vi_keys and name == CHAR and key.char == "g"):
                    win.home(); moved = True
                elif name == END or (vi_keys and name == CHAR and key.char == "G"):
                    win.end(); moved = True

                if moved:
                    prev_count = _render(
                        write_fn, entries, win, width, color, unicode_ok, prev_count
                    )
        except KeyboardInterrupt:
            result = PickerResult(PICK_CANCEL)
        finally:
            # clear picker lines + restore cursor + show cursor
            _render_clear(write_fn, prev_count)
            write(fd, SHOW_CURSOR)

    return result


def _isatty(fd: int) -> bool:
    try:
        import os
        return os.isatty(fd)
    except (OSError, ValueError):
        return False


def _render(
    write_fn, entries, win: Window, width, color, unicode_ok, prev_count
) -> int:
    block = render.build_picker_block(
        entries,
        selected=win.selected,
        scroll=win.scroll,
        visible=win.visible,
        width=width,
        color=color,
        unicode_ok=unicode_ok,
    )
    return render.render_block(write_fn, block, prev_count)


def _render_clear(write_fn, prev_count) -> None:
    render.render_block(write_fn, [], prev_count)


# Convenience: canonical `..`-first ordering lives in dirs; re-export.
__all__ = [
    "Window", "PickerResult", "run_picker", "clamp_visible",
    "PICK_SELECT", "PICK_CANCEL", "PICK_SPACE", "PICK_BACKSPACE",
    "DEFAULT_VISIBLE", "PARENT",
]
