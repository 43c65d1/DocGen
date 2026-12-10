"""仓库卫生：被跟踪文件不含只在本机成立的值。

模式是通用的，不含任何个人值；新增规则时同样要过"干净机器"判据。
只扫代码行：注释里的路径示例不算，真正会生效的默认值才算。
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

SCRIPT_TARGETS = [
    *sorted((ROOT / "scripts").glob("*.sh")),
    *sorted((ROOT / "scripts").glob("*.ps1")),
    *sorted((ROOT / "scripts").glob("*.cmd")),
]
TEST_TARGETS = sorted((ROOT / "tests").rglob("*.py"))
DOC_TARGETS = [ROOT / "README.md", ROOT / "QUICKSTART.md", ROOT / "LIMITATIONS.md"]

LOOPBACK = [
    (re.compile(r"127\.\d+\.\d+\.\d+"), "回环地址字面量"),
    (re.compile(r"(?i)\blocalhost\b"), "localhost 字面量"),
    (re.compile(r"::1\b"), "IPv6 回环"),
]
DRIVE_PATH = [(re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]"), "盘符路径")]
Patterns = list[tuple[re.Pattern[str], str]]


def _code_lines(text: str) -> Iterator[tuple[int, str]]:
    in_block = False
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if in_block:
            if "#>" in line:
                in_block = False
            continue
        if stripped.startswith("<#"):
            in_block = "#>" not in line
            continue
        if stripped.startswith("#"):
            continue
        yield number, line


def _scan(path: Path, patterns: Patterns) -> list[str]:
    problems: list[str] = []
    for number, line in _code_lines(path.read_text(encoding="utf-8-sig")):
        for pattern, label in patterns:
            match = pattern.search(line)
            if match:
                problems.append(f"{path.relative_to(ROOT)}:{number} 含{label}: {match.group(0)!r}")
    return problems


@pytest.mark.parametrize(
    "path", SCRIPT_TARGETS + TEST_TARGETS + DOC_TARGETS, ids=lambda path: path.name
)
def test_no_loopback_literals(path: Path) -> None:
    if path.resolve() == Path(__file__).resolve():
        pytest.skip("规则文件自身")
    assert _scan(path, LOOPBACK) == []


@pytest.mark.parametrize("path", SCRIPT_TARGETS + DOC_TARGETS, ids=lambda path: path.name)
def test_no_drive_paths(path: Path) -> None:
    assert _scan(path, DRIVE_PATH) == []


def test_builtin_candidates_have_no_proxy() -> None:
    """内置候选不得带代理；代理只能由 --proxy 分支注入。"""
    sh = (ROOT / "scripts" / "setup.sh").read_text(encoding="utf-8")
    block = sh.split("for candidate in", 1)[1].split("done", 1)[0]
    assert "proxy" not in block.lower(), "setup.sh 的内置候选带了代理"
    ps1 = (ROOT / "scripts" / "setup.ps1").read_text(encoding="utf-8-sig")
    block = ps1.split("$candidates = @(", 1)[1].split(")", 1)[0]
    assert "Proxy" not in block, "setup.ps1 的内置候选带了代理"
