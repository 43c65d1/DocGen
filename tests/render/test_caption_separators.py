"""题注分隔符：``[caption] label_separator`` / ``title_separator`` / ``subfigure_separator``。"""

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

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BASE = 'config_version = "0.1"\n'
CUSTOM = '\n[caption]\nlabel_separator = ""\ntitle_separator = "  "\n'
FIG = "\\begin{caption #fig:1}\n图一\n\\end{caption}\n"


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, markdown: str, extra: str = "", base: Path | None = None) -> str:
    data = render_docx_bytes(
        parse_dfm(markdown), _config(tmp_path, extra), base_dir=base or tmp_path
    )
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _paragraphs(document: str) -> list[str]:
    paragraphs = re.findall(r"<w:p(?: [^>]*)?>.*?</w:p>", document, re.DOTALL)
    return [
        "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", paragraph, re.DOTALL))
        for paragraph in paragraphs
    ]


def test_default_separators_unchanged(tmp_path: Path) -> None:
    document = _document(tmp_path, FIG)
    assert "图 1 图一" in _paragraphs(document)


def test_custom_label_and_title_separators(tmp_path: Path) -> None:
    document = _document(tmp_path, FIG, CUSTOM)
    assert "图1  图一" in _paragraphs(document)


def test_table_caption_uses_separators(tmp_path: Path) -> None:
    markdown = "\\begin{caption #tab:1 kind=table}\n表一\n\\end{caption}\n"
    document = _document(tmp_path, markdown, CUSTOM)
    assert "表1  表一" in _paragraphs(document)


def test_static_chapter_caption_uses_separators(tmp_path: Path) -> None:
    markdown = "# 引言\n\n" + FIG
    extra = CUSTOM + '\n[document]\ncaption_numbering = "chapter"\n'
    document = _document(tmp_path, markdown, extra)
    assert "图1-1  图一" in _paragraphs(document)


def test_caption_list_uses_separators(tmp_path: Path) -> None:
    document = _document(tmp_path, "[[list:figures]]\n\n" + FIG, CUSTOM)
    assert "图1  图一" in _paragraphs(document)


def test_subfigure_separator(tmp_path: Path) -> None:
    markdown = (
        "\\begin{subfigures}\n"
        "\\begin{subfigure #fig:a}\n[[img:pics/photo.png width=3cm]]\n\n左图\n\\end{subfigure}\n"
        "\\begin{subfigure #fig:b}\n[[img:pics/photo.png width=3cm]]\n\n右图\n\\end{subfigure}\n"
        "\\end{subfigures}\n"
    )
    extra = '\n[caption]\nsubfigure_separator = "　"\n'
    document = _document(tmp_path, markdown, extra, FIXTURES)
    paragraphs = _paragraphs(document)
    assert "（a）　左图" in paragraphs
    assert "（b）　右图" in paragraphs


def test_separator_must_be_string(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as error:
        _document(tmp_path, FIG, "\n[caption]\nlabel_separator = 1\n")
    assert error.value.code == E_CONFIG


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(tmp_path, FIG, CUSTOM)
    assert validate_with_schema(document) == []
