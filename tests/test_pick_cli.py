"""Phase 4: `easycd pick` CLI on a real pty."""

import contextlib
import io
import os
import pty
import shutil
import sys
import tempfile
import termios
import tty
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd import cli  # noqa: E402
from easycd.dirs import PARENT  # noqa: E402


@unittest.skipUnless(hasattr(pty, "openpty"), "pty required")
class TestPickCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name in ["pictures", "projects", "videos", "games"]:
            os.makedirs(os.path.join(self.tmp, name))
        os.makedirs(os.path.join(self.tmp, ".hidden"))

    def _run_pick(self, keyseq, extra_args=None, fmt=None):
        master, slave = pty.openpty()
        slave_name = os.ttyname(slave)
        buf = io.StringIO()
        try:
            tty.setraw(slave)
            os.write(master, keyseq)
            argv = ["pick", "--dir", self.tmp, "--tty", slave_name]
            if fmt:
                argv += ["--format", fmt]
            if extra_args:
                argv += extra_args
            with contextlib.redirect_stdout(buf):
                rc = cli.main(argv)
            return rc, buf.getvalue()
        finally:
            os.close(master)
            os.close(slave)

    def test_enter_selects_first_parent(self):
        rc, out = self._run_pick(b"\r", fmt="name")
        self.assertEqual(rc, cli.RC_SELECT)
        self.assertEqual(out, PARENT + "\n")

    def test_down_selects_first_child(self):
        rc, out = self._run_pick(b"\x1b[B\r", fmt="name")
        self.assertEqual(rc, cli.RC_SELECT)
        self.assertEqual(out.strip(), "games")  # sorted first child

    def test_esc_cancels_no_output(self):
        rc, out = self._run_pick(b"\x1b", fmt="name")
        self.assertEqual(rc, cli.RC_CANCEL)
        self.assertEqual(out, "")

    def test_ctrl_c_cancels(self):
        rc, out = self._run_pick(b"\x03", fmt="name")
        self.assertEqual(rc, cli.RC_CANCEL)
        self.assertEqual(out, "")

    def test_picker_space_rc(self):
        rc, out = self._run_pick(b" ", fmt="name")
        self.assertEqual(rc, cli.RC_SPACE)
        self.assertEqual(out, "")

    def test_picker_backspace_rc(self):
        rc, out = self._run_pick(b"\x7f", fmt="name")
        self.assertEqual(rc, cli.RC_BACKSPACE)
        self.assertEqual(out, "")

    def test_format_shell_cd_child(self):
        rc, out = self._run_pick(b"\x1b[B\r", fmt="shell-cd")
        self.assertEqual(rc, cli.RC_SELECT)
        self.assertEqual(out.strip(), "builtin cd -- ./games")

    def test_format_shell_cd_parent(self):
        rc, out = self._run_pick(b"\r", fmt="shell-cd")
        self.assertEqual(rc, cli.RC_SELECT)
        self.assertEqual(out.strip(), "builtin cd -- ./..")

    def test_format_relative(self):
        rc, out = self._run_pick(b"\x1b[B\r", fmt="relative")
        self.assertEqual(out.strip(), "./games")

    def test_format_absolute(self):
        rc, out = self._run_pick(b"\x1b[B\r", fmt="absolute")
        self.assertEqual(out.strip(), os.path.join(self.tmp, "games"))

    def test_print0(self):
        rc, out = self._run_pick(b"\r", fmt="name", extra_args=["-0"])
        self.assertTrue(out.endswith("\0"))

    def test_hidden_excluded_then_included(self):
        rc1, out1 = self._run_pick(b"\r", fmt="name")  # first is ..; can't see hidden anyway
        self.assertNotIn(".hidden", out1)
        # navigate with --all; hidden sorts first child
        rc, out = self._run_pick(b"\x1b[B\r", fmt="name", extra_args=["--all"])
        self.assertEqual(out.strip(), ".hidden")

    def test_visible_flag_accepted(self):
        rc, out = self._run_pick(b"\r", fmt="name", extra_args=["--visible", "3"])
        self.assertEqual(rc, cli.RC_SELECT)

    def test_child_with_space_via_shell_cd(self):
        os.makedirs(os.path.join(self.tmp, "my dir"))
        # navigate down to 'my dir' (sorted after lowercase children)
        rc, out = self._run_pick(b"\x1b[B\x1b[B\r", fmt="shell-cd")
        self.assertIn("my dir", out)

    def test_pick_unknown_dir_still_offers_parent(self):
        master, slave = pty.openpty()
        slave_name = os.ttyname(slave)
        buf = io.StringIO()
        try:
            tty.setraw(slave)
            os.write(master, b"\r")
            with contextlib.redirect_stdout(buf):
                rc = cli.main(["pick", "--dir", os.path.join(self.tmp, "nope"),
                               "--tty", slave_name, "--format", "name"])
            self.assertEqual(rc, cli.RC_SELECT)
            self.assertEqual(buf.getvalue().strip(), PARENT)
        finally:
            os.close(master); os.close(slave)


if __name__ == "__main__":
    unittest.main()
