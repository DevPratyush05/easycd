"""Unit tests for easycd.quote."""

import os
import shlex
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd.quote import (  # noqa: E402
    cd_child_command,
    cd_command,
    cd_parent_command,
    shell_quote,
)

NASTY_NAMES = [
    "simple",
    "my dir",
    "it's",
    'a"b',
    "a b c",
    "a*b",
    "a?b",
    "a[b]",
    "a{b}",
    "$HOME",
    "${x}",
    "$(touch pwn)",
    "`touch pwn`",
    "x;y",
    "a&b",
    "a|b",
    "(x)",
    "a\\b",
    "a\nb",
    "a\tb",
    "a\rb",
    "-foo",
    "-P",
    "--",
    "~",
    "a=b",
    "a#b",
    "a!b",
    "café-☕",
    "..x",
    "x..",
    "a,b",
    "a;b",
    "a<b",
    "a>b",
    " leading",
    "trailing ",
    "a'b\"c",
    "\\",
    "'",
    '"',
]


class TestShellQuote(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(shell_quote(""), "''")

    def test_safe_word_unquoted(self):
        self.assertEqual(shell_quote("projects"), "projects")

    def test_round_trip_via_shlex_split(self):
        for name in NASTY_NAMES:
            with self.subTest(name=name):
                self.assertEqual(shlex.split(shell_quote(name)), [name])

    def test_no_injection_tokens(self):
        # Whatever we quote, shlex must recover exactly the original token.
        for name in NASTY_NAMES:
            recovered = shlex.split(shell_quote(name))
            self.assertEqual(len(recovered), 1)


class TestCdConstruction(unittest.TestCase):
    def test_child_uses_builtin_dotdotslash_and_dashdash(self):
        self.assertEqual(cd_child_command("projects"), "builtin cd -- ./projects")

    def test_parent(self):
        self.assertEqual(cd_parent_command(), "builtin cd -- ./..")

    def test_cd_command_dispatch(self):
        self.assertEqual(cd_command(".."), "builtin cd -- ./..")
        self.assertEqual(cd_command("projects"), "builtin cd -- ./projects")

    def test_dotdotslash_prevents_absolute_or_cdpath(self):
        cmd = cd_child_command("x")
        self.assertTrue(cmd.startswith("builtin cd -- ./"))
        self.assertNotIn("CDPATH", cmd)

    def test_child_name_starting_with_dash_is_path(self):
        self.assertEqual(cd_child_command("-foo"), "builtin cd -- ./-foo")
        self.assertEqual(cd_child_command("-P"), "builtin cd -- ./-P")

    def test_child_round_trip_through_shlex(self):
        for name in NASTY_NAMES:
            if name in (".", "..") or "/" in name:
                continue
            cmd = cd_child_command(name)
            argv = shlex.split(cmd)
            self.assertEqual(argv[:3], ["builtin", "cd", "--"])
            self.assertEqual(argv[3], "./" + name, "name=%r" % name)

    def test_no_eval_string(self):
        cmd = cd_child_command("$(rm -rf /)")
        self.assertIn("$(rm -rf /)", shlex.split(cmd)[3])
        # It's quoted; recovered verbatim, not executed.
        self.assertEqual(shlex.split(cmd)[3], "./$(rm -rf /)")


if __name__ == "__main__":
    unittest.main()
