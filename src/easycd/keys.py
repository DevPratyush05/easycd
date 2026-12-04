"""Key parsing for raw terminal input.

Supports navigation keys, Enter, Space, Escape, Backspace, Ctrl-C/Ctrl-D,
arrows (CSI + SS3), Home/End, PgUp/PgDn, Delete, and UTF-8 printable
characters. Unknown escape sequences are returned as ``UNKNOWN`` (never
crash).
"""

from __future__ import annotations

from typing import Optional

from .tty import read_byte

# Key names
UP = "UP"
DOWN = "DOWN"
LEFT = "LEFT"
RIGHT = "RIGHT"
HOME = "HOME"
END = "END"
PGUP = "PGUP"
PGDN = "PGDN"
DELETE = "DELETE"
ENTER = "ENTER"
SPACE = "SPACE"
ESC = "ESC"
BACKSPACE = "BACKSPACE"
CTRL_C = "CTRL_C"
CTRL_D = "CTRL_D"
TAB = "TAB"
SHIFT_TAB = "SHIFT_TAB"
CHAR = "CHAR"
UNKNOWN = "UNKNOWN"
EOF = "EOF"

_ESC = 0x1B


class Key:
    __slots__ = ("name", "char")

    def __init__(self, name: str, char: str = ""):
        self.name = name
        self.char = char

    def __repr__(self):  # pragma: no cover
        return "Key(%r, %r)" % (self.name, self.char)

    def __eq__(self, other):
        return isinstance(other, Key) and self.name == other.name and self.char == other.char


def _read_escape(fd: int, first: bytes, timeout: float) -> Key:
    """Parse an escape sequence; *first* is the leading ESC byte already read."""
    # Standalone ESC?
    nxt = read_byte(fd, timeout)
    if nxt is None:
        return Key(ESC)
    if nxt not in (b"[", b"O"):
        # ESC + something else: report ESC (the rest stays buffered by caller
        # in practice; for simplicity we treat leading ESC as cancel).
        return Key(ESC)

    # Collect parameter bytes until a final byte (letter or ~).
    params = bytearray()
    final = b""
    for _ in range(32):
        b = read_byte(fd, timeout)
        if b is None:
            break
        if b and (b[0:1].isalpha() or b == b"~"):  # final byte
            final = b
            break
        params += b

    if nxt == b"O":
        # SS3: ESC O A/B/C/D/H/F
        code = final.decode("ascii", "ignore")
        return {
            "A": Key(UP), "B": Key(DOWN), "C": Key(RIGHT), "D": Key(LEFT),
            "H": Key(HOME), "F": Key(END),
        }.get(code, Key(UNKNOWN))

    params_s = bytes(params).decode("ascii", "ignore")
    fin = final.decode("ascii", "ignore")
    params = params_s  # noqa: F841 (kept for readability)

    if fin == "A":
        return Key(UP)
    if fin == "B":
        return Key(DOWN)
    if fin == "C":
        return Key(RIGHT)
    if fin == "D":
        return Key(LEFT)
    if fin in ("H",) or params in ("1", "7") and fin == "~":
        return Key(HOME)
    if fin in ("F",) or params in ("4", "8") and fin == "~":
        return Key(END)
    if fin == "Z" and not params_s:
        return Key(SHIFT_TAB)
    if fin == "R":
        return Key(UNKNOWN)  # cursor-position report; ignore
    if fin == "~":
        num = params.split(";", 1)[0]
        return {
            "1": Key(HOME), "7": Key(HOME),
            "4": Key(END), "8": Key(END),
            "5": Key(PGUP), "6": Key(PGDN),
            "3": Key(DELETE),
        }.get(num, Key(UNKNOWN))
    return Key(UNKNOWN)


def read_key(fd: int, esc_timeout: float = 0.02) -> Key:
    """Read and classify one key from raw *fd*."""
    b = read_byte(fd, None)
    if b is None:
        return Key(EOF)

    c = b[0]

    if c == _ESC:
        return _read_escape(fd, b, esc_timeout)
    if c in (0x0D, 0x0A):  # CR / LF
        return Key(ENTER)
    if c == 0x20:
        return Key(SPACE)
    if c == 0x03:  # Ctrl-C
        return Key(CTRL_C)
    if c == 0x04:  # Ctrl-D
        return Key(CTRL_D)
    if c in (0x7F, 0x08):  # DEL / BS
        return Key(BACKSPACE)
    if c == 0x09:
        return Key(TAB)
    if c < 0x20:
        return Key(UNKNOWN)

    # Printable: assemble UTF-8 if multibyte.
    if c < 0x80:
        return Key(CHAR, chr(c))

    cont_len = 1 if c >= 0xC0 else 0
    if c >= 0xE0:
        cont_len = 2
    if c >= 0xF0:
        cont_len = 3
    buf = bytearray(b)
    for _ in range(cont_len):
        nb = read_byte(fd, esc_timeout)
        if nb is None:
            break
        buf += nb
    try:
        return Key(CHAR, bytes(buf).decode("utf-8", "replace"))
    except Exception:
        return Key(UNKNOWN)
