from __future__ import annotations

import unittest

from ui.widgets import button_row, find_button


class WidgetLayoutTest(unittest.TestCase):
    def test_button_row_has_equal_width_and_gaps(self) -> None:
        buttons = button_row(
            [("a", "上一步"), ("d", "下一步"), (13, "完成")],
            x=48,
            y=594,
            width=832,
            height=40,
            gap=8,
        )

        self.assertEqual([b.label for b in buttons], ["上一步", "下一步", "完成"])
        self.assertEqual(buttons[0].rect[0], 48)
        self.assertEqual(buttons[0].rect[1], 594)
        self.assertEqual(buttons[0].rect[3], 634)
        self.assertEqual(buttons[1].rect[0] - buttons[0].rect[2], 8)
        self.assertEqual(buttons[2].rect[2], 880)

    def test_find_button_uses_top_most_hit(self) -> None:
        buttons = button_row([("a", "A"), ("b", "B")], 0, 0, 100, 40, gap=0)

        self.assertIsNone(find_button(buttons, -1, 20))
        self.assertEqual(find_button(buttons, 10, 20).key, "a")
        self.assertEqual(find_button(buttons, 60, 20).key, "b")
        self.assertIsNone(find_button(buttons, 10, 80))


if __name__ == "__main__":
    unittest.main()
