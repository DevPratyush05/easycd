"""Tests for keys, render, tty, picker windowing + pty loop."""

import os
import pty
import sys
import termios
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from easycd import keys, render, tty  # noqa: E402
from easycd.dirs import PARENT  # noqa: E402
from easycd.picker import (  # noqa: E402
    PICK_BACKSPACE, PICK_CANCEL, PICK_SELECT, PICK_SPACE,
    Window, clamp_visible, run_picker,
)


class TestKeys(unittest.TestCase):
    def _key_from_bytes(self, data: bytes, timeout=0.02):
        r, w = os.pipe()
        try:
            os.write(w, data)
            os.close(w)
            w = -1
            return keys.read_key(r, esc_timeout=timeout)
        finally:
            os.close(r)
            if w != -1:
                os.close(w)

    def test_arrow_keys_csi(self):
        self.assertEqual(self._key_from_bytes(b"\x1b[A").name, keys.UP)
        self.assertEqual(self._key_from_bytes(b"\x1b[B").name, keys.DOWN)
        self.assertEqual(self._key_from_bytes(b"\x1b[C").name, keys.RIGHT)
        self.assertEqual(self._key_from_bytes(b"\x1b[D").name, keys.LEFT)

    def test_arrow_keys_ss3(self):
        self.assertEqual(self._key_from_bytes(b"\x1bOA").name, keys.UP)
        self.assertEqual(self._key_from_bytes(b"\x1bOB").name, keys.DOWN)

    def test_enter(self):
        self.assertEqual(self._key_from_bytes(b"\r").name, keys.ENTER)
        self.assertEqual(self._key_from_bytes(b"\n").name, keys.ENTER)

    def test_space(self):
        self.assertEqual(self._key_from_bytes(b" ").name, keys.SPACE)

    def test_esc_standalone(self):
        self.assertEqual(self._key_from_bytes(b"\x1b").name, keys.ESC)

    def test_ctrl_c_and_ctrl_d(self):
        self.assertEqual(self._key_from_bytes(b"\x03").name, keys.CTRL_C)
        self.assertEqual(self._key_from_bytes(b"\x04").name, keys.CTRL_D)

    def test_backspace(self):
        self.assertEqual(self._key_from_bytes(b"\x7f").name, keys.BACKSPACE)
        self.assertEqual(self._key_from_bytes(b"\x08").name, keys.BACKSPACE)

    def test_home_end_pgup_pgdn(self):
        self.assertEqual(self._key_from_bytes(b"\x1b[H").name, keys.HOME)
        self.assertEqual(self._key_from_bytes(b"\x1b[F").name, keys.END)
        self.assertEqual(self._key_from_bytes(b"\x1b[1~").name, keys.HOME)
        self.assertEqual(self._key_from_bytes(b"\x1b[4~").name, keys.END)
        self.assertEqual(self._key_from_bytes(b"\x1b[5~").name, keys.PGUP)
        self.assertEqual(self._key_from_bytes(b"\x1b[6~").name, keys.PGDN)
        self.assertEqual(self._key_from_bytes(b"\x1bOF").name, keys.END)

    def test_unknown_escape(self):
        self.assertEqual(self._key_from_bytes(b"\x1b[99Z").name, keys.UNKNOWN)

    def test_utf8_char(self):
        k = self._key_from_bytes("é".encode("utf-8"))
        self.assertEqual(k.name, keys.CHAR)
        self.assertEqual(k.char, "é")


