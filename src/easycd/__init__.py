"""EasyCD — inline subdirectory picker for bash `cd`.

Adds one feature without breaking anything: press Space twice after `cd ` to
open an inline picker of subdirectories; pick one to `cd` into it. Built-in
shell behaviour is untouched.

This package is standard-library only.
"""

from .dirs import PARENT, list_subdirectories

__version__ = "0.1.0"

__all__ = ["__version__", "PARENT", "list_subdirectories"]
