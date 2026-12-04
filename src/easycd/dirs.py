"""Directory listing for the picker.

Only directories are listed. ``..`` (parent) is always offered first. ``.`` is
never shown. Hidden dot-directories are excluded unless requested. Symlinks to
directories are included (matching ``cd``); broken links and entries that
cannot be stat'd are skipped. Unreadable directories yield no children (just
``..``). Sorting is deterministic and case-insensitive — not locale ``strcoll``.
"""

from __future__ import annotations

import os
from typing import List, Union

PARENT = ".."
CURRENT = "."

PathLike = Union[str, "os.PathLike[str]"]


def _sort_key(name: str):
    """Deterministic, case-insensitive ordering with a stable tiebreak.

    ``casefold`` gives Unicode-aware case-insensitivity; the raw name is the
    secondary key so ordering is total and reproducible across runs. No locale
    (``strcoll``) dependence.
    """
    return (name.casefold(), name)


def _is_directory(entry: "os.DirEntry[str]") -> bool:
    """True if *entry* is a directory, following symlinks; never raises."""
    try:
        return entry.is_dir()  # follow_symlinks=True by default
    except (OSError, ValueError):
        # Broken symlink, permission error, dangling target, etc.
        return False


def list_subdirectories(
    directory: PathLike,
    *,
    show_hidden: bool = False,
    include_parent: bool = True,
) -> List[str]:
    """Return names of subdirectories of *directory*.

    The returned names are bare entries (not full paths). ``..`` is first when
    *include_parent* is true. Remaining names are sorted with
    :func:`_sort_key`. ``.`` is never included. Hidden dot-directories are
    excluded unless *show_hidden*. ``..`` is still offered even if the
    directory itself cannot be read.

    Never raises: any ``OSError``/``ValueError`` while scanning yields no
    children (``[..]`` or ``[]``).
    """
    children: List[str] = []

    try:
        scandir = os.scandir(os.fspath(directory))
    except (OSError, ValueError):
        scandir = None

    if scandir is not None:
        with scandir as it:
            for entry in it:
                try:
                    name = entry.name
                except (OSError, ValueError):
                    continue

                # Skip dotfiles/dot-directories unless requested. (scandir
                # never yields "." or "..", but be explicit.)
                if not show_hidden and name.startswith("."):
                    continue
                if name in (CURRENT, PARENT):
                    continue
                if not _is_directory(entry):
                    continue
                children.append(name)

    children.sort(key=_sort_key)

    if include_parent:
        return [PARENT] + children
    return children
