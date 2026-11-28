"""构建期变量：[[var:name]] 的取值与替换。

取值优先级：CLI `--var name=value` > config `[vars]`。
变量在 include 展开之后、盲审过滤之前替换；未定义变量报 E5001。
"""

from __future__ import annotations

from dataclasses import replace

from .config import Config
from .errors import E_CONFIG, DocGenError
from .ir import (
    BlockNode,
    BlockQuote,
    Footnote,
    Heading,
    InlineNode,
    Link,
    ListBlock,
    NamedBlock,
    Paragraph,
    Styled,
    Table,
    Text,
    Var,
)


def _check_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise DocGenError(E_CONFIG, "变量名不能为空")
    return name


def parse_var_overrides(items: tuple[str, ...] | list[str]) -> dict[str, str]:
    """解析 `--var name=value`；值里允许再出现 `=`。"""
    values: dict[str, str] = {}
    for item in items:
        name, sep, value = item.partition("=")
        if not sep:
            raise DocGenError(E_CONFIG, f"--var 需要 NAME=VALUE 形式: {item!r}")
        values[_check_name(name)] = value
    return values


def var_values(config: Config, overrides: dict[str, str] | None = None) -> dict[str, str]:
    """config `[vars]` + CLI 覆盖。"""
    settings = config.namespace("vars")
    values: dict[str, str] = {}
    for raw_name, raw_value in settings.items():
        name = _check_name(str(raw_name))
        if not isinstance(raw_value, str):
            raise DocGenError(E_CONFIG, f"[vars] {name} 需要字符串: {raw_value!r}")
        values[name] = raw_value
    if overrides:
        values.update(overrides)
    return values


def apply_vars(blocks: list[BlockNode], values: dict[str, str]) -> list[BlockNode]:
    """递归替换 [[var:...]]；未定义变量报错（不静默输出空串）。"""
    return _blocks(blocks, values)


def _blocks(blocks: list[BlockNode], values: dict[str, str]) -> list[BlockNode]:
    return [_block(block, values) for block in blocks]


def _block(block: BlockNode, values: dict[str, str]) -> BlockNode:
    if isinstance(block, NamedBlock):
        return replace(block, content=_blocks(block.content, values))
    if isinstance(block, BlockQuote):
        return replace(block, content=_blocks(block.content, values))
    if isinstance(block, ListBlock):
        items = [replace(item, content=_blocks(item.content, values)) for item in block.items]
        return replace(block, items=items)
    if isinstance(block, Table):
        cells = [
            [replace(cell, blocks=_blocks(cell.blocks, values)) for cell in row]
            for row in block.cells
        ]
        cell_nodes = [[_inlines(cell, values) for cell in row] for row in block.cell_nodes]
        return replace(block, cells=cells, cell_nodes=cell_nodes)
    if isinstance(block, (Heading, Paragraph)):
        return replace(block, content=_inlines(block.content, values))
    return block


def _inlines(nodes: list[InlineNode], values: dict[str, str]) -> list[InlineNode]:
    result: list[InlineNode] = []
    for node in nodes:
        if isinstance(node, Var):
            name = node.name
            if name not in values:
                raise DocGenError(
                    E_CONFIG,
                    f"变量未定义: {name}（用 --var {name}=... 或 [vars] {name}=...）",
                )
            result.append(Text(values[name]))
            continue
        if isinstance(node, Footnote):
            result.append(replace(node, content=_inlines(node.content, values)))
            continue
        if isinstance(node, (Styled, Link)):
            result.append(replace(node, content=_inlines(node.content, values)))
            continue
        result.append(node)
    return result
