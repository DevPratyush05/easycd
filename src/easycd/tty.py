"""Terminal handling: open ``/dev/tty``, raw mode, size, cursor query, output.

The picker renders on the controlling terminal (``/dev/tty``) so it never
contaminates captured stdout/stderr or pipelines. Terminal attributes are
always saved and restored. No alternate screen is used; nothing is cleared
outside the picker's own lines.
"""

from __future__ import annotations

import os
import select
import shutil
import termios
import tty as _tty
from contextlib import contextmanager
from typing import Iterator, Optional, Tuple

DEV_TTY = "/dev/tty"

# Re-export raw-mode setter from stdlib `tty` under our namespace.
setraw = _tty.setraw

SAVE_CURSOR = "\x1b[s"
RESTORE_CURSOR = "\x1b[u"
CLEAR_LINE = "\x1b[2K"
CURSOR_COL1 = "\x1b[1G"


def open_tty(path: str = DEV_TTY) -> Optional[int]:
    """Open the controlling terminal read/write; return fd or ``None``."""
    try:
        return os.open(path, os.O_RDWR | os.O_NOCTTY)
    except (OSError, ValueError):
        return None


def tty_is_usable(fd: Optional[int]) -> bool:
    if fd is None:
        return False
    try:
        termios.tcgetattr(fd)
        return True
    except (termios.error, OSError):
        return False


@contextmanager
def raw_mode(fd: int) -> Iterator[Optional[list]]:
    """Put *fd* in raw mode; always restore previous attributes on exit.

    Uses ``TCSANOW`` (never ``TCSAFLUSH``) so pending keystrokes are **not**
    discarded; restores the exact saved attributes. This composes with readline
    (which has its own terminal state) and with keys written before entry.
    """
    saved: Optional[list] = None
    try:
        saved = termios.tcgetattr(fd)
        _tty.setraw(fd, termios.TCSANOW)
    except (termios.error, OSError):
        saved = None
    try:
        yield saved
    finally:
        if saved is not None:
            try:
                termios.tcsetattr(fd, termios.TCSANOW, saved)
            except (termios.error, OSError):
                pass


def restore_terminal(fd: int, saved: Optional[list]) -> None:
    if saved is not None:
        try:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
        except (termios.error, OSError):
            pass


def write(fd: int, text: str) -> None:
    """Write *text* to *fd*, UTF-8 with surrogateescape; best-effort."""
    data = text.encode("utf-8", "surrogateescape")
    while data:
        try:
            n = os.write(fd, data)
        except InterruptedError:
            continue
        except OSError:
            return
        data = data[n:]


def read_byte(fd: int, timeout: Optional[float] = None) -> Optional[bytes]:
    """Read one byte; ``None`` on timeout/EOF/error. ``timeout`` in seconds."""
    try:
        r, _, _ = select.select([fd], [], [], timeout)
    except (OSError, ValueError, InterruptedError, KeyboardInterrupt):
        return None
    if not r:
        return None
    try:
        chunk = os.read(fd, 1)
    except (OSError, InterruptedError):
        return None
    return chunk or None


def terminal_size(fd: Optional[int] = None) -> Tuple[int, int]:
    """Return ``(columns, rows)``; sensible defaults if unknown."""
    try:
        if fd is not None:
            size = os.get_terminal_size(fd)
        else:
            size = shutil.get_terminal_size((80, 24))
        cols = size.columns or 80
        rows = size.lines or 24
        return max(1, cols), max(1, rows)
    except (OSError, ValueError):
        return 80, 24


def query_cursor(fd: int, timeout: float = 0.05) -> Optional[Tuple[int, int]]:
    """Query cursor position via DSR; return ``(row, col)`` 1-based or ``None``."""
    write(fd, "\x1b[6n")
    buf = bytearray()
    # Response: ESC [ row ; col R
    for _ in range(64):
        b = read_byte(fd, timeout)
        if b is None:
            return None
        buf += b
        if buf.endswith(b"R"):
            break
    text = buf.decode("ascii", "ignore")
    if not text.startswith("\x1b[") or not text.endswith("R"):
        return None
    body = text[2:-1]
    if ";" not in body:
        return None
    row_s, col_s = body.split(";", 1)
    try:
        return int(row_s), int(col_s)
    except ValueError:
        return None
