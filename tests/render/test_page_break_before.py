"""标题前分页：``[styles.*] page_break_before = true``（每章另页起）。"""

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


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, markdown: str, extra: str) -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _paragraphs(document: str) -> list[str]:
    return re.findall(r"<w:p(?: [^>]*)?>.*?</w:p>", document, re.DOTALL)


H1_BREAK = "\n[styles.heading1]\npage_break_before = true\n"


def test_h1_page_break_before(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        "# 引言\n\n正文。\n\n# 方法\n\n正文。\n",
        H1_BREAK,
    )
    headings = [p for p in _paragraphs(document) if "Heading1" in p]
    assert len(headings) == 2
    for heading in headings:
        assert "<w:pageBreakBefore/>" in heading


def test_h2_not_affected(tmp_path: Path) -> None:
    document = _document(tmp_path, "# 引言\n\n## 小节\n\n正文。\n", H1_BREAK)
    h2 = next(p for p in _paragraphs(document) if "Heading2" in p)
    assert "<w:pageBreakBefore/>" not in h2


def test_style_rule_page_break_before(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        "[[style:chapter-gap]]\n\n# 引言\n",
        "\n[styles.chapter-gap]\npage_break_before = true\n",
    )
    empty = [p for p in _paragraphs(document) if "<w:pageBreakBefore/>" in p]
    assert len(empty) == 1


def test_default_has_no_page_break_before(tmp_path: Path) -> None:
    document = _document(tmp_path, "# 引言\n\n正文。\n", "")
    assert "<w:pageBreakBefore/>" not in document


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(tmp_path, "# 引言\n\n正文。\n", H1_BREAK)
    assert validate_with_schema(document) == []
