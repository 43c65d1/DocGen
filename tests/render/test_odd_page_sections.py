"""章节从奇数页开始：``[[sections]] start = "oddPage"``。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import E_SECTION_CONFIG, DocGenError
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
BODY = "# 引言\n\n正文。\n\n[[sectionbreak]]\n\n# 方法\n\n正文。\n"
A4_SECTION = '\n[[sections]]\npage.size = "A4"\n'
NEW_PAGE = A4_SECTION + '\n[[sections]]\nstart = "newPage"\n'
ODD_PAGE = A4_SECTION + '\n[[sections]]\nstart = "oddPage"\n'


def _config(tmp_path: Path, extra: str) -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, extra: str, markdown: str = BODY) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_odd_page_section_start(tmp_path: Path) -> None:
    document = _document(tmp_path, ODD_PAGE)
    assert '<w:type w:val="oddPage"/>' in document
    assert document.count("<w:sectPr") == 2


def test_default_section_start_is_new_page(tmp_path: Path) -> None:
    document = _document(tmp_path, NEW_PAGE)
    assert "oddPage" not in document


def test_even_page_and_continuous(tmp_path: Path) -> None:
    even = _document(
        tmp_path,
        '\n[[sections]]\npage.size = "A4"\n\n[[sections]]\nstart = "evenPage"\n',
    )
    assert '<w:type w:val="evenPage"/>' in even
    continuous = _document(
        tmp_path,
        '\n[[sections]]\npage.size = "A4"\n\n[[sections]]\nstart = "continuous"\n',
    )
    assert '<w:type w:val="continuous"/>' in continuous


def test_invalid_start_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, '\n[[sections]]\nstart = "leftPage"\n')
    assert error.value.code == E_SECTION_CONFIG


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(tmp_path, ODD_PAGE)
    assert validate_with_schema(document) == []
