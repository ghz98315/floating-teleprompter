# -*- coding: utf-8 -*-
"""快捷键解析与校验单元测试（纯逻辑部分）。"""
import unittest

from core.shortcut_manager import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    canonical_hotkey,
    parse_hotkey,
    validate_hotkey,
)


class TestHotkeyParsing(unittest.TestCase):
    def test_default_hotkeys_parse(self):
        self.assertEqual(parse_hotkey("F8"), (0, 0x77))
        self.assertEqual(parse_hotkey("F9"), (0, 0x78))
        self.assertEqual(parse_hotkey("F10"), (0, 0x79))
        self.assertEqual(parse_hotkey("Ctrl+Up"), (MOD_CONTROL, 0x26))
        self.assertEqual(parse_hotkey("Ctrl+Down"), (MOD_CONTROL, 0x28))

    def test_canonicalization(self):
        self.assertEqual(canonical_hotkey("ctrl+up"), "Ctrl+Up")
        self.assertEqual(canonical_hotkey("shift + control + f1"), "Ctrl+Shift+F1")
        self.assertEqual(canonical_hotkey("alt+pageup"), "Alt+PageUp")
        self.assertEqual(canonical_hotkey("meta+a"), "Win+A")
        self.assertEqual(canonical_hotkey("ctrl+pgdown"), "Ctrl+PageDown")
        self.assertEqual(canonical_hotkey("f24"), "F24")
        self.assertEqual(canonical_hotkey("Control+Alt+Shift+Windows+Space"), "Ctrl+Alt+Shift+Win+Space")

    def test_invalid(self):
        for bad in ("", "   ", "Ctrl+", "+F8", "Foo", "Ctrl+A+B", "F25", "F0", "Ctrl+?", "Ctrl+Ctrl"):
            self.assertIsNone(canonical_hotkey(bad), bad)
        self.assertIsNone(parse_hotkey(None))  # type: ignore[arg-type]

    def test_validation_requires_modifier_for_printable_keys(self):
        self.assertEqual(validate_hotkey("F8")[0], True)
        self.assertEqual(validate_hotkey("Ctrl+Up")[0], True)
        self.assertEqual(validate_hotkey("Alt+Space")[0], True)
        self.assertEqual(validate_hotkey("Ctrl+Shift+A")[0], True)
        self.assertEqual(validate_hotkey("Win+Up")[0], False)
        self.assertEqual(validate_hotkey("Shift+Up")[0], False)
        self.assertEqual(validate_hotkey("A")[0], False)


if __name__ == "__main__":
    unittest.main()
