"""段落边框 / 底纹 + ``[[style:名称]]``（空段落样式）。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import Config, load_config
from docgen.errors import E_UNKNOWN_STYLE, DocGenError
from docgen.ir import StyleRule
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema
from docgen.validate import validate_content

BASE = 'config_version = "0.1"\n'


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, extra: str = "", markdown: str = "[[style:rule]]\n") -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_parse_style_rule_marker() -> None:
    blocks = parse_dfm("[[style:rule]]\n")
    assert isinstance(blocks[0], StyleRule)
    assert blocks[0].style_name == "rule"


def test_bottom_border_on_empty_paragraph(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.rule]\nborder.bottom = { style = "double", size = "1.5pt", color = "000000" }\n',
    )
    assert "<w:pBdr>" in document
    assert '<w:bottom w:val="double" w:sz="12" w:space="4" w:color="000000"/>' in document
    assert "rule" not in document  # 标记本身不渲染文字


def test_string_border_means_four_sides(tmp_path: Path) -> None:
    document = _document(tmp_path, '\n[styles.rule]\nborder = "CCCCCC"\n')
    for edge in ("top", "left", "bottom", "right"):
        assert f'<w:{edge} w:val="single" w:sz="4" w:space="4" w:color="CCCCCC"/>' in document


def test_shading_on_inline_style(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.note]\nshading.fill = "F2F2F2"\n',
        "提示[文字]{.note}。\n",
    )
    assert '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>' in document


def test_keep_next_flag(tmp_path: Path) -> None:
    document = _document(tmp_path, "\n[styles.rule]\nkeep_next = true\n")
    assert "<w:keepNext/>" in document


def test_missing_style_reports_unknown_style(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, markdown="[[style:nope]]\n")
    assert error.value.code == E_UNKNOWN_STYLE


def test_validate_reports_unknown_style(tmp_path: Path) -> None:
    blocks = parse_dfm("[[style:nope]]\n")
    errors = validate_content(blocks, _config(tmp_path))
    assert any(error.code == E_UNKNOWN_STYLE for error in errors)


def test_invalid_border_edge_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, '\n[styles.rule]\nborder.middle = "000000"\n')
    assert error.value.code == "E5001"


def test_invalid_border_size_reports_config_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, '\n[styles.rule]\nborder.bottom = { size = "abc" }\n')
    assert error.value.code == "E5001"


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.rule]\nborder.bottom = { style = "single", size = "0.5pt" }\nshading.fill = "F2F2F2"\n',
    )
    assert validate_with_schema(document) == []


def test_inline_border_is_character_level(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.note]\nborder.bottom = { style = "single", size = "0.5pt" }\n',
        "前[文字]{.note}后。\n\n第二段[文字]{.note}。\n",
    )
    # 字符边框写在 run 上：不产生段落边框，两条相邻段落也不会被合并
    assert "<w:pBdr>" not in document
    assert "<w:bdr " in document
    pattern = r"<w:r><w:rPr><w:bdr [^>]*/></w:rPr><w:t>文字</w:t></w:r>"
    run = re.search(pattern, document, re.DOTALL)
    assert run is not None
    assert '<w:bdr w:val="single" w:sz="4" w:space="4" w:color="000000"/>' in run.group(0)


def test_inline_shading_is_run_level(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.note]\nshading.fill = "F2F2F2"\n',
        "提示[文字]{.note}。\n",
    )
    for ppr in re.findall(r"<w:pPr>.*?</w:pPr>", document, re.DOTALL):
        assert "<w:shd" not in ppr
    assert '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>' in document


def test_inline_border_passes_schema(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        '\n[styles.note]\nborder.bottom = { style = "double", size = "1pt" }\nshading.fill = "F2F2F2"\n',
        "前[文字]{.note}后。\n",
    )
    assert validate_with_schema(document) == []
