"""文档规模统计（``docgen stats``）。

统计口径写死在这里，避免各处各算一套：

- **汉字**：CJK 统一表意文字（含扩展 A 与兼容区）；
- **西文词**：连续的拉丁字母/数字串（``CSI``、``2024`` 各算一个）；
- **字符（不含空白）**：正文可见文本去掉空白后的字符数，含标点与行内代码；
- **不计入字数**：代码块内容、公式源码、标记本身（``[[...]]`` 已解析成节点）。

「正文可见文本」覆盖标题、段落、列表项、表格单元格、题注、脚注 / 尾注内容。
"""

from __future__ import annotations

import dataclasses
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .ir import (
    BlockNode,
    Cite,
    Code,
    CodeBlock,
    Endnote,
    Footnote,
    Formula,
    Heading,
    Image,
    ImageBlock,
    ListItem,
    Math,
    Paragraph,
    Table,
    Text,
)

__all__ = ["DocumentStats", "collect_stats", "format_report", "walk_nodes"]

_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_WORD = re.compile(r"[A-Za-z0-9]+")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class DocumentStats:
    """一份文档的规模快照（全部是构建期可确定的计数）。"""

    blocks: int
    paragraphs: int
    headings: int
    heading_levels: dict[int, int]
    list_items: int
    code_blocks: int
    code_lines: int
    figures: int
    inline_images: int
    tables: int
    display_formulas: int
    inline_formulas: int
    footnotes: int
    endnotes: int
    citations: int
    citation_keys: int
    han: int
    latin_words: int
    characters: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "blocks": self.blocks,
            "paragraphs": self.paragraphs,
            "headings": self.headings,
            "heading_levels": {str(level): count for level, count in self.heading_levels.items()},
            "list_items": self.list_items,
            "code_blocks": self.code_blocks,
            "code_lines": self.code_lines,
            "figures": self.figures,
            "inline_images": self.inline_images,
            "tables": self.tables,
            "display_formulas": self.display_formulas,
            "inline_formulas": self.inline_formulas,
            "footnotes": self.footnotes,
            "endnotes": self.endnotes,
            "citations": self.citations,
            "citation_keys": self.citation_keys,
            "han": self.han,
            "latin_words": self.latin_words,
            "characters": self.characters,
        }


def walk_nodes(value: Any) -> Iterator[Any]:
    """遍历 IR：节点是 dataclass，字段里嵌着子节点（块 / 行内 / 列表）。

    调用方也可用它收集图片、标签等任意节点（含表格单元格与嵌套块里的节点）。
    """
    if value is None or isinstance(value, (str, bytes, int, float, bool)):
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from walk_nodes(item)
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from walk_nodes(item)
        return
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        yield value
        for field in dataclasses.fields(value):
            yield from walk_nodes(getattr(value, field.name))


def collect_stats(blocks: list[BlockNode]) -> DocumentStats:
    """统计块级节点树（调用方负责先展开 include / 变量 / 盲审）。"""
    nodes = list(walk_nodes(blocks))
    levels = Counter(node.level for node in nodes if isinstance(node, Heading))
    letters = "".join(
        node.content for node in nodes if isinstance(node, (Text, Code)) and node.content
    )
    code_blocks = [node for node in nodes if isinstance(node, CodeBlock)]
    citations = [node for node in nodes if isinstance(node, Cite)]
    return DocumentStats(
        blocks=sum(1 for node in nodes if isinstance(node, BlockNode)),
        paragraphs=sum(1 for node in nodes if isinstance(node, Paragraph)),
        headings=sum(levels.values()),
        heading_levels=dict(sorted(levels.items())),
        list_items=sum(1 for node in nodes if isinstance(node, ListItem)),
        code_blocks=len(code_blocks),
        code_lines=sum(
            block.content.rstrip("\n").count("\n") + 1 for block in code_blocks if block.content
        ),
        figures=sum(1 for node in nodes if isinstance(node, ImageBlock)),
        inline_images=sum(1 for node in nodes if isinstance(node, Image)),
        tables=sum(1 for node in nodes if isinstance(node, Table)),
        display_formulas=sum(1 for node in nodes if isinstance(node, Formula)),
        inline_formulas=sum(1 for node in nodes if isinstance(node, Math)),
        footnotes=sum(1 for node in nodes if isinstance(node, Footnote)),
        endnotes=sum(1 for node in nodes if isinstance(node, Endnote)),
        citations=len(citations),
        citation_keys=sum(len(node.keys) for node in citations),
        han=len(_HAN.findall(letters)),
        latin_words=len(_WORD.findall(letters)),
        characters=len(_WHITESPACE.sub("", letters)),
    )


def format_report(stats: DocumentStats) -> str:
    """人读版报告（``--json`` 之外的默认输出）。"""
    levels = " / ".join(f"{level} 级 {count}" for level, count in stats.heading_levels.items())
    heading_detail = f"（{levels}）" if levels else ""
    lines = [
        f"汉字 {stats.han} / 西文词 {stats.latin_words} / 字符（不含空白）{stats.characters}",
        (
            f"块 {stats.blocks}：段落 {stats.paragraphs}、标题 {stats.headings}{heading_detail}、"
            f"列表项 {stats.list_items}、代码块 {stats.code_blocks}（行 {stats.code_lines}）"
        ),
        (
            f"图 {stats.figures}（行内 {stats.inline_images}）、表 {stats.tables}、"
            f"公式 {stats.display_formulas}（行内 {stats.inline_formulas}）"
        ),
        (
            f"脚注 {stats.footnotes}、尾注 {stats.endnotes}、"
            f"文献引用 {stats.citations} 处（{stats.citation_keys} 个 key）"
        ),
    ]
    return "\n".join(lines)
