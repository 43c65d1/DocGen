"""封面独立页面设置 + 逐块 ``valign``（封面 / 声明页）。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import E_SECTION_CONFIG, DocGenError
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
SECTIONS = '\n[[sections]]\npage.size = "A4"\n'
COVER = "\\begin{cover}\n[封面]{.cover_title}\n\\end{cover}\n\n# 引言\n\n正文。\n"


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, markdown: str = COVER, extra: str = SECTIONS) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _sections(document: str) -> list[str]:
    return re.findall(r"<w:sectPr>.*?</w:sectPr>", document, re.DOTALL)


def test_default_cover_is_centered_and_same_page(tmp_path: Path) -> None:
    document = _document(tmp_path)
    sections = _sections(document)
    assert len(sections) == 2
    assert '<w:vAlign w:val="center"/>' in sections[0]
    assert 'w:w="11906" w:h="16838"' in sections[0]
    assert sections[0].split("<w:pgSz")[1][:60] == sections[1].split("<w:pgSz")[1][:60]


def test_block_valign_top(tmp_path: Path) -> None:
    markdown = COVER.replace("\\begin{cover}", "\\begin{cover valign=top}")
    document = _document(tmp_path, markdown)
    assert '<w:vAlign w:val="top"/>' in _sections(document)[0]


def test_block_page_size_and_margin(tmp_path: Path) -> None:
    markdown = "\\begin{cover page=B5 margin=3cm}\n[封面]{.cover_title}\n\\end{cover}\n\n# 引言\n"
    section = _sections(_document(tmp_path, markdown))[0]
    assert 'w:w="9978" w:h="14173"' in section
    assert 'w:top="1701" w:right="1701" w:bottom="1701" w:left="1701"' in section


def test_config_page_overrides(tmp_path: Path) -> None:
    extra = SECTIONS + '\n[cover]\nvalign = "top"\npage.size = "B5"\npage.margin = "2cm"\n'
    section = _sections(_document(tmp_path, extra=extra))[0]
    assert '<w:vAlign w:val="top"/>' in section
    assert 'w:w="9978" w:h="14173"' in section
    assert 'w:top="1134" w:right="1134"' in section


def test_two_covers_keep_distinct_settings(tmp_path: Path) -> None:
    markdown = (
        "\\begin{cover page=B5 margin=3cm}\n封面\n\\end{cover}\n\n"
        "\\begin{cover valign=top}\n声明页\n\\end{cover}\n\n# 引言\n"
    )
    sections = _sections(_document(tmp_path, markdown))
    assert len(sections) == 3
    assert 'w:w="9978"' in sections[0] and 'w:top="1701"' in sections[0]
    assert 'w:w="11906"' in sections[1] and '<w:vAlign w:val="top"/>' in sections[1]


def test_landscape_cover_swaps_dimensions(tmp_path: Path) -> None:
    markdown = "\\begin{cover orientation=landscape}\n封面\n\\end{cover}\n\n# 引言\n"
    section = _sections(_document(tmp_path, markdown))[0]
    assert 'w:w="16838" w:h="11906"' in section
    assert 'w:orient="landscape"' in section


def test_invalid_page_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, "\\begin{cover page=A9}\n封面\n\\end{cover}\n")
    assert error.value.code == E_SECTION_CONFIG


def test_invalid_valign_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, "\\begin{cover valign=middle}\n封面\n\\end{cover}\n")
    assert error.value.code == "E5001"


def test_document_passes_schema(tmp_path: Path) -> None:
    markdown = "\\begin{cover page=B5 margin=3cm valign=top}\n封面\n\\end{cover}\n\n# 引言\n"
    assert validate_with_schema(_document(tmp_path, markdown)) == []
