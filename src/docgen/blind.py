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
)

__all__ = ["apply_blind", "blind_names", "blind_settings"]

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


def blind_names(config: Config) -> tuple[str, ...]:
    """``[blind] names``：构建期全文替换的人名（字符串或字符串列表）。"""
    settings = config.namespace("blind")
    raw = settings.get("names", [])
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (raw,) if raw.strip() else ()
    if not isinstance(raw, list):
        raise DocGenError(E_CONFIG, f"[blind] names 需要字符串列表: {raw!r}")
    for name in raw:
        if not isinstance(name, str) or not name.strip():
            raise DocGenError(E_CONFIG, f"[blind] names 需要非空字符串列表: {raw!r}")
    return tuple(str(name) for name in raw)


def apply_blind(
    blocks: list[BlockNode],
    *,
    enabled: bool,
    placeholder: str = "***",
    names: tuple[str, ...] = (),
) -> list[BlockNode]:
    """按模式过滤条件内容：``anon`` 换占位符、条件块取其一、全文人名替换。"""
    return _blocks(blocks, enabled=enabled, placeholder=placeholder, names=names)


def _blocks(
    blocks: list[BlockNode],
    *,
    enabled: bool,
    placeholder: str,
    names: tuple[str, ...],
) -> list[BlockNode]:
    result: list[BlockNode] = []
    for block in blocks:
        if isinstance(block, NamedBlock) and block.name in (PUBLIC_BLOCK, BLIND_BLOCK):
            keep = (block.name == BLIND_BLOCK) == enabled
            if keep:
                result.extend(
                    _blocks(
                        block.content,
                        enabled=enabled,
                        placeholder=placeholder,
                        names=names,
                    )
                )
            continue
        result.append(_block(block, enabled=enabled, placeholder=placeholder, names=names))
    return result


def _block(
    block: BlockNode, *, enabled: bool, placeholder: str, names: tuple[str, ...]
) -> BlockNode:
    if isinstance(block, NamedBlock):
        return replace(
            block,
            content=_blocks(block.content, enabled=enabled, placeholder=placeholder, names=names),
        )
    if isinstance(block, BlockQuote):
        return replace(
            block,
            content=_blocks(block.content, enabled=enabled, placeholder=placeholder, names=names),
        )
    if isinstance(block, ListBlock):
        items = [
            replace(
                item,
                content=_blocks(
                    item.content, enabled=enabled, placeholder=placeholder, names=names
                ),
            )
            for item in block.items
        ]
        return replace(block, items=items)
    if isinstance(block, Table):
        cells = [
            [
                replace(
                    cell,
                    blocks=_blocks(
                        cell.blocks, enabled=enabled, placeholder=placeholder, names=names
                    ),
                )
                for cell in row
            ]
            for row in block.cells
        ]
        cell_nodes = [
            [_inlines(cell, enabled=enabled, placeholder=placeholder, names=names) for cell in row]
            for row in block.cell_nodes
        ]
        return replace(block, cells=cells, cell_nodes=cell_nodes)
    if isinstance(block, (Heading, Paragraph)):
        return replace(
            block,
            content=_inlines(block.content, enabled=enabled, placeholder=placeholder, names=names),
        )
    return block


def _inlines(
    nodes: list[InlineNode],
    *,
    enabled: bool,
    placeholder: str,
    names: tuple[str, ...],
) -> list[InlineNode]:
    result: list[InlineNode] = []
    for node in nodes:
        if isinstance(node, Anon):
            result.append(Text(placeholder if enabled else node.text))
            continue
        if isinstance(node, Conditional):
            if (node.mode == "blind") == enabled:
                text = _replace_names(node.text, names, placeholder) if enabled else node.text
                result.append(Text(text))
            continue
        if isinstance(node, Footnote):
            result.append(
                replace(
                    node,
                    content=_inlines(
                        node.content,
                        enabled=enabled,
                        placeholder=placeholder,
                        names=names,
                    ),
                )
            )
            continue
        if isinstance(node, (Styled, Link)):
            result.append(
                replace(
                    node,
                    content=_inlines(
                        node.content,
                        enabled=enabled,
                        placeholder=placeholder,
                        names=names,
                    ),
                )
            )
            continue
        if enabled and names and isinstance(node, Text):
            result.append(Text(_replace_names(node.content, names, placeholder)))
            continue
        result.append(node)
    return result


def _replace_names(text: str, names: tuple[str, ...], placeholder: str) -> str:
    """按长度从长到短替换，避免「张三」被「张三丰」的规则拆坏。"""
    for name in sorted(names, key=len, reverse=True):
        text = text.replace(name, placeholder)
    return text
