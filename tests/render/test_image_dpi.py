"""图片缺省尺寸：按内嵌 DPI 换算物理尺寸（无 DPI 用 96，可 `[image] dpi` 覆盖）。

python-docx 把「没有分辨率信息」当 72 DPI，Word 按 96 插入——同一张图差 1/3；
这里把口径钉死，并区分「没有分辨率」与「分辨率恰好是 72」。
"""

from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from pathlib import Path

import pytest

from docgen.config import load_config
from docgen.errors import E_CONFIG, DocGenError
from docgen.media import ImageInfo, parse_image_info, read_image_info
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes

EMU_PER_INCH = 914400
BASE = 'config_version = "0.1"\n\n[math]\nengine = "plain"\n'


def _chunk(kind: bytes, body: bytes) -> bytes:
    return (
        struct.pack(">I", len(body))
        + kind
        + body
        + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    )


def png_bytes(width: int, height: int, dpi: int | None = None, unit: int = 1) -> bytes:
    """最小合法 PNG（8 位 RGB）；``dpi`` 非空时写 pHYs，``unit`` 控制其单位字节。"""
    parts = [
        b"\x89PNG\r\n\x1a\n",
        _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
    ]
    if dpi is not None:
        per_meter = round(dpi / 0.0254)
        parts.append(_chunk(b"pHYs", struct.pack(">IIB", per_meter, per_meter, unit)))
    raw = b"".join(b"\x00" + b"\x11\x22\x33" * width for _ in range(height))
    parts.append(_chunk(b"IDAT", zlib.compress(raw)))
    parts.append(_chunk(b"IEND", b""))
    return b"".join(parts)


def jpeg_bytes(width: int, height: int, dpi: int = 300, units: int = 1) -> bytes:
    """最小 JPEG 头（JFIF APP0 + SOF0 + EOI）：足够 python-docx 读宽高与密度。"""
    app0 = b"JFIF\x00" + bytes([1, 1, units]) + struct.pack(">HH", dpi, dpi) + b"\x00\x00"
    sof = bytes([8]) + struct.pack(">HH", height, width) + bytes([1, 1, 0x11, 0])
    return (
        b"\xff\xd8"
        + b"\xff\xe0"
        + struct.pack(">H", len(app0) + 2)
        + app0
        + b"\xff\xc0"
        + struct.pack(">H", len(sof) + 2)
        + sof
        + b"\xff\xd9"
    )


def exif_jpeg(width: int, height: int, dpi: int, unit: int = 2) -> bytes:
    """APP1/Exif（小端 TIFF）只含分辨率三个标签，后接 SOF0；unit=2 每英寸 / 3 每厘米。"""
    entries = 3
    ifd_size = 2 + entries * 12 + 4
    data_offset = 8 + ifd_size
    tiff = bytearray(b"II" + struct.pack("<H", 42) + struct.pack("<I", 8))
    tiff += struct.pack("<H", entries)
    tiff += struct.pack("<HHI", 0x011A, 5, 1) + struct.pack("<I", data_offset)
    tiff += struct.pack("<HHI", 0x011B, 5, 1) + struct.pack("<I", data_offset + 8)
    tiff += struct.pack("<HHI", 0x0128, 3, 1) + struct.pack("<H", unit) + b"\x00\x00"
    tiff += struct.pack("<I", 0)
    tiff += struct.pack("<II", dpi, 1) + struct.pack("<II", dpi, 1)
    body = b"Exif\x00\x00" + bytes(tiff)
    sof = bytes([8]) + struct.pack(">HH", height, width) + bytes([1, 1, 0x11, 0])
    return (
        b"\xff\xd8"
        + b"\xff\xe1"
        + struct.pack(">H", len(body) + 2)
        + body
        + b"\xff\xc0"
        + struct.pack(">H", len(sof) + 2)
        + sof
        + b"\xff\xd9"
    )


