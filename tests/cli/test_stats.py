"""``docgen stats``：字数（汉字 / 西文词 / 字符）与图表计数。

计数口径见 ``docgen.stats`` 模块文档；这里只钉住「能数对」与 JSON 形状。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docgen.cli import main

CONFIG = 'config_version = "0.1"\n'


def _project(tmp_path: Path, content: str, extra: str = "") -> tuple[Path, Path]:
    config = tmp_path / "config.toml"
    config.write_text(CONFIG + extra, encoding="utf-8")
    source = tmp_path / "content.md"
    source.write_text(content, encoding="utf-8")
    return source, config


def _stats_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    content: str,
    *args: str,
    extra: str = "",
) -> dict[str, object]:
    source, config = _project(tmp_path, content, extra)
    assert main(["stats", str(source), "-c", str(config), "--json", *args]) == 0
    captured = capsys.readouterr()
    data: dict[str, object] = json.loads(captured.out)
    return data


def test_counts_structures(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    content = (
        "# 一级标题\n\n中文 abc def 2024\n\n## 二级标题\n\n- 列表项一\n- 列表项二\n\n"
        "| 甲 | 乙 |\n| --- | --- |\n| 1 | 2 |\n\n"
        "[[img:pic.png]]\n\n[[fn:脚注内容]]\n\n[[en:尾注内容]]\n\n"
        "```python\nprint(1)\nprint(2)\n```\n"
    )
    data = _stats_json(tmp_path, capsys, content)
    assert data["headings"] == 2
    assert data["heading_levels"] == {"1": 1, "2": 1}
    assert data["list_items"] == 2
    assert data["figures"] == 1
    assert data["footnotes"] == 1
    assert data["endnotes"] == 1
    assert data["code_blocks"] == 1
    assert data["code_lines"] == 2


def test_chinese_latin_and_character_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _stats_json(tmp_path, capsys, "中文abc def 2024\n")
    assert data["han"] == 2
    assert data["latin_words"] == 3  # abc / def / 2024
    assert data["characters"] == 12  # 汉字 2 + abc 3 + def 3 + 2024 4


def test_code_block_is_not_counted_as_prose(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _stats_json(tmp_path, capsys, "```python\nprint(1)\nprint(2)\n```\n")
    assert data["characters"] == 0
    assert data["code_lines"] == 2


def test_variables_are_expanded_before_counting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _stats_json(tmp_path, capsys, "[[var:unit]]\n", extra='\n[vars]\nunit = "四个汉字"\n')
    assert data["han"] == 4


def test_blind_mode_filters_conditional_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    content = "\\begin{if-public}\n公开\n\\end{if-public}\n\n\\begin{if-blind}\n盲审版本\n\\end{if-blind}\n"
    normal = _stats_json(tmp_path, capsys, content)
    blinded = _stats_json(tmp_path, capsys, content, "--blind")
    assert normal["han"] == 2
    assert blinded["han"] == 4


def test_human_report_mentions_counts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source, config = _project(tmp_path, "# 标题\n\n中文。\n")
    assert main(["stats", str(source), "-c", str(config)]) == 0
    out = capsys.readouterr().out
    assert "汉字" in out and "块" in out and "脚注" in out
