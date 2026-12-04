"""图片裁剪：``[[img:path crop=...]]`` → ``a:srcRect``。

裁剪值是**原图每边被裁掉的百分比**，写进 ``a:srcRect`` 时换算成 1/1000 百分比
（10% → 10000）；标记写法与 CSS 简写一致：一个值 = 四边相同，四个值 = 上右下左。
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import DocGenError
from docgen.ir import ImageBlock
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

BASE = """\
config_version = "0.1"

[image]
width = "4cm"
align = "center"

[math]
engine = "plain"
"""


def _config(tmp_path: Path, extra: str = BASE) -> Config:
    path = tmp_path / "config.toml"
    path.write_text(extra, encoding="utf-8")
    return load_config(path)


def _document_xml(tmp_path: Path, markdown: str, extra: str = BASE) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=FIXTURES)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _rect(document: str) -> str:
    match = re.search(r"<a:srcRect[^>]*/>", document)
    assert match is not None, "没有生成 a:srcRect"
    return match.group(0)


def _attr(rect: str, name: str) -> int:
    match = re.search(rf'{name}="(\d+)"', rect)
    assert match is not None, f"srcRect 缺少 {name}"
    return int(match.group(1))


# --------------------------------------------------------------------------
# 解析：属性进 IR
# --------------------------------------------------------------------------
def test_crop_attribute_lands_in_ir() -> None:
    blocks = parse_dfm("[[img:pics/photo.png crop=10,5,10,5]]\n")
    assert isinstance(blocks[0], ImageBlock)
    assert blocks[0].crop == "10,5,10,5"


def test_crop_is_empty_by_default() -> None:
    blocks = parse_dfm("[[img:pics/photo.png width=2cm]]\n")
    assert isinstance(blocks[0], ImageBlock)
    assert blocks[0].crop == ""


# --------------------------------------------------------------------------
# 渲染：四种写法
# --------------------------------------------------------------------------
def test_no_crop_has_no_src_rect(tmp_path: Path) -> None:
    document = _document_xml(tmp_path, "[[img:pics/photo.png width=2cm]]\n")
    assert "a:srcRect" not in document


def test_uniform_crop_applies_to_all_edges(tmp_path: Path) -> None:
    """``crop=10`` = 四边各裁 10%（10000）。"""
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=10]]\n")
    rect = _rect(document)
    assert (_attr(rect, "l"), _attr(rect, "t"), _attr(rect, "r"), _attr(rect, "b")) == (
        10000,
        10000,
        10000,
        10000,
    )


def test_four_values_follow_top_right_bottom_left_order(tmp_path: Path) -> None:
    """``crop=10,5,20,15`` → 上 10%、右 5%、下 20%、左 15%。"""
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=10,5,20,15]]\n")
    rect = _rect(document)
    assert _attr(rect, "t") == 10000
    assert _attr(rect, "r") == 5000
    assert _attr(rect, "b") == 20000
    assert _attr(rect, "l") == 15000


def test_percent_sign_is_accepted(tmp_path: Path) -> None:
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=10%]]\n")
    assert _attr(_rect(document), "l") == 10000


def test_fractional_percent_is_rounded_to_thousandths(tmp_path: Path) -> None:
    """12.5% → 12500（1/1000 百分比）。"""
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=12.5]]\n")
    assert _attr(_rect(document), "t") == 12500


def test_src_rect_sits_between_blip_and_stretch(tmp_path: Path) -> None:
    """``a:srcRect`` 必须在 ``a:blip`` 之后、``a:stretch`` 之前（schema 顺序）。"""
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=10]]\n")
    fill = re.search(r"<pic:blipFill[^>]*>.*?</pic:blipFill>", document, re.DOTALL)
    assert fill is not None
    order = [name for name in ("a:blip", "a:srcRect", "a:stretch") if name in fill.group(0)]
    assert order == ["a:blip", "a:srcRect", "a:stretch"]


def test_floating_image_keeps_crop(tmp_path: Path) -> None:
    """浮动图片（``wp:anchor``）同样保留裁剪。"""
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=10 wrap=square]]\n")
    assert "<wp:anchor" in document
    assert _attr(_rect(document), "l") == 10000


# --------------------------------------------------------------------------
# config 默认值与标记优先级
# --------------------------------------------------------------------------
def test_config_crop_is_default(tmp_path: Path) -> None:
    extra = BASE.replace('width = "4cm"', 'width = "4cm"\ncrop = "20"')
    document = _document_xml(tmp_path, "[[img:pics/photo.png]]\n", extra)
    assert _attr(_rect(document), "l") == 20000


def test_marker_overrides_config_crop(tmp_path: Path) -> None:
    extra = BASE.replace('width = "4cm"', 'width = "4cm"\ncrop = "20"')
    document = _document_xml(tmp_path, "[[img:pics/photo.png crop=5]]\n", extra)
    assert _attr(_rect(document), "l") == 5000


# --------------------------------------------------------------------------
# 非法值：报 E5001，不静默
# --------------------------------------------------------------------------
def test_two_values_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        _document_xml(tmp_path, "[[img:pics/photo.png crop=10,5]]\n")
    assert caught.value.code == "E5001"


def test_non_numeric_value_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        _document_xml(tmp_path, "[[img:pics/photo.png crop=lots]]\n")
    assert caught.value.code == "E5001"


def test_out_of_range_value_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        _document_xml(tmp_path, "[[img:pics/photo.png crop=120]]\n")
    assert caught.value.code == "E5001"


def test_opposite_edges_summing_to_hundred_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        _document_xml(tmp_path, "[[img:pics/photo.png crop=50,0,60,0]]\n")
    assert caught.value.code == "E5001"
