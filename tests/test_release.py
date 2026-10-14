"""发布物一致性：版本单一真源、三份文档存在、打包脚本可读。

这些是「测试版」的验收项——文件挪走了或版本漂移了，这里先红。
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from docgen.cli import VERSION, version_string

ROOT = Path(__file__).resolve().parents[1]


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_version_matches_pyproject() -> None:
    """``cli.VERSION`` 是兜底值，必须与 ``pyproject.toml`` 一致。

    漂移了就会出现「日志写 0.1.0、pip 元数据写 0.1.0b1」这种自相矛盾。
    """
    assert VERSION == _pyproject()["project"]["version"]


def test_version_string_is_non_empty() -> None:
    """装了包走元数据、没装走兜底，两种情况都不能是空串。"""
    assert version_string()
    assert isinstance(version_string(), str)


def test_version_looks_like_pep440() -> None:
    value = _pyproject()["project"]["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:[ab]\d+|\.dev\d+|rc\d+)?", value), value


def test_lockfile_version_matches_pyproject() -> None:
    """``uv.lock`` 里 docgen 自身的版本也要同步。

    **注意不要用镜像去 `uv lock`**：那会把锁文件里 500+ 处 URL 全部改成镜像地址
    （实测踩到，已回滚）。改版本时手工改这一行即可——``uv sync`` 认它。
    """
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    match = re.search(r'\[\[package\]\]\nname = "docgen"\nversion = "([^"]+)"', lock)
    assert match is not None, "uv.lock 里找不到 docgen 条目"
    assert match.group(1) == _pyproject()["project"]["version"]


def test_lockfile_has_no_vendor_mirror_urls() -> None:
    """锁文件里不能出现国内镜像地址，否则别人 clone 后会指向我们的镜像。"""
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    for mirror in ("tuna.tsinghua", "aliyun", "douban", "mirrors.cloud"):
        assert mirror not in lock, f"锁文件被 {mirror} 污染了"


@pytest.mark.parametrize(
    "name", ["QUICKSTART.md", "LIMITATIONS.md", "FEEDBACK.md", "CHANGELOG.md", "README.md"]
)
def test_release_documents_exist(name: str) -> None:
    """发布测试版必须带的三份文档（外加 README/CHANGELOG）不能缺。"""
    path = ROOT / name
    assert path.is_file(), f"缺少发布文档: {name}"
    assert path.stat().st_size > 500, f"{name} 内容过少，像是空壳"


def test_development_manual_is_not_in_tmp() -> None:
    """手册曾被放在临时目录 ``.tmp/`` 里（随时会被清掉），现已转正到 docs/。"""
    assert (ROOT / "docs" / "development-manual.md").is_file()
    assert not (ROOT / ".tmp" / "DocGen(Hard-Version)开发手册.md").exists()


def test_package_script_exists_and_mentions_archive() -> None:
    script = ROOT / "scripts" / "package.sh"
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "tar" in text and "zip" in text


@pytest.mark.parametrize(
    "name", ["QUICKSTART.md", "LIMITATIONS.md", "FEEDBACK.md", "CHANGELOG.md", "README.md"]
)
def test_package_script_ships_every_release_document(name: str) -> None:
    """打包脚本的清单必须覆盖全部发布文档。

    这条是**实测补的**：首次打包漏了 FEEDBACK.md，解压后跑本文件才失败——
    而那时包已经发出去了。清单与文档列表在这里对齐。
    """
    text = (ROOT / "scripts" / "package.sh").read_text(encoding="utf-8")
    assert name in text, f"package.sh 没有把 {name} 打进包"


def test_package_script_excludes_build_artifacts() -> None:
    """示例产物/缓存不该进包（跑一次就重新生成，白占体积）。"""
    text = (ROOT / "scripts" / "package.sh").read_text(encoding="utf-8")
    assert "output.html" in text and "output.docx" in text
    assert "__pycache__" in text


def test_ci_workflow_is_tracked_in_repo() -> None:
    """CI 配置必须真实存在于工作区（曾出现「写了但忘了提交」）。"""
    workflow = ROOT / ".github" / "workflows" / "ci.yml"
    assert workflow.is_file()
    text = workflow.read_text(encoding="utf-8")
    for step in ("ruff check", "ruff format --check", "mypy", "pytest"):
        assert step in text, step


def test_manual_excluded_from_ruff_format() -> None:
    """手册含契约代码，必须从 ruff format 里排除，否则 CI 的 --check 会失败。"""
    config = _pyproject()["tool"]["ruff"]
    exclusions = config["exclude"]
    joined = " ".join(exclusions) if isinstance(exclusions, list) else str(exclusions)
    assert "development-manual" in joined


def test_limitations_cover_documented_design_limits() -> None:
    """限制清单要覆盖几个最容易被误报的设计边界。"""
    text = (ROOT / "LIMITATIONS.md").read_text(encoding="utf-8")
    for topic in ("three_line", "heading_numbering", "heading_indent", "font_weight", "none"):
        assert topic in text, f"限制清单漏了 {topic}"


def test_quickstart_references_key_commands() -> None:
    text = (ROOT / "QUICKSTART.md").read_text(encoding="utf-8")
    for command in (
        "docgen check",
        "docgen build",
        "docgen dump-ir",
        "docgen dump-styles",
        "docgen bug-report",
    ):
        assert command in text, command


def test_feedback_template_has_sections() -> None:
    text = (ROOT / "FEEDBACK.md").read_text(encoding="utf-8")
    for section in ("我做了什么", "期望", "环境", "bug-report"):
        assert section in text, section
