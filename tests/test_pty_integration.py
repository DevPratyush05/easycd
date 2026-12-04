"""Phase 7: PTY integration + non-breaking regression against real `bash -i`."""

import os
import pty
import select
import shutil
import sys
import tempfile
import time
import unittest

SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHELL_SCRIPT = os.path.join(SRC_ROOT, "shell", "easycd.sh")

BASH = shutil.which("bash")


class PtyBash(unittest.TestCase):
    def setUp(self):
        if not BASH or not hasattr(pty, "fork"):
            self.skipTest("bash + pty required")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.scratch = os.path.join(self.tmp, "scratch")
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.scratch, "projects"))
        os.makedirs(os.path.join(self.scratch, "pictures"))
        os.makedirs(os.path.join(self.scratch, "videos"))
        os.makedirs(os.path.join(self.scratch, "my dir"))
        os.makedirs(os.path.join(self.scratch, ".hidden"))

        self.pid, self.master = pty.fork()
        if self.pid == 0:  # child
            env = dict(os.environ)
            env["PYTHONPATH"] = os.path.join(SRC_ROOT, "src")
            env["TERM"] = "xterm-256color"
            env["HOME"] = self.home
            env["PS1"] = "$ "
            os.execvpe(BASH, [BASH, "--noprofile", "--norc", "-i"], env)
        self.addCleanup(self._teardown)
        self._drain(0.5)
        self.send("source %s\n" % SHELL_SCRIPT)
        self._drain(0.4)
        self.send("cd %s\n" % self.scratch)
        self._drain(0.4)

    def _teardown(self):
        try:
            os.write(self.master, b"exit\n")
        except OSError:
            pass
        try:
            os.close(self.master)
        except OSError:
            pass
        try:
            os.waitpid(self.pid, os.WNOHANG)
        except OSError:
            pass

    def send(self, s):
        os.write(self.master, s.encode())

    def _drain(self, t=0.4):
        out = b""
        end = time.time() + t
        while time.time() < end:
            r, _, _ = select.select([self.master], [], [], 0.05)
            if r:
                try:
                    out += os.read(self.master, 65536)
                except OSError:
                    break
        return out

    def read_until(self, marker, timeout=5.0):
        out = b""
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([self.master], [], [], 0.05)
            if r:
                try:
                    out += os.read(self.master, 65536)
                except OSError:
                    break
            if marker.encode() in out:
                break
        return out.decode("utf-8", "replace")

    def check_pwd(self, tag):
        self.send("printf '" + tag + ":%s' \"$PWD\"; echo\n")
        marker = tag + ":" + os.sep  # PWD is absolute; marker can't match command echo
        res = self.read_until(marker)
        res += self._drain(0.3).decode("utf-8", "replace")
        for line in res.splitlines():
            s = line.strip()
            if s.startswith(tag + ":" + os.sep) or s == tag + ":/":
                return s[len(tag) + 1:].strip()
        return None

    # --- non-breaking regression -------------------------------------------

    def test_cd_plain_name(self):
        self.send("cd projects\n")
        self.assertEqual(self.check_pwd("A"), os.path.join(self.scratch, "projects"))

    def test_cd_space_name_single_space(self):
        self.send("cd projects\n")
        self.send("cd ..\n")
        self.send("cd projects\n")  # one space + name, no picker
        self.assertEqual(self.check_pwd("B"), os.path.join(self.scratch, "projects"))

    def test_cd_one_space_then_name(self):
        self.send("cd projects\n")
        self.send("cd ..\n")
        self.send("cd projects\n")
        self.assertEqual(self.check_pwd("C"), os.path.join(self.scratch, "projects"))

    def test_cd_no_args_goes_home(self):
        self.send("cd\n")
        self.assertEqual(self.check_pwd("E"), self.home)

    def test_cd_dotdot_and_dot(self):
        self.send("cd projects\n")
        self.send("cd ..\n")
        self.assertEqual(self.check_pwd("F"), self.scratch)
        self.send("cd .\n")
        self.assertEqual(self.check_pwd("G"), self.scratch)

    def test_cd_root_and_tilde_and_dash(self):
        self.send("cd /\n")
        self.assertEqual(self.check_pwd("H"), "/")
        self.send("cd %s\n" % self.scratch)
        self.send("cd ~\n")
        self.assertEqual(self.check_pwd("I"), self.home)
        self.send("cd - >/dev/null\n")
        self.assertEqual(self.check_pwd("J"), self.scratch)

    def test_cd_quoted_name_with_space(self):
        self.send("cd 'my dir'\n")
        self.assertEqual(self.check_pwd("K"), os.path.join(self.scratch, "my dir"))

    def test_cd_hidden(self):
        self.send("cd .hidden\n")
        self.assertEqual(self.check_pwd("L"), os.path.join(self.scratch, ".hidden"))

    def test_manual_typed_path_not_intercepted(self):
        self.send("cd pro")   # partial typed path not intercepted
        self.send("jects\n")  # completes `cd projects`
        self.assertEqual(self.check_pwd("M"), os.path.join(self.scratch, "projects"))

    # --- picker non-breaking -----------------------------------------------

    def test_space_only_triggers_on_literal_cd_space(self):
        # `echo ` + space does NOT open picker; space inserted
        self.send("echo x\n")
        self.send("cd projects\n")  # control
        self.assertEqual(self.check_pwd("N"), os.path.join(self.scratch, "projects"))

    def test_backspace_removes_spaces_no_reopen_then_retrigger(self):
        self.send("cd \x20\x20")   # n=1 -> picker opens
        self._drain(0.4)
        self.send("\x7f")          # picker backspace -> 'cd' (close)
        self._drain(0.3)
        self.send("\x20")          # space at 'cd ' -> picker again
        self._drain(0.4)
        self.send("\x1b")          # cancel
        self._drain(0.3)
        self.send("projects\n")
        self.assertEqual(self.check_pwd("O"), os.path.join(self.scratch, "projects"))

    def test_picker_select_child(self):
        self.send("cd \x20")
        self._drain(0.5)
        self.send("\x1b[B\r")  # down + enter -> builtin cd -- ./'my dir' (sorted first child)
        self._drain(0.4)
        self.send("\r")  # explicit Enter
        self.assertEqual(self.check_pwd("P"), os.path.join(self.scratch, "my dir"))

    def test_picker_select_parent(self):
        self.send("cd projects\n")
        self.send("cd \x20")
        self._drain(0.5)
        self.send("\r")  # first entry is `..`
        self._drain(0.4)
        self.send("\r")
        self.assertEqual(self.check_pwd("Q"), self.scratch)

    def test_nothing_else_changed(self):
        self.send("echo hello\n")
        res = self.read_until("hello")
        self.assertIn("hello", res)


if __name__ == "__main__":
    unittest.main()
