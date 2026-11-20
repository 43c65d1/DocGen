"""表格内块级内容：``\\begin{tablegrid}`` 的结构化单元格。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import DocGenError
from docgen.ir import Formula, ListBlock, Table
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes

FIXTURES = Path(__file__).parent / "fixtures"
BASE = 'config_version = "0.1"\n\n[math]\nengine = "plain"\n'
DOC = "\\begin{tablegrid}\n\\begin{header}\n\\begin{cell align=center}\n项目\n\\end{cell}\n\\begin{cell}\n说明\n\\end{cell}\n\\end{header}\n\\begin{row}\n\\begin{cell}\n- 列表项 1\n- 列表项 2\n\\end{cell}\n\\begin{cell}\n$$ x^2 $$\n\\end{cell}\n\\end{row}\n\\begin{row}\n\\begin{cell colspan=2}\n合并单元格\n\\end{cell}\n\\end{row}\n\\end{tablegrid}\n"


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, markdown: str = DOC, extra: str = "") -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=FIXTURES)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _table(document: str) -> str:
    match = re.search(r"<w:tbl>.*?</w:tbl>", document, re.DOTALL)
    assert match is not None
    return match.group(0)


def test_parse_tablegrid() -> None:
    blocks = parse_dfm(DOC)
    table = blocks[0]
    assert isinstance(table, Table)
    assert len(table.cells) == 3
    assert table.rows[0] == ["项目", "说明"]
    assert isinstance(table.cells[1][0].blocks[0], ListBlock)
    assert isinstance(table.cells[1][1].blocks[0], Formula)
    assert table.cells[2][0].colspan == 2
    assert table.cells[2][1].is_merge_continuation
    assert table.alignments[0] == "center"


def test_cell_list_items_render_inside_cell(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert "列表项 1" in table and "列表项 2" in table
    assert table.count("ListBullet") >= 2


def test_cell_formula_renders_inside_cell(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert "x^2" in table


def test_cell_image_renders_inside_cell(tmp_path: Path) -> None:
    markdown = (
        "\\begin{tablegrid}\n\\begin{row}\n\\begin{cell}\n"
        "[[img:pics/photo.png width=2cm]]\n\\end{cell}\n"
        "\\end{row}\n\\end{tablegrid}\n"
    )
    table = _table(_document(tmp_path, markdown))
    assert "<w:drawing" in table


def test_header_alignment_and_colspan(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert '<w:gridSpan w:val="2"/>' in table
    assert '<w:jc w:val="center"/>' in table


def test_stray_content_reports_syntax_error(tmp_path: Path) -> None:
    markdown = "\\begin{tablegrid}\n普通段落\n\\end{tablegrid}\n"
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, markdown)
    assert error.value.code == "E4001"


def test_nested_tablegrid_reports_syntax_error(tmp_path: Path) -> None:
    markdown = (
        "\\begin{tablegrid}\n\\begin{row}\n\\begin{cell}\n"
        "\\begin{tablegrid}\n\\end{tablegrid}\n"
        "\\end{cell}\n\\end{row}\n\\end{tablegrid}\n"
    )
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, markdown)
    assert error.value.code == "E4001"


def test_gfm_table_still_plain(tmp_path: Path) -> None:
    document = _document(tmp_path, "| A | B |\n|---|---|\n| 1 | 2 |\n")
    assert "A" in document and "B" in document
    assert "tablegrid" not in document
