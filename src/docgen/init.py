"""docgen init：生成可直接构建的 config + 内容脚手架。

预设只依赖内置模板，不读取 examples/，安装后也能用。
"""

from __future__ import annotations

from pathlib import Path

from .errors import E_CONFIG, DocGenError

__all__ = ["PRESETS", "init_project"]

_MINIMAL_CONFIG = """\
config_version = "0.1"

[document]
font.name = "宋体"
font.size = "小四"
line_spacing = "20pt"
"""

_MINIMAL_CONTENT = """\
# 示例文档

正文段落。

## 小节

- 列表项一
- 列表项二
"""

_THESIS_CONFIG = """\
config_version = "0.1"

[document]
font.name = "宋体"
font.latin = "Times New Roman"
font.size = "小四"
line_spacing = "20pt"
heading_numbering = "chapter"

[styles.cover_title]
font.size = "二号"
font.bold = true
alignment = "center"
space_after = "2cm"

[styles.cover_line]
font.size = "小三"
alignment = "center"

[vars]
date = "2026 年 6 月"

[blind]
placeholder = "***"
names = ["张三", "李四"]
"""

_THESIS_CONTENT = """\
\\begin{cover}
[XX大学硕士学位论文]{.cover_title}

[题目：……]{.cover_line}

[学科专业：……]{.cover_line}

\\begin{if-public}
[作者：张三　　导师：李四]{.cover_line}
\\end{if-public}

[日期：[[var:date]]]{.cover_line}
\\end{cover}

# 摘要 {-}

摘要正文。**关键词**：关键词一；关键词二。

[[toc]]

# 绪论

正文。

## 研究背景

……
"""

_REPORT_CONFIG = """\
config_version = "0.1"

[document]
font.name = "宋体"
font.latin = "Times New Roman"
font.size = "小四"
line_spacing = "20pt"
heading_numbering = "decimal"

[styles.cover_title]
font.size = "二号"
font.bold = true
alignment = "center"
space_after = "1.5cm"

[styles.cover_line]
font.size = "小三"
alignment = "center"
"""

_REPORT_CONTENT = """\
\\begin{cover}
[课程报告]{.cover_title}

[题目：……]{.cover_line}

[姓名：……　　学号：……]{.cover_line}

[2026 年 6 月]{.cover_line}
\\end{cover}

# 摘要 {-}

摘要正文。**关键词**：关键词一；关键词二。

# 引言

正文。

## 研究背景

……

# 结论

……

# 参考文献

[1] ……
"""

_PAPER_CONFIG = """\
config_version = "0.1"

[document]
font.name = "宋体"
font.latin = "Times New Roman"
font.size = "小四"
line_spacing = "20pt"
heading_numbering = false

[styles.title]
font.size = "三号"
font.bold = true
alignment = "center"
space_after = "0.5cm"

[styles.authors]
font.size = "小四"
alignment = "center"
space_after = "1cm"
"""

_PAPER_CONTENT = """\
# 论文题目

[作者一，作者二]{.authors}

# 摘要

摘要正文。**关键词**：关键词一；关键词二。

# 1 引言

正文。

# 2 方法

……

# 3 结论

……

# 参考文献

[1] ……
"""

PRESETS: dict[str, dict[str, str]] = {
    "minimal": {"config.toml": _MINIMAL_CONFIG, "content.md": _MINIMAL_CONTENT},
    "report": {"config.toml": _REPORT_CONFIG, "content.md": _REPORT_CONTENT},
    "paper": {"config.toml": _PAPER_CONFIG, "content.md": _PAPER_CONTENT},
    "thesis": {"config.toml": _THESIS_CONFIG, "content.md": _THESIS_CONTENT},
}


def init_project(directory: Path, preset: str, *, force: bool = False) -> list[Path]:
    """把预设写入 directory；默认拒绝覆盖已有文件。"""
    files = PRESETS.get(preset)
    if files is None:
        raise DocGenError(E_CONFIG, f"未知预设: {preset!r}（可用: {', '.join(sorted(PRESETS))}）")
    existing = sorted(name for name in files if (directory / name).exists())
    if existing and not force:
        raise DocGenError(
            E_CONFIG,
            f"目标已存在文件: {', '.join(existing)}（加 --force 覆盖）",
        )
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, content in files.items():
        path = directory / name
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    return written
