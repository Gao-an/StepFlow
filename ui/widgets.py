"""Small UI-independent widget geometry helpers.

The OpenCV window is immediate-mode: each frame draws rectangles and text.
Keeping button geometry and hit testing here makes mouse fallback behavior
unit-testable without creating a window.
"""

from __future__ import annotations

from dataclasses import dataclass


Rect = tuple[int, int, int, int]


@dataclass(frozen=True)
class Button:
    key: int | str
    label: str
    rect: Rect
    enabled: bool = True

    def contains(self, x: int, y: int) -> bool:
        x1, y1, x2, y2 = self.rect
        return x1 <= x <= x2 and y1 <= y <= y2


def button_row(
    specs: list[tuple[int | str, str]],
    x: int,
    y: int,
    width: int,
    height: int = 44,
    gap: int = 8,
) -> list[Button]:
    """Lay out equally sized buttons inside ``width``."""
    if not specs:
        return []
    button_width = (width - gap * (len(specs) - 1)) // len(specs)
    buttons: list[Button] = []
    for index, (key, label) in enumerate(specs):
        left = x + index * (button_width + gap)
        rect = (left, y, left + button_width, y + height)
        buttons.append(Button(key=key, label=label, rect=rect))
    return buttons


def find_button(buttons: list[Button], x: int, y: int) -> Button | None:
    """Return the top-most enabled button at the given coordinates."""
    for button in reversed(buttons):
        if button.enabled and button.contains(x, y):
            return button
    return None
