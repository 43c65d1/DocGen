"""尾注：``[[en:文字]]`` + 手写 ``word/endnotes.xml``。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from docgen.config import Config, load_config
from docgen.ir import Endnote, Paragraph
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'
DOC = "正文一句[[en:尾注一]]，再来一句[[en:尾注二]]。\n"


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _parts(tmp_path: Path, markdown: str = DOC) -> dict[str, bytes]:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_parse_endnote_marker() -> None:
    blocks = parse_dfm("正文[[en:来源说明]]。\n")
    paragraph = blocks[0]
    assert isinstance(paragraph, Paragraph)
    node = next(item for item in paragraph.content if isinstance(item, Endnote))
    assert node.text == "来源说明"


def test_endnotes_part_and_references(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    assert "word/endnotes.xml" in parts
    document = parts["word/document.xml"].decode("utf-8")
    assert '<w:endnoteReference w:id="1"/>' in document
    assert '<w:endnoteReference w:id="2"/>' in document
    endnotes = parts["word/endnotes.xml"].decode("utf-8")
    assert endnotes.count("<w:endnote ") == 4  # 两条分隔符 + 两条尾注
    assert "尾注一" in endnotes and "尾注二" in endnotes
    assert endnotes.count("<w:endnoteRef/>") == 2
    assert 'w:val="EndnoteText"' in endnotes


def test_endnotes_content_type_and_relationship(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    content_types = parts["[Content_Types].xml"].decode("utf-8")
    assert "/word/endnotes.xml" in content_types
    assert "endnotes+xml" in content_types
    rels = parts["word/_rels/document.xml.rels"].decode("utf-8")
    assert "/relationships/endnotes" in rels
    assert 'Target="endnotes.xml"' in rels


def test_footnotes_and_endnotes_coexist(tmp_path: Path) -> None:
    markdown = "脚注[[fn:脚注一]]与尾注[[en:尾注一]]。\n"
    parts = _parts(tmp_path, markdown)
    assert "word/footnotes.xml" in parts
    assert "word/endnotes.xml" in parts
    document = parts["word/document.xml"].decode("utf-8")
    assert '<w:footnoteReference w:id="1"/>' in document
    assert '<w:endnoteReference w:id="1"/>' in document


def test_document_with_endnote_passes_schema(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    assert validate_with_schema(parts["word/document.xml"]) == []


def test_endnote_styles_exist(tmp_path: Path) -> None:
    styles = _parts(tmp_path)["word/styles.xml"].decode("utf-8")
    assert 'w:styleId="EndnoteText"' in styles
    assert 'w:styleId="EndnoteReference"' in styles


def test_document_without_endnotes_has_no_part(tmp_path: Path) -> None:
    parts = _parts(tmp_path, "没有尾注。\n")
    assert "word/endnotes.xml" not in parts
    assert not re.search(r"endnoteReference", parts["word/document.xml"].decode("utf-8"))
