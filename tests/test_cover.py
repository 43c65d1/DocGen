"""封面模板：``\\begin{cover}``（单独成页，默认页面垂直居中）。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import DocGenError
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
DOC = """\
\\begin{cover}
封面标题
\\end{cover}

# 第一章

正文。
"""


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, extra: str = "", markdown: str = DOC) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_cover_is_own_centered_section(tmp_path: Path) -> None:
    document = _document(tmp_path)
    assert "封面标题" in document
    assert document.count("<w:sectPr") == 2  # 封面节 + 文档末节
    cover_break = re.search(r"<w:pPr><w:sectPr>.*?</w:sectPr></w:pPr>", document, re.DOTALL)
    assert cover_break is not None
    assert '<w:vAlign w:val="center"/>' in cover_break.group(0)
    # 封面内容在节断点前，正文在断点后
    assert document.index("封面标题") < document.index("<w:sectPr")
    assert document.index("正文。") > document.index("</w:sectPr>")


def test_cover_page_geometry_is_inherited(tmp_path: Path) -> None:
    document = _document(tmp_path)
    cover_break = re.search(r"<w:pPr><w:sectPr>.*?</w:sectPr></w:pPr>", document, re.DOTALL)
    assert cover_break is not None
    assert "<w:pgSz" in cover_break.group(0)
    assert "<w:pgMar" in cover_break.group(0)


def test_cover_valign_top_uses_section_break(tmp_path: Path) -> None:
    document = _document(tmp_path, '\n[cover]\nvalign = "top"\n')
    # 封面块统一用分节：valign=top 时也是独立一节（页面不居中）
    assert '<w:br w:type="page"/>' not in document
    assert document.count("<w:sectPr") == 2
    assert '<w:vAlign w:val="top"/>' in document
    assert '<w:vAlign w:val="center"/>' not in document


def test_cover_document_passes_schema(tmp_path: Path) -> None:
    assert validate_with_schema(_document(tmp_path)) == []


def test_without_cover_there_is_one_section(tmp_path: Path) -> None:
    document = _document(tmp_path, markdown="正文。\n")
    assert document.count("<w:sectPr") == 1


def test_invalid_cover_valign_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, '\n[cover]\nvalign = "middle"\n')
    assert error.value.code == "E5001"