def _document(
    tmp_path: Path, markdown: str, blob: bytes, name: str = "pic.png", extra: str = ""
) -> str:
    (tmp_path / name).write_bytes(blob)
    config = tmp_path / "config.toml"
    config.write_text(BASE + extra, encoding="utf-8")
    data = render_docx_bytes(parse_dfm(markdown), load_config(config), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _extent(document: str) -> tuple[int, int]:
    match = re.search(r'<wp:extent cx="(\d+)" cy="(\d+)"', document)
    assert match is not None, document
    return int(match.group(1)), int(match.group(2))


# --------------------------------------------------------------------------
# 缺省尺寸
# --------------------------------------------------------------------------
def test_png_with_dpi_uses_physical_size(tmp_path: Path) -> None:
    """600×400 @300dpi → 2in × 1.333in（与像素数脱钩）。"""
    document = _document(tmp_path, "[[img:pic.png]]\n", png_bytes(600, 400, 300))
    width, height = _extent(document)
    # pHYs 存的是「每米」整数，300dpi 会落成 299.9994 → 允许几十 EMU 的取整差
    assert width == pytest.approx(round(600 * EMU_PER_INCH / 300), abs=10)
    assert height == pytest.approx(round(400 * EMU_PER_INCH / 300), abs=10)


def test_png_without_dpi_falls_back_to_96(tmp_path: Path) -> None:
    document = _document(tmp_path, "[[img:pic.png]]\n", png_bytes(600, 400))
    assert _extent(document) == (600 * 9525, 400 * 9525)  # 96 DPI：1px = 9525 EMU


def test_jpeg_jfif_dpi_is_used(tmp_path: Path) -> None:
    document = _document(tmp_path, "[[img:pic.jpg]]\n", jpeg_bytes(600, 400, 150), name="pic.jpg")
    expected = (round(600 * EMU_PER_INCH / 150), round(400 * EMU_PER_INCH / 150))
    assert _extent(document) == expected


def test_config_dpi_only_affects_images_without_metadata(tmp_path: Path) -> None:
    extra = "\n[image]\ndpi = 72\n"
    plain = _document(tmp_path, "[[img:pic.png]]\n", png_bytes(600, 400), extra=extra)
    tagged = _document(tmp_path, "[[img:pic.png]]\n", png_bytes(600, 400, 300), extra=extra)
    assert _extent(plain) == (600 * 12700, 400 * 12700)  # 72 DPI：1px = 12700 EMU
    width, height = _extent(tagged)
    assert width == pytest.approx(round(600 * EMU_PER_INCH / 300), abs=10)
    assert height == pytest.approx(round(400 * EMU_PER_INCH / 300), abs=10)


def test_explicit_width_wins_and_keeps_aspect(tmp_path: Path) -> None:
    document = _document(tmp_path, "[[img:pic.png width=2cm]]\n", png_bytes(600, 400, 300))
    width, height = _extent(document)
    assert abs(width - 720000) <= 2  # 2cm
    assert abs(height - 480000) <= 2  # 600:400 = 3:2


def test_invalid_config_dpi_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        _document(tmp_path, "[[img:pic.png]]\n", png_bytes(10, 10), extra="\n[image]\ndpi = 0\n")
    assert caught.value.code == E_CONFIG


# --------------------------------------------------------------------------
# 头部解析
# --------------------------------------------------------------------------
def test_parse_png_metadata() -> None:
    info = parse_image_info(png_bytes(640, 480, 300))
    assert info is not None
    assert (info.px_width, info.px_height) == (640, 480)
    assert info.dpi == pytest.approx((300.0, 300.0), abs=0.01)


def test_parse_png_without_phys_has_no_dpi() -> None:
    assert parse_image_info(png_bytes(10, 10)) == ImageInfo(10, 10, None)


def test_parse_png_unknown_unit_has_no_dpi() -> None:
    info = parse_image_info(png_bytes(10, 10, 300, unit=0))
    assert info == ImageInfo(10, 10, None)


def test_parse_jpeg_jfif_metadata() -> None:
    info = parse_image_info(jpeg_bytes(800, 600, 300))
    assert info is not None
    assert (info.px_width, info.px_height) == (800, 600)
    assert info.dpi == pytest.approx((300.0, 300.0))


def test_parse_jpeg_exif_metadata() -> None:
    info = parse_image_info(exif_jpeg(800, 600, 300))
    assert info is not None
    assert (info.px_width, info.px_height) == (800, 600)
    assert info.dpi == pytest.approx((300.0, 300.0))


def test_parse_unknown_format_returns_none() -> None:
    assert parse_image_info(b"GIF89a" + b"\x00" * 32) is None
    assert parse_image_info(b"") is None


def test_parse_truncated_png_returns_none() -> None:
    """头部被截断（chunk 长度对不上）不能抛异常，交给兜底路径。"""
    assert parse_image_info(png_bytes(10, 10)[:24]) is None


def test_parse_png_without_ihdr_returns_none() -> None:
    blob = b"\x89PNG\r\n\x1a\n" + _chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1))
    blob += _chunk(b"IEND", b"")
    assert parse_image_info(blob) is None


def test_parse_jpeg_without_sof_returns_none() -> None:
    blob = jpeg_bytes(10, 10)
    assert parse_image_info(blob[: len(blob) - 12]) is None


def test_parse_jpeg_without_density_has_no_dpi() -> None:
    """没有 APP0、只有 SOF 的 JPEG：宽高可用，密度为空。"""
    sof = bytes([8]) + struct.pack(">HH", 300, 400) + bytes([1, 1, 0x11, 0])
    blob = b"\xff\xd8" + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9"
    info = parse_image_info(blob)
    assert info == ImageInfo(400, 300, None)


def test_parse_jpeg_jfif_centimeter_units() -> None:
    info = parse_image_info(jpeg_bytes(100, 100, 118, units=2))
    assert info is not None
    assert info.dpi == pytest.approx((299.72, 299.72))


def test_parse_jpeg_exif_centimeter_units() -> None:
    info = parse_image_info(exif_jpeg(100, 100, 118, unit=3))
    assert info is not None
    assert info.dpi == pytest.approx((299.72, 299.72))


def test_read_image_info_missing_file_returns_none(tmp_path: Path) -> None:
    assert read_image_info(tmp_path / "none.png") is None
