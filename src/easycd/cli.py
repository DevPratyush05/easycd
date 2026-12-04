"""Command-line interface for EasyCD (Phase 1 subset).

Only ``version`` and ``list`` are wired up in Phase 1. Later phases add
``pick``, ``shell-init``, ``install``/``uninstall`` and ``doctor``.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .dirs import PARENT, list_subdirectories
from .picker import (
    DEFAULT_VISIBLE,
    PICK_BACKSPACE,
    PICK_CANCEL,
    PICK_SELECT,
    PICK_SPACE,
    run_picker,
)
from .quote import cd_command
from .tty import open_tty, tty_is_usable


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="easycd",
        description="EasyCD — inline subdirectory picker for bash `cd`.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s " + __version__,
    )

    sub = parser.add_subparsers(dest="command")

    sub.add_parser("version", help="Print the EasyCD version and exit.")

    list_p = sub.add_parser(
        "list",
        help="List subdirectories (debugging / testing; `..` first).",
    )
    list_p.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="Directory to scan (default: current directory).",
    )
    list_p.add_argument(
        "-a",
        "--all",
        dest="show_hidden",
        action="store_true",
        help="Include hidden dot-directories.",
    )
    list_p.add_argument(
        "--no-parent",
        dest="no_parent",
        action="store_true",
        help="Omit `..`.",
    )
    list_p.add_argument(
        "-0",
        "--print0",
        dest="print0",
        action="store_true",
        help="Separate entries with NUL instead of newline.",
    )

    pick_p = sub.add_parser(
        "pick",
        help="Open the inline picker on /dev/tty; print selection on stdout.",
    )
    pick_p.add_argument("--dir", default=None, help="Directory to list (default: $PWD).")
    pick_p.add_argument(
        "--visible",
        type=int,
        default=None,
        help="Max visible rows (default: 5 or $EASYCD_VISIBLE; clamped).",
    )
    pick_p.add_argument("-a", "--all", dest="show_hidden", action="store_true",
                        help="Include hidden dot-directories.")
    pick_p.add_argument("--format", choices=["name", "relative", "absolute", "shell-cd"],
                        default="name", help="Output format (default: name).")
    pick_p.add_argument("--color", dest="color", action="store_true", default=None,
                        help="Force color output.")
    pick_p.add_argument("--no-color", dest="color", action="store_false",
                        help="Disable color output.")
    pick_p.add_argument("--vi-keys", action="store_true", help="Also accept k/j/g/G.")
    pick_p.add_argument("-0", "--print0", dest="print0", action="store_true",
                        help="Terminate output with NUL instead of newline.")
    pick_p.add_argument("--tty", default=None, help="TTY device to use (default: /dev/tty).")

    init_p = sub.add_parser(
        "shell-init",
        help="Print shell code to enable EasyCD (eval \"$(easycd shell-init bash)\").",
    )
    init_p.add_argument("shell", nargs="?", default="bash", choices=["bash", "zsh"])

    inst_p = sub.add_parser("install", help="Add EasyCD to your shell rcfile (idempotent).")
    inst_p.add_argument("--shell", default="bash", choices=["bash", "zsh"])
    inst_p.add_argument("--rcfile", default=None, help="RC file (default: ~/.bashrc).")

    uninst_p = sub.add_parser("uninstall", help="Remove EasyCD from your shell rcfile.")
    uninst_p.add_argument("--shell", default="bash", choices=["bash", "zsh"])
    uninst_p.add_argument("--rcfile", default=None, help="RC file (default: ~/.bashrc).")

    sub.add_parser("doctor", help="Check environment + EasyCD readiness.")

    return parser


def _cmd_version() -> int:
    sys.stdout.write("easycd %s\n" % __version__)
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    directory = args.directory if args.directory is not None else "."
    names = list_subdirectories(
        directory,
        show_hidden=args.show_hidden,
        include_parent=not args.no_parent,
    )
    sep = "\0" if args.print0 else "\n"
    out = sys.stdout
    for name in names:
        out.write(name + sep)
    out.flush()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    command = args.command
    if command is None:
        parser.print_help()
        return 0
    if command == "version":
        return _cmd_version()
    if command == "list":
        return _cmd_list(args)
    if command == "pick":
        return _cmd_pick(args)
    if command == "shell-init":
        return _cmd_shell_init(args)
    if command == "install":
        return _cmd_install(args)
    if command == "uninstall":
        return _cmd_uninstall(args)
    if command == "doctor":
        return _cmd_doctor(args)

    # Unknown subcommand (argparse normally rejects this).
    parser.print_help()
    return 2


def _env_flag(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _resolve_visible(args_visible) -> int:
    if args_visible is not None:
        return max(1, args_visible)
    env = os.environ.get("EASYCD_VISIBLE")
    if env:
        try:
            return max(1, int(env))
        except ValueError:
            pass
    return DEFAULT_VISIBLE


def _selection_output(selection: str, directory: str, fmt: str) -> str:
    """Format the picker selection for stdout."""
    if fmt == "name":
        return selection
    if fmt == "shell-cd":
        return cd_command(selection)
    if selection == PARENT:
        parent = os.path.dirname(os.path.abspath(directory)) or os.sep
        if fmt == "absolute":
            return os.path.normpath(parent)
        return PARENT
    if fmt == "absolute":
        return os.path.normpath(os.path.join(directory, selection))
    # relative
    return "./" + selection


def _cmd_pick(args: argparse.Namespace) -> int:
    import os as _os

    directory = args.directory if getattr(args, "directory", None) else args.dir
    directory = directory or _os.getcwd()

    show_hidden = args.show_hidden or _env_flag("EASYCD_SHOW_HIDDEN", False)
    visible = _resolve_visible(args.visible)
    vi_keys = args.vi_keys or _env_flag("EASYCD_VI_KEYS", False)

    entries = list_subdirectories(directory, show_hidden=show_hidden, include_parent=True)

    tty_path = args.tty or _os.environ.get("EASYCD_TTY") or None
    if tty_path:
        fd = _os.open(tty_path, _os.O_RDWR | _os.O_NOCTTY) if _os.path.exists(tty_path) else None
    else:
        fd = open_tty()
    if not tty_is_usable(fd):
        return RC_CANCEL

    try:
        result = run_picker(
            fd,
            entries,
            visible=visible,
            color=args.color,
            vi_keys=vi_keys,
        )
    finally:
        try:
            _os.close(fd)
        except OSError:
            pass

    action = result.action
    if action == PICK_CANCEL:
        return RC_CANCEL
    if action == PICK_SPACE:
        return RC_SPACE
    if action == PICK_BACKSPACE:
        return RC_BACKSPACE
    if action != PICK_SELECT or result.selection is None:
        return RC_ERROR

    out = _selection_output(result.selection, directory, args.format)
    sep = "\0" if args.print0 else "\n"
    sys.stdout.write(out + sep)
    sys.stdout.flush()
    return RC_SELECT


def _find_shell_script(shell: str = "bash") -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    root_env = os.environ.get("EASYCD_ROOT")
    filename = "easycd.zsh" if shell == "zsh" else "easycd.sh"
    candidates = []
    if root_env:
        candidates.append(os.path.join(root_env, "shell", filename))
    candidates.append(os.path.join(here, "shell", filename))  # packaged
    candidates.append(os.path.normpath(os.path.join(here, os.pardir, os.pardir, "shell", filename)))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[-1]


def _cmd_shell_init(args: argparse.Namespace) -> int:
    shell = getattr(args, "shell", "bash") or "bash"
    path = _find_shell_script(shell)
    sys.stdout.write('source "%s"\n' % path.replace('"', '\\"'))
    return 0


# Exit codes (stable contract for shell glue).
RC_SELECT = 0
RC_CANCEL = 1
RC_ERROR = 2
RC_SPACE = 3
RC_BACKSPACE = 4


# --- rcfile management ------------------------------------------------------

_MARK_BEGIN = "# >>> EasyCD >>>"
_MARK_END = "# <<< EasyCD <<<"


def _rcfile(args) -> str:
    path = getattr(args, "rcfile", None)
    if path:
        return os.path.expanduser(path)
    shell = getattr(args, "shell", "bash") or "bash"
    default = "~/.zshrc" if shell == "zsh" else "~/.bashrc"
    return os.path.expanduser(default)


def _easycd_block(script_path: str) -> str:
    # Guarded: after `pipx uninstall easycd` (or moving the install), sourcing
    # becomes a silent no-op instead of a "No such file" error. `easycd uninstall`
    # removes this block entirely; `hash -r` clears bash's cached command path.
    escaped = script_path.replace('"', '\\"')
    return (
        _MARK_BEGIN
        + "\n"
        + '[ -f "' + escaped + '" ] && source "' + escaped + '"\n'
        + _MARK_END
        + "\n"
    )


def _cmd_install(args: argparse.Namespace) -> int:
    rcfile = _rcfile(args)
    shell = getattr(args, "shell", "bash") or "bash"
    script_path = _find_shell_script(shell)

    existing = ""
    if os.path.exists(rcfile):
        with open(rcfile, "r", encoding="utf-8", errors="surrogateescape") as fh:
            existing = fh.read()

    if _MARK_BEGIN in existing:
        sys.stdout.write("EasyCD already installed in %s\n" % rcfile)
        return 0

    parent = os.path.dirname(rcfile)
    if parent:
        os.makedirs(parent, exist_ok=True)

    prefix = "" if existing == "" or existing.endswith("\n") else "\n"
    with open(rcfile, "a", encoding="utf-8", errors="surrogateescape") as fh:
        fh.write(prefix + "\n" + _easycd_block(script_path))

    sys.stdout.write("EasyCD installed in %s\n" % rcfile)
    sys.stdout.write("Reload with: source %s   (or start a new shell)\n" % rcfile)
    return 0


def _remove_block(text: str) -> str:
    lines = text.splitlines(keepends=True)
    out = []
    skipping = False
    for line in lines:
        stripped = line.strip()
        if stripped == _MARK_BEGIN:
            skipping = True
            continue
        if stripped == _MARK_END:
            skipping = False
            continue
        if not skipping:
            out.append(line)
    return "".join(out)


def _cmd_uninstall(args: argparse.Namespace) -> int:
    rcfile = _rcfile(args)
    if not os.path.exists(rcfile):
        sys.stdout.write("Nothing to remove in %s\n" % rcfile)
        return 0
    with open(rcfile, "r", encoding="utf-8", errors="surrogateescape") as fh:
        text = fh.read()
    if _MARK_BEGIN not in text:
        sys.stdout.write("EasyCD not found in %s\n" % rcfile)
        return 0
    with open(rcfile, "w", encoding="utf-8", errors="surrogateescape") as fh:
        fh.write(_remove_block(text))
    sys.stdout.write("EasyCD removed from %s\n" % rcfile)
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    import shutil
    from . import render as _render

    bash = shutil.which("bash")
    devtty = os.path.exists("/dev/tty")
    term = os.environ.get("TERM", "")
    color = _render.supports_color()
    py = sys.version.split()[0]
    disabled = bool(os.environ.get("EASYCD_DISABLE"))

    checks = [
        ("bash", bool(bash), bash or "not found"),
        ("python>=3.8", True, py),
        ("/dev/tty", devtty, "/dev/tty present" if devtty else "no /dev/tty"),
        ("TERM not dumb", term.lower() not in ("", "dumb"), term or "(unset)"),
        ("color", color, "enabled" if color else "disabled"),
        ("engine", True, _find_shell_script()),
        ("not disabled", not disabled, "EASYCD_DISABLE set" if disabled else "ok"),
    ]
    ok = True
    for name, passed, detail in checks:
        ok = ok and passed
        sys.stdout.write("[%s] %-14s %s\n" % ("ok" if passed else "!!", name, detail))
    sys.stdout.write("\nEasyCD %s ready (run in an interactive bash; Ctrl-C/Esc to cancel picker).\n"
                     % __version__)
    return 0 if ok else 1
