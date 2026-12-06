"""图片元数据：像素尺寸与内嵌分辨率（DPI）。

只解析 PNG / JPEG 的头部，不引第三方图像库：

- PNG：``IHDR`` 给宽高，``pHYs`` 给每米像素（``unit = 1`` 才是「每米」）；
- JPEG：``SOFn`` 给宽高，``APP0/JFIF`` 或 ``APP1/Exif`` 给密度（每英寸或每厘米）。

为什么要自己解析：python-docx 的 ``Image.width`` 把「文件里没有分辨率信息」当成
72 DPI，而 Word 插入无分辨率图片按 96 DPI（屏幕口径）——同一张图会比在 Word 里大
约 1/3。这里能分清「没有分辨率」与「分辨率就是 72」，缺省值交给调用方
（``[image] dpi``，默认 96）。

其它格式（GIF / BMP / TIFF / SVG / WebP）返回 ``None``，调用方保持原有行为。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

__all__ = ["EMU_PER_INCH", "ImageInfo", "parse_image_info", "read_image_info"]

#: 1 英寸 = 914400 EMU（与 python-docx 的 ``Length`` 同一口径）
EMU_PER_INCH = 914400

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SOI = b"\xff\xd8"
#: 1 英寸 = 2.54 厘米；PNG 的 pHYs 用「每米」，Exif 的 ResolutionUnit=3 用「每厘米」
_CM_PER_INCH = 2.54

#: SOFn 标记（帧头，带宽高）；排除 DHT(0xC4) / JPG(0xC8) / DAC(0xCC)
_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


@dataclass(frozen=True)
class ImageInfo:
    """PNG / JPEG 的最小元数据。``dpi`` 为 ``None`` 表示文件里没有分辨率信息。"""

    px_width: int
    px_height: int
    dpi: tuple[float, float] | None = None


def read_image_info(path: Path) -> ImageInfo | None:
    """读文件并解析；不认识的格式或读不出来返回 ``None``（调用方按老路处理）。"""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return parse_image_info(data)


def parse_image_info(data: bytes) -> ImageInfo | None:
    """按文件头分派；只认 PNG / JPEG。"""
    if data.startswith(_PNG_SIGNATURE):
        return _png_info(data)
    if data.startswith(_JPEG_SOI):
        return _jpeg_info(data)
    return None


def _png_info(data: bytes) -> ImageInfo | None:
    """遍历 chunk：``IHDR`` 拿宽高，``pHYs`` 拿每米像素。"""
    offset = len(_PNG_SIGNATURE)
    size: tuple[int, int] | None = None
    dpi: tuple[float, float] | None = None
    while offset + 8 <= len(data):
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        kind = data[offset + 4 : offset + 8]
        body = data[offset + 8 : offset + 8 + length]
        if len(body) != length:
            return None
        if kind == b"IHDR" and len(body) >= 8:
            width, height = struct.unpack(">II", body[:8])
            size = (width, height)
        elif kind == b"pHYs" and len(body) >= 9:
            per_meter_x, per_meter_y, unit = struct.unpack(">IIB", body[:9])
            if unit == 1 and per_meter_x and per_meter_y:
                dpi = (
                    per_meter_x * _CM_PER_INCH / 100.0,
                    per_meter_y * _CM_PER_INCH / 100.0,
                )
        if kind == b"IEND":
            break
        offset += length + 12  # 长度(4) + 类型(4) + CRC(4)
    if size is None:
        return None
    return ImageInfo(size[0], size[1], dpi)


def _jpeg_info(data: bytes) -> ImageInfo | None:
    """扫描头部标记：``SOFn`` 拿宽高，``APP0/JFIF`` / ``APP1/Exif`` 拿密度。"""
    offset = 2
    size: tuple[int, int] | None = None
    dpi: tuple[float, float] | None = None
    while offset + 4 <= len(data):
        if data[offset] != 0xFF:
            return None
        marker = data[offset + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            offset += 2
            continue
        (length,) = struct.unpack(">H", data[offset + 2 : offset + 4])
        if length < 2:
            return None
        body = data[offset + 4 : offset + 2 + length]
        if marker == 0xE0 and body.startswith(b"JFIF\x00") and dpi is None:
            dpi = _jfif_dpi(body)
        elif marker == 0xE1 and body.startswith(b"Exif\x00\x00") and dpi is None:
            dpi = _exif_dpi(body[6:])
        elif marker in _SOF_MARKERS and len(body) >= 5:
            height, width = struct.unpack(">HH", body[1:5])
            size = (width, height)
        if marker == 0xDA:  # 扫描数据开始，头部结束
            break
        offset += 2 + length
    if size is None:
        return None
    return ImageInfo(size[0], size[1], dpi)


def _jfif_dpi(body: bytes) -> tuple[float, float] | None:
    """JFIF 的 ``units``：0 = 只给宽高比，1 = 每英寸，2 = 每厘米。"""
    if len(body) < 12:
        return None
    unit = body[7]
    (x,) = struct.unpack(">H", body[8:10])
    (y,) = struct.unpack(">H", body[10:12])
    if not x or not y:
        return None
    if unit == 1:
        return (float(x), float(y))
    if unit == 2:
        return (x * _CM_PER_INCH, y * _CM_PER_INCH)
    return None


def _exif_dpi(tiff: bytes) -> tuple[float, float] | None:
    """Exif：读 IFD0 的 XResolution(0x011A) / YResolution(0x011B) / ResolutionUnit(0x0128)。"""
    if len(tiff) < 8:
        return None
    if tiff[:2] == b"II":
        endian = "<"
    elif tiff[:2] == b"MM":
        endian = ">"
    else:
        return None
    (magic,) = struct.unpack(endian + "H", tiff[2:4])
    if magic != 42:
        return None
    (ifd,) = struct.unpack(endian + "I", tiff[4:8])
    if ifd + 2 > len(tiff):
        return None
    (count,) = struct.unpack(endian + "H", tiff[ifd : ifd + 2])
    resolutions: dict[int, float] = {}
    unit = 2
    for index in range(count):
        entry = ifd + 2 + index * 12
        if entry + 12 > len(tiff):
            return None
        tag, kind, number = struct.unpack(endian + "HHI", tiff[entry : entry + 8])
        if kind == 3:  # SHORT：值内联在后 4 字节
            if tag == 0x0128:
                (unit,) = struct.unpack(endian + "H", tiff[entry + 8 : entry + 10])
            continue
        if kind != 5 or number < 1:  # RATIONAL：值是指向 8 字节的偏移
            continue
        (pointer,) = struct.unpack(endian + "I", tiff[entry + 8 : entry + 12])
        if pointer + 8 > len(tiff):
            continue
        numerator, denominator = struct.unpack(endian + "II", tiff[pointer : pointer + 8])
        if denominator and tag in (0x011A, 0x011B):
            resolutions[tag] = numerator / denominator
    x = resolutions.get(0x011A)
    y = resolutions.get(0x011B, x)
    if x is None or y is None:
        return None
    if unit == 2:
        return (x, y)
    if unit == 3:
        return (x * _CM_PER_INCH, y * _CM_PER_INCH)
    return None
