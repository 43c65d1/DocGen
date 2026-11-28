"""构建期变量 [[var:name]]：config 取值、CLI 覆盖、缺失报错。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from docgen.cli import main
from docgen.ir import Footnote, Paragraph, Styled, Text, Var
from docgen.parser.dfm import parse_dfm
from docgen.vars import apply_vars

CONFIG = 'config_version = "0.1"\n\n[vars]\ndate = "2026年6月"\nschool = "示例大学"\n'


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _doc_xml(output: Path) -> str:
    with zipfile.ZipFile(io.BytesIO(output.read_bytes())) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_parse_var_marker() -> None:
    blocks = parse_dfm("日期：[[var:date]]\n")
    block = blocks[0]
    assert isinstance(block, Paragraph)
    assert any(isinstance(node, Var) and node.name == "date" for node in block.content)


def test_build_uses_config_vars(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(tmp_path, "main.md", "日期：[[var:date]]\n\n学校：[[var:school]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output)]) == 0
    xml = _doc_xml(output)
    assert "2026年6月" in xml
    assert "示例大学" in xml


def test_cli_var_overrides_config(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(tmp_path, "main.md", "日期：[[var:date]]\n")
    output = tmp_path / "out.docx"
    assert (
        main(
            [
                "build",
                str(source),
                "-c",
                str(config),
                "-o",
                str(output),
                "--var",
                "date=2027年1月",
            ]
        )
        == 0
    )
    assert "2027年1月" in _doc_xml(output)


def test_missing_var_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", 'config_version = "0.1"\n')
    source = _write(tmp_path, "main.md", "日期：[[var:date]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output)]) == 2
    assert "变量未定义" in "".join(capsys.readouterr())


def test_var_without_equals_reports_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(tmp_path, "main.md", "日期：[[var:date]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output), "--var", "date"]) == 2
    assert "NAME=VALUE" in "".join(capsys.readouterr())


def test_var_inside_table_cell(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    table = "\\begin{tablegrid}\n\\row\n\\cell\n[[var:date]]\n\\end{tablegrid}\n"
    source = _write(tmp_path, "main.md", table)
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output)]) == 0
    assert "2026年6月" in _doc_xml(output)


def test_check_applies_vars(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(tmp_path, "main.md", "日期：[[var:date]]\n")
    assert main(["check", str(source), "-c", str(config)]) == 0
    assert main(["check", str(source), "-c", str(config), "--var", "date=2027年1月"]) == 0


def test_var_inside_footnote() -> None:
    blocks = parse_dfm("正文[[fn:日期：[[var:date]]]]\n")
    out = apply_vars(blocks, {"date": "2026 年 6 月"})
    paragraph = out[0]
    assert isinstance(paragraph, Paragraph)
    footnote = paragraph.content[1]
    assert isinstance(footnote, Footnote)
    texts = [node.content for node in footnote.content if isinstance(node, Text)]
    assert "".join(texts) == "日期：2026 年 6 月"


def test_var_inside_styled_span() -> None:
    blocks = parse_dfm("[日期：[[var:date]]]{.cover_line}\n")
    block = blocks[0]
    assert isinstance(block, Paragraph)
    styled = block.content[0]
    assert isinstance(styled, Styled)
    assert styled.style_name == "cover_line"

    out = apply_vars(blocks, {"date": "2026 年 6 月"})
    out_block = out[0]
    assert isinstance(out_block, Paragraph)
    out_styled = out_block.content[0]
    assert isinstance(out_styled, Styled)
    texts = [node.content for node in out_styled.content if isinstance(node, Text)]
    assert texts == ["日期：", "2026 年 6 月"]


def test_styled_var_builds_without_literal_markup(tmp_path: Path) -> None:
    config = _write(
        tmp_path,
        "config.toml",
        'config_version = "0.1"\n\n[vars]\ndate = "2026 年 6 月"\n'
        '\n[styles.cover_line]\nalignment = "center"\n',
    )
    source = _write(tmp_path, "main.md", "[日期：[[var:date]]]{.cover_line}\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output)]) == 0
    xml = _doc_xml(output)
    assert "日期：" in xml
    assert "2026 年 6 月" in xml
    assert "]{.cover_line}" not in xml
