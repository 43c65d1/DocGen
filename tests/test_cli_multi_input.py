"""CLI 多输入：``docgen build a.md b.md -o out.docx`` 按参数顺序拼接。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from docgen.cli import main

CONFIG = 'config_version = "0.1"\n'


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_build_concatenates_inputs_in_order(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    first = _write(tmp_path, "01-first.md", "# 引言\n\n第一部分。\n")
    second = _write(tmp_path, "02-second.md", "# 方法\n\n第二部分。\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(first), str(second), "-c", str(config), "-o", str(output)]) == 0
    xml = zipfile.ZipFile(io.BytesIO(output.read_bytes())).read("word/document.xml").decode("utf-8")
    assert xml.index("第一部分") < xml.index("第二部分")
    # 两个文件的标题都在（编号连续由渲染期统一处理）
    assert "第1章" in xml or "Heading1" in xml


def test_build_single_input_still_works(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(tmp_path, "one.md", "# 引言\n\n正文。\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output)]) == 0
    assert output.is_file()


def test_parse_error_names_the_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    good = _write(tmp_path, "good.md", "# 引言\n\n正文。\n")
    bad = _write(tmp_path, "bad.md", "\\begin{cover}\n没有结束\n")
    output = tmp_path / "out.docx"
    assert main(["build", str(good), str(bad), "-c", str(config), "-o", str(output)]) == 1
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "bad.md" in combined
    assert not output.exists()
