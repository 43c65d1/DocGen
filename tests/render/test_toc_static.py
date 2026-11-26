"""静态目录（``[toc] mode = "static"``）：条目 / 点线引导 / PAGEREF / 书签。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import E_CONFIG, DocGenError
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
DOC = "[[toc]]\n\n# 引言\n\n正文一。\n\n## 小节\n\n正文二。\n\n# 总结\n\n正文三。\n"
STATIC = '\n[toc]\nmode = "static"\n'


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, extra: str = "", markdown: str = DOC) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _toc_paragraphs(document: str) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for paragraph in re.findall(r"<w:p(?: [^>]*)?>.*?</w:p>", document, re.DOTALL):
        style = re.search(r'w:pStyle w:val="(TOC\d)"', paragraph)
        if style is None:
            continue
        texts = "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", paragraph, re.DOTALL))
        result.append((style.group(1), texts))
    return result


def test_field_mode_is_default(tmp_path: Path) -> None:
    document = _document(tmp_path)
    assert 'TOC \\o "1-9"' in document
    assert "_Toc0001" not in document


def test_static_entries_and_bookmarks(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC + '\n[document]\nheading_numbering = "chapter"\n')
    entries = _toc_paragraphs(document)
    assert [style for style, _ in entries] == ["TOC1", "TOC2", "TOC1"]
    assert entries[0][1].startswith("第一章 引言")
    assert entries[1][1].startswith("1.1 小节")
    assert entries[2][1].startswith("第二章 总结")
    bookmark_names = re.findall(r'<w:bookmarkStart[^>]*w:name="([^"]+)"', document)
    assert bookmark_names == ["_Toc0001", "_Toc0002", "_Toc0003"]
    assert document.count("PAGEREF _Toc") == 3


def test_static_tab_leader_dot(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC)
    assert 'w:leader="dot"' in document
    assert 'w:val="right"' in document


def test_static_tab_leader_none(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC + 'tab_leader = "none"\n')
    assert 'w:leader="dot"' not in document


def test_static_decimal_bakes_numbers(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC)
    entries = _toc_paragraphs(document)
    assert entries[0][1].startswith("1 引言")
    assert entries[1][1].startswith("1.1 小节")
    # static 模式下不再挂 Word 多级编号
    assert '<w:numId w:val="100"/>' not in document.split("PAGEREF")[0]


def test_levels_filter_applies_to_static(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC + "levels = 1\n")
    assert [style for style, _ in _toc_paragraphs(document)] == ["TOC1", "TOC1"]


def test_invalid_mode_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, '\n[toc]\nmode = "tree"\n')
    assert error.value.code == E_CONFIG


def test_invalid_tab_leader_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, STATIC + 'tab_leader = "wavy"\n')
    assert error.value.code == E_CONFIG


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(tmp_path, STATIC + '\n[document]\nheading_numbering = "chapter"\n')
    assert validate_with_schema(document) == []
