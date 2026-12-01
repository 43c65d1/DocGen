"""docgen init：预设脚手架、覆盖保护、生成物可直接构建。"""

from __future__ import annotations

from pathlib import Path

import pytest

from docgen.cli import main


def test_init_minimal_builds(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    assert main(["init", str(target)]) == 0
    assert (target / "config.toml").is_file()
    assert (target / "content.md").is_file()
    assert "示例文档" in (target / "content.md").read_text(encoding="utf-8")

    assert main(["check", str(target / "content.md"), "-c", str(target / "config.toml")]) == 0
    output = target / "out.docx"
    assert (
        main(
            [
                "build",
                str(target / "content.md"),
                "-c",
                str(target / "config.toml"),
                "-o",
                str(output),
            ]
        )
        == 0
    )
    assert output.is_file()


@pytest.mark.parametrize("preset", ["minimal", "report", "paper"])
def test_init_presets_build(tmp_path: Path, preset: str) -> None:
    target = tmp_path / preset
    assert main(["init", str(target), "--preset", preset]) == 0
    assert main(["check", str(target / "content.md"), "-c", str(target / "config.toml")]) == 0
    output = target / "out.docx"
    assert (
        main(
            [
                "build",
                str(target / "content.md"),
                "-c",
                str(target / "config.toml"),
                "-o",
                str(output),
            ]
        )
        == 0
    )
    assert output.is_file()


def test_init_thesis_has_cover_and_toc(tmp_path: Path) -> None:
    target = tmp_path / "thesis"
    assert main(["init", str(target), "--preset", "thesis"]) == 0
    content = (target / "content.md").read_text(encoding="utf-8")
    assert "\\begin{cover}" in content
    assert "[[toc]]" in content
    assert "[[var:date]]" in content
    assert main(["check", str(target / "content.md"), "-c", str(target / "config.toml")]) == 0


def test_init_refuses_existing_without_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "content.md").write_text("旧内容\n", encoding="utf-8")
    assert main(["init", str(target)]) == 2
    assert "已存在文件" in "".join(capsys.readouterr())
    assert (target / "content.md").read_text(encoding="utf-8") == "旧内容\n"


def test_init_force_overwrites(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "content.md").write_text("旧内容\n", encoding="utf-8")
    assert main(["init", str(target), "--force"]) == 0
    assert (target / "content.md").read_text(encoding="utf-8").startswith("# 示例文档")
