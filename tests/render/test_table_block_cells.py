"""表格内块级内容：``\\begin{tablegrid}`` 的扁平 ``\\row`` / ``\\cell`` 语法。"""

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

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BASE = 'config_version = "0.1"\n\n[math]\nengine = "plain"\n'
DOC = "\\begin{tablegrid}\n\\row header\n\\cell align=center 项目\n\\cell 说明\n\\row\n\\cell\n- 列表项 1\n- 列表项 2\n\\cell\n$$ x^2 $$\n\\row\n\\cell colspan=2\n合并单元格\n\\end{tablegrid}\n"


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
    assert table.header is True
    assert len(table.cells) == 3
    assert table.rows[0] == ["项目", "说明"]
    assert isinstance(table.cells[1][0].blocks[0], ListBlock)
    assert isinstance(table.cells[1][1].blocks[0], Formula)
    assert table.cells[2][0].colspan == 2
    assert table.cells[2][1].is_merge_continuation
    assert table.alignments[0] == "center"


def test_cell_thematic_break_is_rejected_with_hint(tmp_path: Path) -> None:
    """单元格里单独一行的 ______ 是 Markdown 分隔线：报 E4001 并给出替代写法。"""
    from docgen.validate import validate_content

    markdown = "\\begin{tablegrid}\n\\row noheader\n\\cell\n____________\n\\end{tablegrid}\n"
    errors = validate_content(parse_dfm(markdown), _config(tmp_path))
    assert [err.code for err in errors] == ["E4001"]
    assert "ThematicBreak" in errors[0].message
    assert "[______]{.样式}" in errors[0].message


def test_cell_style_rule_renders_inside_cell(tmp_path: Path) -> None:
    """[[style:...]] 在 tablegrid 单元格里生效（空段落 + 段落级装饰）。"""
    markdown = "\\begin{tablegrid}\n\\row noheader\n\\cell\n[[style:signature]]\n\\end{tablegrid}\n"
    table = _table(_document(tmp_path, markdown, extra='\n[styles.signature]\nborder = "000000"\n'))
    assert "w:pBdr" in table


def test_cell_escaped_underscores_render_as_text(tmp_path: Path) -> None:
    """转义后的下划线是字面文本，不会被当成分隔线。"""
    markdown = "\\begin{tablegrid}\n\\row noheader\n\\cell\n\\____________\n\\end{tablegrid}\n"
    table = _table(_document(tmp_path, markdown))
    assert "____________" in table


def test_cell_list_items_render_inside_cell(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert "列表项 1" in table and "列表项 2" in table
    assert table.count("ListBullet") >= 2


def test_cell_formula_renders_inside_cell(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert "x^2" in table


def test_cell_image_renders_inside_cell(tmp_path: Path) -> None:
    markdown = (
        "\\begin{tablegrid}\n\\row\n\\cell\n"
        "[[img:pics/photo.png width=2cm]]\n\\row\n\\cell 文字\n\\end{tablegrid}\n"
    )
    table = _table(_document(tmp_path, markdown))
    assert "<w:drawing" in table


def test_header_alignment_and_colspan(tmp_path: Path) -> None:
    table = _table(_document(tmp_path))
    assert '<w:gridSpan w:val="2"/>' in table
    assert '<w:jc w:val="center"/>' in table


def test_header_can_be_disabled(tmp_path: Path) -> None:
    markdown = "\\begin{tablegrid}\n\\row noheader\n\\cell a\n\\cell b\n\\end{tablegrid}\n"
    blocks = parse_dfm(markdown)
    table = blocks[0]
    assert isinstance(table, Table)
    assert table.header is False
    document = _document(tmp_path, markdown)
    assert "<w:tblHeader/>" not in document

    markdown = "\\begin{tablegrid}\n\\row noheader\n\\cell a\n\\cell b\n\\end{tablegrid}\n"
    blocks = parse_dfm(markdown)
    table = blocks[0]
    assert isinstance(table, Table)
    assert table.header is False
    document = _document(tmp_path, markdown)
    assert "<w:tblHeader/>" not in document


def test_header_only_allowed_on_first_row(tmp_path: Path) -> None:
    markdown = "\\begin{tablegrid}\n\\row\n\\cell a\n\\row header\n\\cell b\n\\end{tablegrid}\n"
    with pytest.raises(DocGenError) as error:
        parse_dfm(markdown)
    assert error.value.code == "E4001"


def test_nested_table_width_uses_twips(tmp_path: Path) -> None:
    """嵌套表宽度必须是**缇**：``cell.width`` 是 EMU，当成缇会宽 635 倍。

    635 倍宽的表格 Word 能打开，但导出 PDF 报「无法准备用于导出的文档」（实测）。
    """
    document = _document(tmp_path, NESTED)
    widths = [int(value) for value in re.findall(r'<w:tblW w:type="dxa" w:w="(\d+)"', document)]
    assert widths, "没有写 tblW"
    # A4 正文宽约 9000 缇；EMU 当成缇会写出 2880360 这种量级
    assert max(widths) <= 20000, widths


def test_stray_content_reports_syntax_error() -> None:
    markdown = "\\begin{tablegrid}\n普通段落\n\\end{tablegrid}\n"
    with pytest.raises(DocGenError) as error:
        parse_dfm(markdown)
    assert error.value.code == "E4001"


NESTED = (
    "\\begin{tablegrid}\n\\row\n\\cell 外层\n\\cell\n"
    "\\begin{tablegrid}\n\\row\n\\cell 内层\n\\cell 值\n\\end{tablegrid}\n"
    "\\end{tablegrid}\n"
)


def test_nested_tablegrid_parses() -> None:
    table = parse_dfm(NESTED)[0]
    assert isinstance(table, Table)
    inner = table.cells[0][1].blocks[0]
    assert isinstance(inner, Table)


def test_nested_table_renders_inside_cell(tmp_path: Path) -> None:
    document = _document(tmp_path, NESTED)
    assert document.count("<w:tbl>") == 2
    outer = re.search(r"<w:tbl>.*</w:tbl>", document, re.DOTALL)
    assert outer is not None
    assert "<w:tbl>" in outer.group(0).replace("<w:tbl>", "", 1)
    assert "内层" in document


def test_tgrid_alias(tmp_path: Path) -> None:
    markdown = "\\begin{tgrid}\n\\row\n\\cell A\n\\cell B\n\\end{tgrid}\n"
    table = parse_dfm(markdown)[0]
    assert isinstance(table, Table)
    assert table.rows[0] == ["A", "B"]
    assert "A" in _document(tmp_path, markdown)


def test_gfm_table_still_plain(tmp_path: Path) -> None:
    document = _document(tmp_path, "| A | B |\n|---|---|\n| 1 | 2 |\n")
    assert "A" in document and "B" in document
    assert "tablegrid" not in document
