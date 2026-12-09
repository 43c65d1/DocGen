"""正文 include：``[[include:相对路径]]``（递归、循环、相对图片路径）。"""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

import pytest

from docgen.cli import main
from docgen.ir import Include
from docgen.parser.dfm import parse_dfm

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CONFIG = 'config_version = "0.1"\n'


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _doc_xml(output: Path) -> str:
    with zipfile.ZipFile(io.BytesIO(output.read_bytes())) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_parse_include_marker() -> None:
    blocks = parse_dfm("[[include:chapters/01.md]]\n")
    assert isinstance(blocks[0], Include)
    assert blocks[0].path == "chapters/01.md"


def test_build_expands_includes_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "parts/01.md", "# 第一章\n\n第一部分。\n")
    _write(tmp_path, "parts/02.md", "# 第二章\n\n第二部分。\n")
    main_file = _write(tmp_path, "main.md", "[[include:parts/01.md]]\n\n[[include:parts/02.md]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 0
    xml = _doc_xml(output)
    assert xml.index("第一部分") < xml.index("第二部分")
    assert "第1章" in xml or "Heading1" in xml


def test_nested_include_and_relative_image(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    (tmp_path / "parts").mkdir(exist_ok=True)
    shutil.copy(FIXTURES / "pics/photo.png", tmp_path / "parts/photo.png")
    _write(tmp_path, "parts/inner.md", "[[img:photo.png width=3cm]]\n\n内层图片。\n")
    _write(tmp_path, "parts/outer.md", "# 附录\n\n[[include:inner.md]]\n")
    main_file = _write(tmp_path, "main.md", "[[include:parts/outer.md]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 0
    xml = _doc_xml(output)
    assert "内层图片" in xml
    assert "[图片缺失" not in xml
    assert "parts/photo.png" in xml or "photo.png" in xml


def test_cycle_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "a.md", "[[include:b.md]]\n")
    _write(tmp_path, "b.md", "[[include:a.md]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(tmp_path / "a.md"), "-c", str(config), "-o", str(output)]) == 2
    combined = "".join(capsys.readouterr())
    assert "循环引用" in combined
    assert not output.exists()


def test_missing_include_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    main_file = _write(tmp_path, "main.md", "[[include:nope.md]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 2
    combined = "".join(capsys.readouterr())
    assert "include 文件不存在" in combined


def test_parse_error_names_included_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "bad.md", "\\begin{cover}\n未闭合\n")
    main_file = _write(tmp_path, "main.md", "[[include:bad.md]]\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 1
    combined = "".join(capsys.readouterr())
    assert "bad.md" in combined


def test_check_validates_included_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "part.md", "引用[文字]{.missing}\n")
    main_file = _write(tmp_path, "main.md", "[[include:part.md]]\n")
    assert main(["check", str(main_file), "-c", str(config)]) == 1
    combined = "".join(capsys.readouterr())
    assert "part.md" in combined
    assert "E1003" in combined


def test_include_inside_table_cell(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "part.md", "单元格内容。\n")
    table = "\\begin{tablegrid}\n\\row\n\\cell\n[[include:part.md]]\n\\end{tablegrid}\n"
    main_file = _write(tmp_path, "main.md", table)
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 0
    assert "单元格内容" in _doc_xml(output)


def test_include_inside_table_cell_rejects_unsupported_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "part.md", "[[toc]]\n")
    table = "\\begin{tablegrid}\n\\row\n\\cell\n[[include:part.md]]\n\\end{tablegrid}\n"
    main_file = _write(tmp_path, "main.md", table)
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 1
    message = "".join(capsys.readouterr())
    assert "不支持的块" in message
    assert "part.md" in message


def test_inline_include_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    _write(tmp_path, "part.md", "正文\n")
    main_file = _write(tmp_path, "main.md", "前[[include:part.md]]后\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(main_file), "-c", str(config), "-o", str(output)]) == 1
    assert "独占一行" in "".join(capsys.readouterr())
