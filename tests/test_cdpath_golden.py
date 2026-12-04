"""Golden non-regression tests: emitted `builtin cd -- ./…` commands.

Verified against real bash (no alias, no CDPATH, logical-PWD, symlinks).
The subprocess `cwd=` is set; scripts operate relative to it.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd.quote import cd_child_command, cd_parent_command  # noqa: E402

BASH = shutil.which("bash") or "/bin/bash"


def run_bash(script, cwd, env=None):
    full_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/")}
    full_env.update(env or {})
    proc = subprocess.run(
        [BASH, "--noprofile", "--norc", "-c", script],
        cwd=cwd,
        env=full_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


class TempTree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp

    def mkdir(self, rel):
        path = os.path.join(self.root, rel)
        os.makedirs(path, exist_ok=True)
        return path


@unittest.skipUnless(os.path.exists(BASH), "bash required")
class TestCdpathSafe(TempTree):
    def test_child_ignores_cdpath(self):
        cur = self.mkdir("cur")
        self.mkdir("cur/sub")
        self.mkdir("cdpath-other/sub")  # would win under CDPATH for bare `cd sub`
        cdpath = os.path.join(self.root, "cdpath-other")

        emitted = cd_child_command("sub")  # builtin cd -- ./sub
        rc, out, err = run_bash("%s && pwd -P" % emitted, cur, env={"CDPATH": cdpath})
        self.assertEqual(rc, 0, err)
        self.assertEqual(os.path.realpath(out), os.path.realpath(os.path.join(cur, "sub")))

    def test_child_target_is_listed_current_dir_child(self):
        cur = self.mkdir("cur")
        self.mkdir("cur/sub")
        cdpath = self.mkdir("cdpath-other")
        self.mkdir("cdpath-other/sub")
        rc_ours, out_ours, err = run_bash(
            "%s && pwd -P" % cd_child_command("sub"), cur, env={"CDPATH": cdpath}
        )
        self.assertEqual(rc_ours, 0, err)
        self.assertEqual(os.path.realpath(out_ours), os.path.realpath(os.path.join(cur, "sub")))

    def test_bare_cd_name_would_follow_cdpath_contrast(self):
        # Sanity: bare `cd sub` under CDPATH goes elsewhere; ours does not.
        cur = self.mkdir("cur")
        self.mkdir("cur/sub")
        cdpath = self.mkdir("cdpath-other")
        self.mkdir("cdpath-other/sub")
        rc_bare, out_bare, _ = run_bash("cd sub >/dev/null && pwd -P", cur, env={"CDPATH": cdpath})
        self.assertEqual(rc_bare, 0)
        self.assertEqual(os.path.realpath(out_bare), os.path.realpath(os.path.join(cdpath, "sub")))

    def test_parent_ignores_cdpath(self):
        a = self.mkdir("a")
        self.mkdir("a/b")
        cdpath = self.mkdir("cdpath-other")
        rc, out, err = run_bash(
            "%s && pwd -P" % cd_parent_command(), os.path.join(a, "b"), env={"CDPATH": cdpath}
        )
        self.assertEqual(rc, 0, err)
        self.assertEqual(os.path.realpath(out), os.path.realpath(a))


@unittest.skipUnless(os.path.exists(BASH), "bash required")
class TestSymlinkLogical(TempTree):
    def test_cd_child_matches_builtin_cd_name(self):
        self.mkdir("real/child")
        link = os.path.join(self.root, "link")
        os.symlink(os.path.join(self.root, "real"), link)
        # `cd link` inside bash establishes logical PWD=.../link.
        rc1, base, _ = run_bash("cd link && cd child && pwd", self.root)
        rc2, ours, _ = run_bash("cd link && %s && pwd" % cd_child_command("child"), self.root)
        self.assertEqual((rc1, rc2), (0, 0))
        self.assertEqual(ours, base)
        self.assertTrue(
            ours.endswith("link/child") or ours.endswith("link" + os.sep + "child"),
            "ours=%r" % ours,
        )

    def test_parent_from_symlinked_pwd_is_logical(self):
        self.mkdir("real")
        link = os.path.join(self.root, "link")
        os.symlink(os.path.join(self.root, "real"), link)
        rc, out, err = run_bash("%s && pwd" % cd_parent_command(), link)
        self.assertEqual(rc, 0, err)
        self.assertEqual(os.path.realpath(out), os.path.realpath(self.root))

    def test_parent_matches_builtin_cd_dotdot(self):
        self.mkdir("a/b")
        b = os.path.join(self.root, "a", "b")
        rc1, base, _ = run_bash("cd .. && pwd", b)
        rc2, ours, _ = run_bash("%s && pwd" % cd_parent_command(), b)
        self.assertEqual((rc1, rc2), (0, 0))
        self.assertEqual(ours, base)


@unittest.skipUnless(os.path.exists(BASH), "bash required")
class TestWeirdNamesCd(TempTree):
    def test_weird_child_names_cd_correctly(self):
        names = [
            "my dir", "it's", 'a"b', "a*b", "a?b", "$X", "x;y", "a&b", "a|b",
            "(x)", "`t`", "a b", "a\\b", "-foo", "-P", "café-☕", "line1\nline2",
        ]
        for n in names:
            os.makedirs(os.path.join(self.root, n), exist_ok=True)
        for n in names:
            rc, out, err = run_bash(
                "%s && pwd -P" % cd_child_command(n), self.root, env={"CDPATH": "/nonexistent"}
            )
            self.assertEqual(rc, 0, "name=%r err=%s" % (n, err))
            self.assertEqual(
                os.path.realpath(out), os.path.realpath(os.path.join(self.root, n)), "name=%r" % n
            )

    def test_no_injection_from_name(self):
        marker = os.path.join(self.root, "PWNED")
        evil = "$(touch %s)" % marker
        d = os.path.join(self.root, evil)
        os.makedirs(d, exist_ok=True)
        rc, out, _ = run_bash("%s && pwd -P" % cd_child_command(evil), self.root)
        self.assertEqual(rc, 0)
        self.assertEqual(os.path.realpath(out), os.path.realpath(d))
        self.assertFalse(os.path.exists(marker), "filename must not be executed")


@unittest.skipUnless(os.path.exists(BASH), "bash required")
class TestParentAtRoot(TempTree):
    def test_parent_at_root_stays_root(self):
        rc, out, _ = run_bash("%s && pwd -P" % cd_parent_command(), "/")
        self.assertEqual(rc, 0)
        self.assertEqual(out, "/")


if __name__ == "__main__":
    unittest.main()