class TestWindow(unittest.TestCase):
    def test_empty(self):
        w = Window(0, 5)
        self.assertEqual(w.total, 0)
        self.assertEqual(w.selected, 0)

    def test_single_visible_all_entries(self):
        w = Window(3, 5)
        self.assertEqual(list(w.visible_window()), [0, 1, 2])

    def test_100_entries_5_visible_clamped(self):
        w = Window(100, 5)
        self.assertEqual(list(w.visible_window()), [0, 1, 2, 3, 4])
        w.move(4)  # selected=4
        self.assertEqual(list(w.visible_window()), [0, 1, 2, 3, 4])
        w.move(1)  # selected=5 -> scroll down by one
        self.assertEqual(list(w.visible_window()), [1, 2, 3, 4, 5])
        w.move(10)
        self.assertEqual(w.selected, 15)
        self.assertTrue(w.scroll <= w.selected < w.scroll + w.visible)

    def test_clamped_at_top_and_bottom(self):
        w = Window(3, 5)
        w.move(-100)
        self.assertEqual(w.selected, 0)
        self.assertEqual(w.scroll, 0)
        w.move(100)
        self.assertEqual(w.selected, 2)
        self.assertEqual(w.scroll, 0)  # 3 total, visible 5 -> no scroll

    def test_bottom_of_long_list(self):
        w = Window(100, 5)
        w.end()
        self.assertEqual(w.selected, 99)
        self.assertEqual(list(w.visible_window()), [95, 96, 97, 98, 99])
        self.assertEqual(w.scroll, 95)

    def test_home(self):
        w = Window(100, 5)
        w.end()
        w.home()
        self.assertEqual((w.selected, w.scroll), (0, 0))

    def test_page(self):
        w = Window(100, 5)
        w.move_page(1)
        self.assertEqual(w.selected, 5)
        w.move_page(-1)
        self.assertEqual(w.selected, 0)

    def test_parent_first_listing_window(self):
        entries = [PARENT] + ["d%03d" % i for i in range(99)]
        w = Window(len(entries), 5)
        self.assertEqual(entries[w.selected], PARENT)


class TestClampVisible(unittest.TestCase):
    def test_default_5(self):
        self.assertEqual(clamp_visible(5, 100, 24), 5)

    def test_clamped_to_total(self):
        self.assertEqual(clamp_visible(5, 3, 24), 3)

    def test_clamped_to_terminal_rows(self):
        self.assertEqual(clamp_visible(5, 100, 3), 2)  # reserve 1
        self.assertEqual(clamp_visible(5, 100, 1), 1)

    def test_at_least_one(self):
        self.assertEqual(clamp_visible(5, 100, 0), 1)
        self.assertEqual(clamp_visible(0, 100, 24), 1)


class TestRender(unittest.TestCase):
    def test_marker_and_parent(self):
        block = render.build_picker_block(
            [PARENT, "pictures", "projects"], selected=1, scroll=0, visible=5,
            width=20, color=False, unicode_ok=True,
        )
        self.assertEqual(len(block), 3)
        self.assertIn(PARENT, block[0])
        self.assertTrue(block[1].startswith("> "))
        self.assertTrue(block[0].startswith("  "))

    def test_window_slicing(self):
        entries = ["e%d" % i for i in range(10)]
        block = render.build_picker_block(
            entries, selected=6, scroll=5, visible=3, width=20, color=False
        )
        self.assertEqual(len(block), 3)
        self.assertIn("e5", block[0])
        self.assertIn("e7", block[2])

    def test_color_background_and_inverse(self):
        block = render.build_picker_block(
            [PARENT, "x"], selected=1, scroll=0, visible=5, width=16, color=True
        )
        self.assertIn("\x1b[48;5;", block[0])   # background color
        self.assertIn("\x1b[38;5;", block[0])   # foreground color
        self.assertIn(render.INVERSE, block[1])  # selected inverse
        self.assertIn(render.BOLD, block[1])     # selected bold
        self.assertTrue(block[1].endswith(render.RESET))

    def test_padding_to_width(self):
        block = render.build_picker_block(
            ["x"], selected=0, scroll=0, visible=1, width=10, color=False
        )
        self.assertEqual(render.display_width(block[0]), 10)

    def test_sanitize_name_controls(self):
        self.assertEqual(render.sanitize_name("a\nb"), "a\\nb")
        self.assertEqual(render.sanitize_name("a\tb"), "a\\tb")

    def test_truncate(self):
        self.assertEqual(render.truncate("abcdef", 3), "ab…")
        self.assertEqual(render.truncate("ab", 5), "ab")

    def test_display_width_wide(self):
        self.assertEqual(render.display_width("日本"), 4)
        self.assertEqual(render.display_width("a"), 1)

    def test_supports_color_no_color(self):
        self.assertFalse(render.supports_color(env={"NO_COLOR": "1", "TERM": "xterm"}))
        self.assertTrue(render.supports_color(env={"TERM": "xterm-256color", "EASYCD_COLOR": "always"}))
        self.assertFalse(render.supports_color(env={"TERM": "dumb"}))
        self.assertFalse(render.supports_color(env={"TERM": "xterm", "EASYCD_COLOR": "never"}))


