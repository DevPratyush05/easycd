"""Phase 10: zsh integration. CLI tests always run; zsh tests skip if no `zsh`."""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd import cli  # noqa: E402

SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ZSH_SCRIPT = os.path.join(SRC_ROOT, "shell", "easycd.zsh")
ZSH = shutil.which("zsh")
MARK_BEGIN = "# >>> EasyCD >>>"


def run_cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(argv)
    return rc, buf.getvalue()


class TestZshScriptShipped(unittest.TestCase):
    def test_script_exists(self):
        self.assertTrue(os.path.isfile(ZSH_SCRIPT))

    def test_packaged_copy_exists(self):
        self.assertTrue(os.path.isfile(os.path.join(SRC_ROOT, "src", "easycd", "shell", "easycd.zsh")))


class TestShellInitZsh(unittest.TestCase):
    def test_shell_init_zsh(self):
        rc, out = run_cli(["shell-init", "zsh"])
        self.assertEqual(rc, 0)
        self.assertIn("easycd.zsh", out)
        self.assertTrue(out.startswith("source "))

    def test_shell_init_bash_still(self):
        rc, out = run_cli(["shell-init", "bash"])
        self.assertIn("easycd.sh", out)


class TestInstallZsh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rcfile = os.path.join(self.tmp, ".zshrc")

    def test_install_zsh_zshrc(self):
        rc, _ = run_cli(["install", "--shell", "zsh", "--rcfile", self.rcfile])
        self.assertEqual(rc, 0)
        text = open(self.rcfile).read()
        self.assertIn(MARK_BEGIN, text)
        self.assertIn("easycd.zsh", text)
        self.assertIn("[ -f ", text)  # guarded source
        self.assertIn("source ", text)

    def test_install_zsh_idempotent(self):
        run_cli(["install", "--shell", "zsh", "--rcfile", self.rcfile])
        rc, out = run_cli(["install", "--shell", "zsh", "--rcfile", self.rcfile])
        self.assertIn("already", out.lower())
        self.assertEqual(open(self.rcfile).read().count(MARK_BEGIN), 1)

    def test_uninstall_zsh(self):
        run_cli(["install", "--shell", "zsh", "--rcfile", self.rcfile])
        rc, _ = run_cli(["uninstall", "--shell", "zsh", "--rcfile", self.rcfile])
        self.assertNotIn(MARK_BEGIN, open(self.rcfile).read())


@unittest.skipUnless(ZSH, "zsh required")
class TestZshRuntime(unittest.TestCase):
    def test_zsh_syntax(self):
        proc = subprocess.run([ZSH, "-n", ZSH_SCRIPT], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_sourcing_registers_widget_no_error(self):
        # `zle -N` outside a widget context is safe; sourcing must not error.
        proc = subprocess.run(
            [ZSH, "-f", "-c", "source %s; print sourced-ok" % ZSH_SCRIPT],
            capture_output=True, text=True,
            env={"PATH": os.environ.get("PATH", ""), "HOME": self.tmp_home()},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("sourced-ok", proc.stdout)

    def tmp_home(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True); return d

    def test_easycd_unload_present(self):
        proc = subprocess.run(
            [ZSH, "-f", "-c", "source %s; (( $+functions[easycd_unload] )) && print has-unload" % ZSH_SCRIPT],
            capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "")},
        )
        self.assertIn("has-unload", proc.stdout)


if __name__ == "__main__":
    unittest.main()
