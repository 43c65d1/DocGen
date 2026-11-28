"""页眉章标题（STYLEREF）+ 页脚页码/总页数（PAGE / NUMPAGES）。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from docgen.config import Config, load_config
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
DOC = "# 引言\n\n正文。\n"
FULL_CONFIG = (
    '\n[[sections]]\nheader.text = "{chapter}"\nfooter.text = "第 {page} 页 共 {pages} 页"\n'
)


def _config(tmp_path: Path, extra: str) -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _parts(tmp_path: Path, extra: str) -> dict[str, str]:
    data = render_docx_bytes(parse_dfm(DOC), _config(tmp_path, extra), base_dir=tmp_path)
    parts: dict[str, str] = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.startswith(("word/header", "word/footer")):
                parts[name] = archive.read(name).decode("utf-8")
    return parts


def _instr(xml: str) -> list[str]:
    return [text.strip() for text in re.findall(r"<w:instrText[^>]*>(.*?)</w:instrText>", xml)]


def _text(xml: str) -> str:
    return "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", xml, re.DOTALL))


def test_header_chapter_and_footer_page_tokens(tmp_path: Path) -> None:
    parts = _parts(tmp_path, FULL_CONFIG)
    header = parts["word/header1.xml"]
    footer = parts["word/footer1.xml"]
    assert _instr(header) == ["STYLEREF 1 \\* MERGEFORMAT"]
    assert _instr(footer) == ["PAGE", "NUMPAGES"]
    assert _text(footer) == "第 1 页 共 1 页"


def test_legacy_page_token_still_works(tmp_path: Path) -> None:
    parts = _parts(tmp_path, '\n[[sections]]\nfooter.text = "第 PAGE 页"\n')
    footer = parts["word/footer1.xml"]
    assert _instr(footer) == ["PAGE"]
    assert "NUMPAGES" not in footer
    assert _text(footer) == "第 1 页"


def test_numpages_legacy_token(tmp_path: Path) -> None:
    parts = _parts(tmp_path, '\n[[sections]]\nfooter.text = "NUMPAGES 页"\n')
    footer = parts["word/footer1.xml"]
    assert _instr(footer) == ["NUMPAGES"]
    assert _text(footer) == "1 页"


def test_styleref_alias(tmp_path: Path) -> None:
    parts = _parts(tmp_path, '\n[[sections]]\nheader.text = "STYLEREF"\n')
    assert _instr(parts["word/header1.xml"]) == ["STYLEREF 1 \\* MERGEFORMAT"]


def test_text_without_tokens_has_no_fields(tmp_path: Path) -> None:
    parts = _parts(tmp_path, '\n[[sections]]\nheader.text = "XX大学学位论文"\n')
    header = parts["word/header1.xml"]
    assert _instr(header) == []
    assert _text(header) == "XX大学学位论文"


def test_header_footer_parts_pass_schema(tmp_path: Path) -> None:
    parts = _parts(tmp_path, FULL_CONFIG)
    for xml in parts.values():
        # 页眉/页脚部件带 mc:Ignorable（兼容性属性），ECMA schema 不认它
        cleaned = re.sub(r' mc:Ignorable="[^"]*"', "", xml)
        assert validate_with_schema(cleaned) == []


def _jc(xml: str) -> list[str]:
    return re.findall(r'<w:jc w:val="([^"]+)"', xml)


ODD_EVEN_ALIGN = (
    "\n[[sections]]\n"
    'footer.text = "第 PAGE 页"\n'
    'footer.odd.alignment = "right"\n'
    'footer.even.text = "第 PAGE 页"\n'
    'footer.even.alignment = "left"\n'
    'header.text = "页眉"\n'
    'header.odd.alignment = "right"\n'
    'header.even.text = "偶页眉"\n'
    'header.even.alignment = "left"\n'
)


def test_odd_even_header_footer_alignment(tmp_path: Path) -> None:
    parts = _parts(tmp_path, ODD_EVEN_ALIGN)
    assert _jc(parts["word/footer1.xml"]) == ["right"]
    assert _jc(parts["word/footer2.xml"]) == ["left"]
    assert _jc(parts["word/header1.xml"]) == ["right"]
    assert _jc(parts["word/header2.xml"]) == ["left"]