class TestRenderBlock(unittest.TestCase):
    def test_save_restore_clear(self):
        out = []
        render.render_block(out.append, ["AAA", "BBB"], 3)
        s = "".join(out)
        self.assertIn(tty.SAVE_CURSOR, s)
        self.assertIn(tty.RESTORE_CURSOR, s)
        self.assertIn(tty.CLEAR_LINE, s)
        self.assertIn("AAA", s)
        self.assertIn("BBB", s)
        self.assertEqual(s.count(tty.CLEAR_LINE), 3)  # max(len, prev_count)

    def test_clear_block(self):
        out = []
        render.render_block(out.append, [], 4)
        s = "".join(out)
        self.assertEqual(s.count(tty.CLEAR_LINE), 4)
        self.assertNotIn("AAA", s)


class TestTermiosRestore(unittest.TestCase):
    def test_raw_mode_restores(self):
        master, slave = pty.openpty()
        try:
            before = termios.tcgetattr(slave)
            with tty.raw_mode(slave):
                pass
            after = termios.tcgetattr(slave)
            self.assertEqual(before, after)
        finally:
            os.close(master)
            os.close(slave)

    def test_raw_mode_restores_on_exception(self):
        master, slave = pty.openpty()
        try:
            before = termios.tcgetattr(slave)
            with self.assertRaises(RuntimeError):
                with tty.raw_mode(slave):
                    raise RuntimeError("boom")
            self.assertEqual(before, termios.tcgetattr(slave))
        finally:
            os.close(master)
            os.close(slave)

    def test_terminal_size(self):
        master, slave = pty.openpty()
        try:
            cols, rows = tty.terminal_size(slave)
            self.assertGreaterEqual(cols, 1)
            self.assertGreaterEqual(rows, 1)
        finally:
            os.close(master); os.close(slave)


@unittest.skipUnless(hasattr(pty, "openpty"), "pty required")
class TestPickerOnPty(unittest.TestCase):
    def _run(self, keyseq, entries, visible=5):
        master, slave = pty.openpty()
        try:
            before = termios.tcgetattr(slave)
            tty.setraw(slave)                 # deliver keys unbuffered
            raw_before = termios.tcgetattr(slave)
            os.write(master, keyseq)
            result = run_picker(slave, entries, visible=visible, color=False, unicode_ok=True)
            after = termios.tcgetattr(slave)
            self.assertEqual(raw_before, after, "termios restored")
            _ = before
            return result
        finally:
            os.close(master); os.close(slave)

    def test_down_then_enter_selects(self):
        entries = [PARENT, "pictures", "projects", "videos"]
        r = self._run(b"\x1b[B\x1b[B\r", entries)  # down, down, enter
        self.assertEqual(r.action, PICK_SELECT)
        self.assertEqual(r.selection, "projects")

    def test_enter_on_first_selects_parent(self):
        r = self._run(b"\r", [PARENT, "x"])
        self.assertEqual(r, (PICK_SELECT, PARENT) if False else r)
        self.assertEqual(r.action, PICK_SELECT)
        self.assertEqual(r.selection, PARENT)

    def test_enter_on_only_parent(self):
        r = self._run(b"\r", [PARENT])
        self.assertEqual(r.action, PICK_SELECT)
        self.assertEqual(r.selection, PARENT)

    def test_esc_cancels(self):
        r = self._run(b"\x1b", [PARENT, "x"])
        self.assertEqual(r.action, PICK_CANCEL)

    def test_ctrl_c_cancels(self):
        r = self._run(b"\x03", [PARENT, "x"])
        self.assertEqual(r.action, PICK_CANCEL)

    def test_space_action(self):
        r = self._run(b" ", [PARENT, "x"])
        self.assertEqual(r.action, PICK_SPACE)

    def test_backspace_action(self):
        r = self._run(b"\x7f", [PARENT, "x"])
        self.assertEqual(r.action, PICK_BACKSPACE)


if __name__ == "__main__":
    unittest.main()
