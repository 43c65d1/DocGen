"""盲审模式：条件内容预处理（``[[anon:...]]`` / ``if-blind`` / ``if-public``）。

预处理放在解析之后、校验/渲染之前：被删掉的块不参与标题编号、目录、题注计数，
也不会触发校验错误。CLI ``build`` / ``check`` 的 ``--blind`` 与 ``[blind] enabled``
都会调用 :func:`apply_blind`。
"""

from __future__ import annotations

from dataclasses import replace

from .config import Config
from .errors import E_CONFIG, DocGenError
from .ir import (
    Anon,
    BlockNode,
    BlockQuote,
    Conditional,
    Heading,
    InlineNode,
    Link,
    ListBlock,
    NamedBlock,
    Paragraph,
    Styled,
    Table,
    Text,
)

__all__ = ["apply_blind", "blind_settings"]

#: 块级条件名：``\begin{if-public}`` 仅正常版；``\begin{if-blind}`` 仅盲审版
PUBLIC_BLOCK = "if-public"
BLIND_BLOCK = "if-blind"


def blind_settings(config: Config) -> tuple[bool, str]:
    """``[blind]``：返回 ``(enabled, placeholder)``；placeholder 默认 ``***``。"""
    settings = config.namespace("blind")
    raw = settings.get("enabled", False)
    if isinstance(raw, bool):
        enabled = raw
    else:
        text = str(raw).strip().lower()
        enabled = text in ("1", "true", "yes", "on")
    placeholder = settings.get("placeholder", "***")
    if not isinstance(placeholder, str):
        raise DocGenError(E_CONFIG, f"[blind] placeholder 需要字符串: {placeholder!r}")
    return enabled, placeholder


def apply_blind(
    blocks: list[BlockNode], *, enabled: bool, placeholder: str = "***"
) -> list[BlockNode]:
    """按模式过滤条件内容：``anon`` 换占位符，``if-public`` / ``if-blind`` 取其一。"""
    return _blocks(blocks, enabled=enabled, placeholder=placeholder)


def _blocks(blocks: list[BlockNode], *, enabled: bool, placeholder: str) -> list[BlockNode]:
    result: list[BlockNode] = []
    for block in blocks:
        if isinstance(block, NamedBlock) and block.name in (PUBLIC_BLOCK, BLIND_BLOCK):
            keep = (block.name == BLIND_BLOCK) == enabled
            if keep:
                result.extend(_blocks(block.content, enabled=enabled, placeholder=placeholder))
            continue
        result.append(_block(block, enabled=enabled, placeholder=placeholder))
    return result


def _block(block: BlockNode, *, enabled: bool, placeholder: str) -> BlockNode:
    if isinstance(block, NamedBlock):
        return replace(
            block, content=_blocks(block.content, enabled=enabled, placeholder=placeholder)
        )
    if isinstance(block, BlockQuote):
        return replace(
            block, content=_blocks(block.content, enabled=enabled, placeholder=placeholder)
        )
    if isinstance(block, ListBlock):
        items = [
            replace(item, content=_blocks(item.content, enabled=enabled, placeholder=placeholder))
            for item in block.items
        ]
        return replace(block, items=items)
    if isinstance(block, Table):
        cells = [
            [
                replace(cell, blocks=_blocks(cell.blocks, enabled=enabled, placeholder=placeholder))
                for cell in row
            ]
            for row in block.cells
        ]
        cell_nodes = [
            [_inlines(cell, enabled=enabled, placeholder=placeholder) for cell in row]
            for row in block.cell_nodes
        ]
        return replace(block, cells=cells, cell_nodes=cell_nodes)
    if isinstance(block, (Heading, Paragraph)):
        return replace(
            block, content=_inlines(block.content, enabled=enabled, placeholder=placeholder)
        )
    return block


def _inlines(nodes: list[InlineNode], *, enabled: bool, placeholder: str) -> list[InlineNode]:
    result: list[InlineNode] = []
    for node in nodes:
        if isinstance(node, Anon):
            result.append(Text(placeholder if enabled else node.text))
            continue
        if isinstance(node, Conditional):
            if (node.mode == "blind") == enabled:
                result.append(Text(node.text))
            continue
        if isinstance(node, (Styled, Link)):
            result.append(
                replace(
                    node,
                    content=_inlines(node.content, enabled=enabled, placeholder=placeholder),
                )
            )
            continue
        result.append(node)
    return result
