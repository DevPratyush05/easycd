"""Unit tests for easycd.dirs.list_subdirectories."""

import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd.dirs import PARENT, list_subdirectories  # noqa: E402


class TempTreeMixin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name

    def mkdir(self, name):
        path = os.path.join(self.root, name)
        os.makedirs(path, exist_ok=True)
        return path


class TestBasicListing(TempTreeMixin):
    def test_empty_dir_only_parent(self):
        self.assertEqual(list_subdirectories(self.root), [PARENT])

    def test_parent_first_then_sorted_children(self):
        for name in ["videos", "projects", "pictures", "games"]:
            self.mkdir(name)
        self.assertEqual(
            list_subdirectories(self.root),
            [PARENT, "games", "pictures", "projects", "videos"],
        )

    def test_files_are_excluded(self):
        self.mkdir("adir")
        open(os.path.join(self.root, "afile.txt"), "w").close()
        self.assertEqual(list_subdirectories(self.root), [PARENT, "adir"])

    def test_dot_and_dotdot_never_listed(self):
        self.mkdir("x")
        names = list_subdirectories(self.root, show_hidden=True)
        self.assertNotIn(".", names)
        self.assertEqual(names.count(PARENT), 1)

    def test_no_parent_option(self):
        self.mkdir("x")
        self.assertEqual(list_subdirectories(self.root, include_parent=False), ["x"])

    def test_nonexistent_directory(self):
        self.assertEqual(
            list_subdirectories(os.path.join(self.root, "nope")), [PARENT]
        )

    def test_file_as_directory_argument(self):
        f = os.path.join(self.root, "file")
        open(f, "w").close()
        self.assertEqual(list_subdirectories(f), [PARENT])

    def test_never_raises_on_weird_paths(self):
        self.assertEqual(list_subdirectories("\x00bad"), [PARENT])
        self.assertEqual(list_subdirectories(""), [PARENT])


class TestSorting(TempTreeMixin):
    def test_case_insensitive_then_case_sensitive(self):
        for name in ["alpha", "Alpha", "ALPHA", "beta", "Beta", "gamma"]:
            self.mkdir(name)
        self.assertEqual(
            list_subdirectories(self.root)[1:],
            ["ALPHA", "Alpha", "alpha", "Beta", "beta", "gamma"],
        )

    def test_deterministic_not_locale(self):
        names = ["zeta", "Zeta", "alpha", "Alpha", "mike", "Mike", "1", "_x", "A"]
        for n in names:
            self.mkdir(n)
        first = list_subdirectories(self.root)[1:]
        second = list_subdirectories(self.root)[1:]
        self.assertEqual(first, second)
        # Recompute sorting independently.
        self.assertEqual(first, sorted(first, key=lambda s: (s.casefold(), s)))

    def test_parent_always_first(self):
        self.mkdir("aaa")
        self.mkdir("..x")  # a normal name starting with dots, not '..'
        out = list_subdirectories(self.root, show_hidden=True)
        self.assertEqual(out[0], PARENT)


class TestHidden(TempTreeMixin):
    def test_hidden_excluded_by_default(self):
        self.mkdir("visible")
        self.mkdir(".hidden")
        self.mkdir(".config")
        out = list_subdirectories(self.root)
        self.assertEqual(out, [PARENT, "visible"])

    def test_hidden_included_when_requested(self):
        self.mkdir("visible")
        self.mkdir(".hidden")
        out = list_subdirectories(self.root, show_hidden=True)
        self.assertEqual(out[0], PARENT)
        self.assertIn(".hidden", out)
        self.assertIn("visible", out)

    def test_parent_shown_even_though_dot(self):
        self.mkdir(".hidden")
        self.assertIn(PARENT, list_subdirectories(self.root))


class TestSymlinks(TempTreeMixin):
    def test_symlink_to_directory_included(self):
        target = self.mkdir("real")
        os.symlink(target, os.path.join(self.root, "link"))
        self.assertIn("link", list_subdirectories(self.root))

    def test_broken_symlink_excluded(self):
        os.symlink(
            os.path.join(self.root, "nope"), os.path.join(self.root, "dangling")
        )
        self.assertEqual(list_subdirectories(self.root), [PARENT])

    def test_symlink_to_file_excluded(self):
        f = os.path.join(self.root, "file")
        open(f, "w").close()
        os.symlink(f, os.path.join(self.root, "filelink"))
        self.assertEqual(list_subdirectories(self.root), [PARENT])

    def test_symlink_name_listed_once(self):
        target = self.mkdir("real")
        os.symlink(target, os.path.join(self.root, "alias"))
        out = list_subdirectories(self.root)
        self.assertEqual(out.count("alias"), 1)
        self.assertIn("real", out)


class TestPermissions(TempTreeMixin):
    def test_unreadable_directory_only_parent(self):
        if os.geteuid() == 0:
            self.skipTest("root can read anything")
        d = self.mkdir("noperm")
        os.chmod(d, 0)
        self.addCleanup(os.chmod, d, stat.S_IRWXU)
        self.assertEqual(list_subdirectories(d), [PARENT])

    def test_unreadable_child_skipped(self):
        if os.geteuid() == 0:
            self.skipTest("root can read anything")
        self.mkdir("ok")
        d = self.mkdir("secret")
        os.chmod(d, 0)
        self.addCleanup(os.chmod, d, stat.S_IRWXU)
        out = list_subdirectories(self.root)
        # 'secret' itself is still a directory entry in root, just unreadable inside.
        self.assertIn("ok", out)
        self.assertIn(PARENT, out)


class TestWeirdNames(TempTreeMixin):
    def test_names_with_space(self):
        self.mkdir("my dir")
        self.assertIn("my dir", list_subdirectories(self.root))

    def test_names_with_quote_chars(self):
        self.mkdir("it's")
        self.mkdir('a"b')
        out = list_subdirectories(self.root)
        self.assertIn("it's", out)
        self.assertIn('a"b', out)

    def test_names_with_globs_and_shell_metachars(self):
        for name in ["a*b", "a?b", "a[b]", "$HOME", "x;y", "a&b", "a|b", "(x)", "`t`", "a b", "a\\b"]:
            self.mkdir(name)
        out = list_subdirectories(self.root)
        for name in ["a*b", "a?b", "a[b]", "$HOME", "x;y", "a&b", "a|b", "(x)", "`t`", "a b", "a\\b"]:
            self.assertIn(name, out)

    def test_name_starting_with_dash(self):
        self.mkdir("-foo")
        self.mkdir("-P")
        out = list_subdirectories(self.root)
        self.assertIn("-foo", out)
        self.assertIn("-P", out)

    def test_name_with_newline(self):
        self.mkdir("line1\nline2")
        self.assertIn("line1\nline2", list_subdirectories(self.root))

    def test_non_utf8_name(self):
        if sys.platform == "win32":
            self.skipTest("posix only")
        bad = b"\xff\xfe-dir"
        os.makedirs(os.path.join(os.fsencode(self.root), bad))
        out = list_subdirectories(self.root)
        self.assertTrue(any("\udcff" in n or "\udcfe" in n for n in out))

    def test_unicode_name(self):
        self.mkdir("café-☕-日本語")
        self.assertIn("café-☕-日本語", list_subdirectories(self.root))


if __name__ == "__main__":
    unittest.main()
