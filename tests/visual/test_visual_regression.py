"""视觉回归：构建示例 docx → Word 导出 PDF → 首页 PNG 对比基线。

只在安装了 Word + pdftoppm + ImageMagick 的 Windows 上运行；CI/WSL 自动 skip。
更新基线：设置 DOCGEN_UPDATE_VISUAL=1 后跑本文件。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from docgen.cli import main

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
BASELINE = HERE / "baseline" / "page-1.png"
TOLERANCE = 0.002  # 允许 0.2% 像素差异（字体抗锯齿波动）


def _available() -> bool:
    return (
        sys.platform == "win32"
        and shutil.which("pdftoppm") is not None
        and shutil.which("magick") is not None
        and shutil.which("powershell") is not None
    )


requires_visual = pytest.mark.skipif(
    not _available(), reason="视觉回归需要 Word + pdftoppm + ImageMagick（Windows）"
)


def _export_pdf(docx: Path, pdf: Path, tmp_path: Path) -> None:
    script = tmp_path / "export.ps1"
    script.write_text(
        '$ErrorActionPreference = "Stop"\n'
        "$word = New-Object -ComObject Word.Application\n"
        "$word.Visible = $false\n"
        "$word.DisplayAlerts = 0\n"
        "$doc = $word.Documents.Open($args[0], $false, $true, $false)\n"
        "$doc.ExportAsFixedFormat($args[1], 17)\n"
        "$doc.Close($false)\n"
        "$word.Quit()\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            str(docx),
            str(pdf),
        ],
        check=True,
        timeout=120,
        capture_output=True,
    )


def _first_page_png(pdf: Path, tmp_path: Path) -> Path:
    prefix = tmp_path / "page"
    subprocess.run(
        ["pdftoppm", "-r", "96", "-f", "1", "-l", "1", "-png", str(pdf), str(prefix)],
        check=True,
        timeout=60,
        capture_output=True,
    )
    return tmp_path / "page-1.png"


def _pixel_diff(current: Path, baseline: Path) -> tuple[int, int]:
    size = subprocess.run(
        ["magick", "identify", "-format", "%w %h", str(current)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    width, height = int(size[0]), int(size[1])
    result = subprocess.run(
        ["magick", "compare", "-metric", "AE", str(current), str(baseline), "null:"],
        check=False,
        capture_output=True,
        text=True,
    )
    match = re.search(r"\d+(?:\.\d+)?", result.stderr)
    diff = int(float(match.group(0))) if match else -1
    return diff, width * height


@requires_visual
def test_first_page_matches_baseline(tmp_path: Path) -> None:
    docx = tmp_path / "visual.docx"
    assert (
        main(
            [
                "build",
                str(FIXTURES / "content.md"),
                "-c",
                str(FIXTURES / "config.toml"),
                "-o",
                str(docx),
            ]
        )
        == 0
    )
    pdf = tmp_path / "visual.pdf"
    _export_pdf(docx, pdf, tmp_path)
    current = _first_page_png(pdf, tmp_path)

    if os.environ.get("DOCGEN_UPDATE_VISUAL") == "1":
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(current, BASELINE)
        return

    assert BASELINE.is_file(), "缺少视觉基线：DOCGEN_UPDATE_VISUAL=1 生成"
    diff, total = _pixel_diff(current, BASELINE)
    assert diff >= 0, "ImageMagick compare 未返回差异值"
    assert diff / total <= TOLERANCE, f"视觉差异 {diff}/{total} 超过阈值"
