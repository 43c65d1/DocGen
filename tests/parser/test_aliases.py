"""config [aliases]：块名别名（解析期）。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from docgen.cli import main
from docgen.ir import NamedBlock, Table
from docgen.parser.dfm import parse_dfm


def test_alias_named_block() -> None:
    blocks = parse_dfm("\\begin{box}\n内容\n\\end{box}\n", aliases={"box": "cover"})
    block = blocks[0]
    assert isinstance(block, NamedBlock)
    assert block.name == "cover"


def test_alias_tablegrid() -> None:
    blocks = parse_dfm(
        "\\begin{grid2}\n\\row\n\\cell A\n\\cell B\n\\end{grid2}\n",
        aliases={"grid2": "tablegrid"},
    )
    table = blocks[0]
    assert isinstance(table, Table)
    assert table.rows[0] == ["A", "B"]


def test_cli_alias_and_include(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text('config_version = "0.1"\n\n[aliases]\nbox = "cover"\n', encoding="utf-8")
    (tmp_path / "part.md").write_text("\\begin{box}\n封面内容\n\\end{box}\n", encoding="utf-8")
    main_file = tmp_path / "main.md"
    main_file.write_text("[[include:part.md]]\n", encoding="utf-8")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 0
    with zipfile.ZipFile(output) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "封面内容" in document


def test_invalid_alias_is_config_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "config.toml"
    config.write_text('config_version = "0.1"\n\n[aliases]\nbox = 1\n', encoding="utf-8")
    source = tmp_path / "main.md"
    source.write_text("正文\n", encoding="utf-8")
    assert main(["check", str(source), "-c", str(config)]) == 2
    assert "[aliases]" in "".join(capsys.readouterr())
