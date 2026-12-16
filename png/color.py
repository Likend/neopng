"""PNG 颜色类型。"""

from __future__ import annotations

from enum import Enum


class ColorType(Enum):
    """PNG IHDR 中的颜色类型字节。"""

    Gray = 0
    RGB = 2
    Indexed = 3
    grayscale_alpha = 4
    rgb_alpha = 6
