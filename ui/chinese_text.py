"""Chinese text rendering helpers for the OpenCV preview window.

OpenCV's built-in ``putText`` cannot reliably render Chinese characters.  This
module keeps Pillow/numpy imports lazy so the pure workflow and gesture tests
still run on machines without GUI dependencies.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterable

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

BOLD_CANDIDATES = (
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
)


@lru_cache(maxsize=32)
def load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = BOLD_CANDIDATES if bold else FONT_CANDIDATES
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text(text: str, font, max_width: int, draw) -> list[str]:
    """Wrap mixed Chinese/English text by measured pixel width."""
    lines: list[str] = []
    for paragraph in str(text or "").splitlines() or [""]:
        current = ""
        for char in paragraph:
            candidate = current + char
            width = draw.textlength(candidate, font=font)
            if width <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = char
        lines.append(current)
    return lines


def draw_wrapped(
    draw,
    xy: tuple[int, int],
    text: str,
    font,
    fill: tuple[int, int, int],
    max_width: int,
    line_spacing: int = 8,
) -> int:
    x, y = xy
    line_height = font.size + line_spacing if hasattr(font, "size") else 24
    for line in wrap_text(text, font, max_width, draw):
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height
    return y


def bgr_to_pil(frame):
    import cv2
    from PIL import Image

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def pil_to_bgr(image):
    import cv2
    import numpy as np

    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def rounded_rectangle(draw, box, radius: int, fill, outline=None, width: int = 1):
    try:
        draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    except AttributeError:  # Very old Pillow versions.
        draw.rectangle(box, fill=fill, outline=outline, width=width)
