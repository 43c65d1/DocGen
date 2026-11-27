"""盲审交付包示例：正常版与盲审版的差异。"""

from __future__ import annotations

from pathlib import Path

from docx import Document

from docgen.cli import main

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "blind-package"
SOURCE = EXAMPLES / "thesis.md"
CONFIG = EXAMPLES / "config.toml"


def _paragraphs(path: Path) -> str:
    return "\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)


def test_normal_package_keeps_identity(tmp_path: Path) -> None:
    output = tmp_path / "normal.docx"
    assert main(["build", str(SOURCE), "-c", str(CONFIG), "-o", str(output)]) == 0
    text = _paragraphs(output)
    assert "作者：张三" in text
    assert "导师：李四" in text
    assert "作者签名" in text
    assert "导师签名" in text
    assert "感谢导师李四" in text
    assert "张三. 一种方法" in text


def test_blind_package_hides_identity(tmp_path: Path) -> None:
    output = tmp_path / "blind.docx"
    assert main(["build", str(SOURCE), "-c", str(CONFIG), "-o", str(output), "--blind"]) == 0
    text = _paragraphs(output)
    assert "张三" not in text
    assert "李四" not in text
    assert "作者：" not in text
    assert "作者签名" not in text
    assert "导师签名" not in text
    assert "致谢" not in text
    assert "感谢导师" not in text
    # 保留：题目、学科、声明正文
    assert "题目：面向××的××研究" in text
    assert "学科专业：计算机科学与技术" in text
    assert "本人郑重声明" in text
    # 成果列表里的姓名也被替换
    assert "***. 一种方法" in text
