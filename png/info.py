"""PNG 图片的解析与重建。

从 PNG 字节中提取嵌入 PDF 所需的元数据（宽高、位深、颜色类型、调色板、
ICC 配置）与像素数据（IDAT），也可以反过来把这些字段重新打包为 PNG 字节。
"""

from __future__ import annotations

import struct
from io import BytesIO
from typing import Literal, cast

from .chunk import PngChunk
from .color import ColorType


class PngInfo:
    """从 PNG 中解析出的核心信息。"""

    def __init__(
        self,
        idat: bytes,
        width: int,
        height: int,
        bit_depth: Literal[1, 2, 4, 8, 16],
        colortype: ColorType,
        plte: bytes | None = None,
        iccp: bytes | None = None,
    ):
        self.idat = idat
        self.width = width
        self.height = height
        self.bit_depth = bit_depth
        self.colortype = colortype
        self.plte = plte
        self.iccp = iccp

    def create_png(self) -> bytes:
        """用当前字段重建 PNG 字节流。"""
        header = b"\x89PNG\r\n\x1a\n"
        buffer = BytesIO()
        buffer.write(header)

        ihdr = PngChunk(
            b"IHDR",
            struct.pack(
                ">IIBBBBB",
                self.width,  # Width
                self.height,  # Height
                self.bit_depth,  # Bit depth
                self.colortype.value,  # Color type
                0,  # Compression method
                0,  # Filter method
                0,  # Interlace method
            ),
        ).to_bytes()
        buffer.write(ihdr)

        if self.plte is not None:
            buffer.write(PngChunk(b"PLTE", self.plte).to_bytes())

        if self.iccp is not None:
            buffer.write(PngChunk(b"iCCP", self.iccp).to_bytes())

        buffer.write(PngChunk(b"IDAT", self.idat).to_bytes())
        buffer.write(b"\x00\x00\x00\x00IEND\xaeB`\x82")
        return buffer.getvalue()

    @staticmethod
    def from_png(png_data: bytes) -> PngInfo | None:
        """从 PNG 字节中解析出 :class:`PngInfo`，非 PNG 时返回 ``None``。"""
        offset = 8  # 跳过 PNG 文件头
        idat = b""
        width: int | None = None
        height: int | None = None
        bit_depth: Literal[1, 2, 4, 8, 16] | None = None
        colortype: ColorType | None = None
        plte: bytes | None = None
        iccp: bytes | None = None

        while offset < len(png_data):
            (chunk_length,) = struct.unpack_from(">I", png_data, offset)
            chunk_type = png_data[offset + 4 : offset + 8]
            offset += 8

            if chunk_type == b"IEND":
                break
            if chunk_type == b"IDAT":
                idat += png_data[offset : offset + chunk_length]
            elif chunk_type == b"IHDR":
                width, height, raw_bit_depth, raw_color, _, _, _ = struct.unpack_from(
                    ">IIBBBBB", png_data, offset
                )
                bit_depth = cast(Literal[1, 2, 4, 8, 16], raw_bit_depth)
                colortype = ColorType(raw_color)
            elif chunk_type == b"PLTE":
                plte = png_data[offset : offset + chunk_length]
            elif chunk_type == b"iCCP":
                iccp = png_data[offset : offset + chunk_length]

            offset += chunk_length + 4  # 跳过 CRC
        else:
            return None

        if (
            width is not None
            and height is not None
            and bit_depth is not None
            and colortype is not None
        ):
            return PngInfo(idat, width, height, bit_depth, colortype, plte, iccp)
        return None
