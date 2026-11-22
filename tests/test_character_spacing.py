"""字符间距 / 缩放 / 字距调整：``letter_spacing`` / ``char_scale`` / ``kerning``。"""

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
DOC = "# 标题\n\n正文段落。\n"


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _parts(tmp_path: Path, extra: str = "", markdown: str = DOC) -> tuple[str, str]:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return (
            archive.read("word/document.xml").decode("utf-8"),
            archive.read("word/styles.xml").decode("utf-8"),
        )


def _style(styles: str, style_id: str) -> str:
    match = re.search(rf'<w:style [^>]*w:styleId="{style_id}".*?</w:style>', styles, re.DOTALL)
    assert match is not None, f"缺少样式 {style_id}"
    return match.group(0)


def test_document_letter_spacing(tmp_path: Path) -> None:
    _, styles = _parts(tmp_path, '\n[document]\nletter_spacing = "0.5pt"\n')
    assert '<w:spacing w:val="10"/>' in _style(styles, "Normal")


def test_negative_letter_spacing(tmp_path: Path) -> None:
    _, styles = _parts(tmp_path, '\n[document]\nletter_spacing = "-0.2pt"\n')
    assert '<w:spacing w:val="-4"/>' in _style(styles, "Normal")


def test_heading_spacing_on_style_and_run(tmp_path: Path) -> None:
    document, styles = _parts(tmp_path, '\n[styles.heading1]\nletter_spacing = "1pt"\n')
    assert '<w:spacing w:val="20"/>' in _style(styles, "Heading1")
    assert '<w:spacing w:val="20"/>' in document


def test_char_scale(tmp_path: Path) -> None:
    _, styles = _parts(tmp_path, "\n[document]\nchar_scale = 95\n")
    assert '<w:w w:val="95"/>' in _style(styles, "Normal")


def test_kerning(tmp_path: Path) -> None:
    _, styles = _parts(tmp_path, '\n[document]\nkerning = "12pt"\n')
    assert '<w:kern w:val="24"/>' in _style(styles, "Normal")
    _, styles = _parts(tmp_path, "\n[document]\nkerning = false\n")
    assert '<w:kern w:val="0"/>' in _style(styles, "Normal")


def test_inline_style_spacing_on_run(tmp_path: Path) -> None:
    document, _ = _parts(
        tmp_path,
        '\n[styles.keyword]\nletter_spacing = "1pt"\n',
        "关键词[文字]{.keyword}。\n",
    )
    assert '<w:spacing w:val="20"/>' in document


def test_document_passes_schema(tmp_path: Path) -> None:
    document, _ = _parts(
        tmp_path,
        '\n[document]\nletter_spacing = "0.5pt"\nchar_scale = 95\nkerning = "12pt"\n',
    )
    assert validate_with_schema(document) == []


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ('\n[document]\nletter_spacing = "abc"\n', "letter_spacing"),
        ("\n[document]\nchar_scale = 700\n", "char_scale"),
        ('\n[document]\nchar_scale = "x"\n', "char_scale"),
        ("\n[document]\nkerning = true\n", "kerning"),
    ],
)
def test_invalid_values_report_config_error(tmp_path: Path, extra: str, message: str) -> None:
    with pytest.raises(DocGenError) as error:
        _parts(tmp_path, extra)
    assert error.value.code == "E5001"
    assert message in str(error.value)
