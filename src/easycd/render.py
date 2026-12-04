"""ANSI rendering primitives + picker block builder.

No third-party curses. Everything is plain strings. Color is applied only when
supported. The picker uses a **background color** and a **distinct foreground**
for its rows, and inverse+bold for the selected row, so it stands out from
normal terminal text.
"""

from __future__ import annotations

import os
import unicodedata
from typing import List, Optional, Sequence, Tuple

from .tty import CLEAR_LINE, CURSOR_COL1, RESTORE_CURSOR, SAVE_CURSOR

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
INVERSE = "\x1b[7m"

# Default picker theme (256-color). Rows sit on their own background.
DEFAULT_BG = 236          # dark gray background
DEFAULT_FG = 252          # light gray foreground
SELECTED_BG = 24          # blue background for selected row
SELECTED_FG = 231         # white foreground for selected row
INDICATOR_FG = 244        # scroll indicator color
BORDER_FG = 240

UP_ARROW = "\u2191"
DOWN_ARROW = "\u2192"
DOWN_ARROW_CHAR = "\u2193"
SCROLL_UP = "\u25b2"
SCROLL_DOWN = "\u25bc"
SELECT_MARK = ">"
NOSELECT_MARK = " "

ASCII_UP = "^"
ASCII_DOWN = "v"
ASCII_MARK = ">"


def sgr(*codes: int) -> str:
    return "\x1b[" + ";".join(str(c) for c in codes) + "m"


def fg(n: int) -> str:
    return "\x1b[38;5;%dm" % n


def bg(n: int) -> str:
    return "\x1b[48;5;%dm" % n


def supports_color(stream=None, env=None) -> bool:
    """Conservative color detection honoring NO_COLOR / EASYCD_COLOR / TERM."""
    env = os.environ if env is None else env
    if env.get("NO_COLOR") is not None:
        return False
    force = (env.get("EASYCD_COLOR") or "").strip().lower()
    if force in ("always", "force", "yes", "1", "true"):
        return True
    if force in ("never", "no", "0", "false", "off"):
        return False
    if (env.get("TERM") or "").lower() in ("", "dumb"):
        return False
    if stream is not None:
        try:
            return stream.isatty()
        except Exception:
            return True
    return True


def supports_unicode(env=None) -> bool:
    env = os.environ if env is None else env
    lang = (env.get("LC_ALL") or env.get("LC_CTYPE") or env.get("LANG") or "").upper()
    return "UTF-8" in lang or "UTF8" in lang or lang == "" or lang == "C.UTF-8"


def display_width(text: str) -> int:
    """Approximate terminal cell width (no full wcwidth dependency)."""
    width = 0
    for ch in text:
        o = ord(ch)
        if o == 0:
            continue
        if o < 32 or 0x7F <= o < 0xA0:
            continue
        if unicodedata.combining(ch):
            continue
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            width += 2
        else:
            width += 1
    return width


def truncate(text: str, width: int, ellipsis: str = "\u2026") -> str:
    """Truncate *text* to *width* cells, adding an ellipsis if shortened."""
    if width <= 0:
        return ""
    if display_width(text) <= width:
        return text
    if width == 1:
        return ellipsis
    out = []
    used = 0
    budget = width - display_width(ellipsis)
    for ch in text:
        w = display_width(ch)
        if used + w > budget:
            break
        out.append(ch)
        used += w
    return "".join(out) + ellipsis


def pad(text: str, width: int) -> str:
    """Pad *text* with trailing spaces to *width* cells."""
    gap = width - display_width(text)
    return text + (" " * gap if gap > 0 else "")


def style_row(
    text: str,
    width: int,
    *,
    color: bool,
    fg_color: int,
    bg_color: int,
    bold: bool = False,
    inverse: bool = False,
) -> str:
    body = pad(text, width)
    if not color:
        return body
    parts = [fg(fg_color), bg(bg_color)]
    if bold:
        parts.append(BOLD)
    if inverse:
        parts.append(INVERSE)
    return "".join(parts) + body + RESET


def sanitize_name(name: str) -> str:
    """Render a filename safely on one line (no control chars)."""
    out = []
    for ch in name:
        o = ord(ch)
        if ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 32 or o == 0x7F:
            out.append("\\x%02x" % o)
        else:
            out.append(ch)
    return "".join(out)


def build_picker_block(
    entries: Sequence[str],
    *,
    selected: int,
    scroll: int,
    visible: int,
    width: int,
    color: bool,
    scroll_total: Optional[int] = None,
    unicode_ok: bool = True,
    bg_color: int = DEFAULT_BG,
    fg_color: int = DEFAULT_FG,
    sel_bg: int = SELECTED_BG,
    sel_fg: int = SELECTED_FG,
    mark: str = SELECT_MARK,
) -> List[str]:
    """Return rendered lines for the visible window of *entries*.

    Window is ``entries[scroll : scroll + visible]``. Adds scroll indicators.
    Each line is padded to *width* for a solid background.
    """
    total = len(entries)
    scroll_total = total if scroll_total is None else scroll_total
    visible = max(1, visible)
    inner_width = max(1, width)

    up_char = SCROLL_UP if unicode_ok else ASCII_UP
    down_char = SCROLL_DOWN if unicode_ok else ASCII_DOWN
    sel_mark = mark if unicode_ok or mark == ASCII_MARK else mark

    can_scroll_up = scroll > 0
    can_scroll_down = scroll + visible < total

    window = list(entries[scroll : scroll + visible])

    lines: List[str] = []
    for i, name in enumerate(window):
        idx = scroll + i
        is_sel = idx == selected
        marker = sel_mark if is_sel else NOSELECT_MARK
        label = sanitize_name(name)

        # Reserve 2 cols for marker, 1 for padding; right scroll gutter if needed.
        gutter = 1 if (can_scroll_up or can_scroll_down) else 0
        name_width = max(1, inner_width - 2 - gutter)
        label = truncate(label, name_width)

        left = marker + " " + label
        row_text = pad(left, inner_width - gutter)

        if gutter:
            if i == 0 and can_scroll_up:
                row_text += up_char
            elif i == len(window) - 1 and can_scroll_down:
                row_text += down_char
            else:
                row_text += " "

        if color:
            lines.append(
                style_row(
                    row_text, inner_width, color=color,
                    fg_color=sel_fg if is_sel else fg_color,
                    bg_color=sel_bg if is_sel else bg_color,
                    bold=is_sel, inverse=is_sel,
                )
            )
        else:
            lines.append(pad(row_text, inner_width))

    return lines


def render_block(fd_write, lines: Sequence[str], prev_count: int, *, clear: bool = True) -> int:
    """Emit escape sequence to draw *lines* below cursor; return new count.

    *fd_write* is a callable taking a string. Saves + restores cursor, clears
    each target line, and clears any stale lines from a previous (longer)
    block. Used to render and to clear (``lines=[]``).
    """
    total = max(len(lines), prev_count) if clear else len(lines)
    out = [SAVE_CURSOR]
    for i in range(total):
        out.append("\x1b[B")      # down one line
        out.append(CURSOR_COL1)   # column 1
        out.append(CLEAR_LINE)    # clear it
        if i < len(lines):
            out.append(lines[i])
            out.append(RESET)
    out.append(RESTORE_CURSOR)
    fd_write("".join(out))
    return len(lines)
