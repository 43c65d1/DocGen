"""不编号标题：``# 摘要 {-}`` / ``# 摘要 {.unnumbered}``。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from docgen.config import Config, load_config
from docgen.ir import Heading
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.ooxml_check import validate_with_schema

BASE = 'config_version = "0.1"\n'


def _config(tmp_path: Path, extra: str = "") -> Config:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def _document(tmp_path: Path, markdown: str, extra: str = "") -> str:
    data = render_docx_bytes(parse_dfm(markdown), _config(tmp_path, extra), base_dir=tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _texts(document: str) -> list[str]:
    paragraphs = re.findall(r"<w:p(?: [^>]*)?>.*?</w:p>", document, re.DOTALL)
    return [
        "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", paragraph, re.DOTALL))
        for paragraph in paragraphs
    ]


def _heading_text(heading: Heading) -> str:
    return "".join(getattr(node, "content", "") for node in heading.content)


def test_parse_dash_marker() -> None:
    blocks = parse_dfm("# 摘要 {-}\n")
    heading = blocks[0]
    assert isinstance(heading, Heading)
    assert heading.unnumbered is True
    assert _heading_text(heading) == "摘要"


def test_parse_unnumbered_class_marker() -> None:
    blocks = parse_dfm("# 目录 {.unnumbered}\n")
    heading = blocks[0]
    assert isinstance(heading, Heading)
    assert heading.unnumbered is True
    assert _heading_text(heading) == "目录"


def test_plain_heading_stays_numbered() -> None:
    blocks = parse_dfm("# 第一章\n")
    heading = blocks[0]
    assert isinstance(heading, Heading)
    assert heading.unnumbered is False


def test_marker_must_be_at_end() -> None:
    blocks = parse_dfm("# 摘要 {-} 后文\n")
    heading = blocks[0]
    assert isinstance(heading, Heading)
    assert heading.unnumbered is False
    assert "{-}" in _heading_text(heading)


def test_decimal_mode_disables_numbering_only_for_marked(tmp_path: Path) -> None:
    document = _document(tmp_path, "# 摘要 {-}\n\n# 引言\n")
    paragraphs = re.findall(r"<w:p(?: [^>]*)?>.*?</w:p>", document, re.DOTALL)
    unnumbered = next(p for p in paragraphs if "摘要" in p)
    numbered = next(p for p in paragraphs if "引言" in p)
    assert '<w:numId w:val="0"/>' in unnumbered
    # 普通标题继续用 HeadingN 样式上的多级编号（段落里不写 numPr）
    assert '<w:numId w:val="0"/>' not in numbered
    assert "{-}" not in document


def test_chapter_mode_skips_unnumbered_chapter(tmp_path: Path) -> None:
    markdown = "# 摘要 {-}\n\n# 引言\n\n## 小节\n\n\\begin{caption #fig:1}\n图一\n\\end{caption}\n"
    document = _document(
        tmp_path,
        markdown,
        '\n[document]\nheading_numbering = "chapter"\ncaption_numbering = "chapter"\n',
    )
    texts = _texts(document)
    assert "摘要" in texts
    assert any("第一章 引言" in text for text in texts)
    assert any(text.startswith("1.1") for text in texts)
    assert any("1-1" in text for text in texts), texts


def test_chinese_mode_skips_unnumbered(tmp_path: Path) -> None:
    document = _document(
        tmp_path,
        "# 摘要 {-}\n\n# 引言\n",
        '\n[document]\nheading_numbering = "chinese"\n',
    )
    texts = _texts(document)
    assert "摘要" in texts
    assert any("一、引言" in text for text in texts)


def test_document_passes_schema(tmp_path: Path) -> None:
    document = _document(tmp_path, "# 摘要 {-}\n\n# 引言\n")
    assert validate_with_schema(document) == []
