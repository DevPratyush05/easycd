"""Safe shell quoting and `cd` command construction.

EasyCD never `eval`s filenames and never relies on a user's `cd` alias. It
produces a *visible* command of the form::

    builtin cd -- ./<name>
    builtin cd -- ./..

* ``builtin`` — bypass any user `cd` alias/function; use the shell builtin.
* ``--``      — stop option parsing; a name like ``-foo`` or ``-P`` is a path.
* ``./``      — relative-to-current-directory prefix that disables ``CDPATH``
  search and makes the target unambiguous; ``.`` + name cannot be absolute.
* names are shell-quoted with :func:`shlex.quote`, so spaces, quotes, globs,
  ``$``, ``;``, ``&``, newlines, etc. cannot inject anything.

Only already-listed real directories are ever produced.
"""

from __future__ import annotations

import shlex

CD_COMMAND = "builtin cd --"

#: Parent marker always offered first by the picker.
PARENT = ".."


def shell_quote(value: str) -> str:
    """Return *value* safely quoted for a POSIX shell (via :func:`shlex.quote`)."""
    return shlex.quote(value)


def cd_child_command(name: str) -> str:
    """Command to enter subdirectory *name* relative to the current directory.

    ``name`` is a bare directory entry (never contains ``/``). Produces
    ``builtin cd -- ./<quoted name>``.
    """
    return CD_COMMAND + " ./" + shell_quote(name)


def cd_parent_command() -> str:
    """Command to enter the parent directory: ``builtin cd -- ./..``."""
    return CD_COMMAND + " ./" + PARENT


def cd_command(selection: str) -> str:
    """Command for a picker *selection* (``..`` for parent, else a child name)."""
    if selection == PARENT:
        return cd_parent_command()
    return cd_child_command(selection)
