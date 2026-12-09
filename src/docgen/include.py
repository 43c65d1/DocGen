"""正文 include：``[[include:相对路径]]`` 的递归展开。

被包含文件按 DFM 独立解析，块按出现位置拼进 IR——标题编号、目录、题注与引用
编号因此跨文件连续。相对路径按**包含它的文件**所在目录解析；被包含文件里的图片
路径会改写成相对**主输入目录**的路径，保证渲染与校验共用同一个 ``base_dir``。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .encoding import decode_text
from .errors import E_CONFIG, E_SYNTAX, DocGenError
from .ir import (
    BlockNode,
    BlockQuote,
    CodeBlock,
    Formula,
    Heading,
    Image,
    ImageBlock,
    Include,
    InlineNode,
    Link,
    ListBlock,
    NamedBlock,
    Paragraph,
    Styled,
    StyleRule,
    Table,
)
from .normalize import normalize_text
from .parser.dfm import parse_dfm

__all__ = ["MAX_DEPTH", "expand_includes"]

#: include 嵌套深度上限（防递归失控）
MAX_DEPTH = 20


def expand_includes(
    path: Path, *, root: Path | None = None
) -> tuple[list[BlockNode], list[tuple[Path, list[BlockNode]]]]:
    """读入主文件并递归展开 include。

    返回 ``(合并后的块, [(文件, 该文件解析出的块)])``；后者供 ``check`` 逐文件
    校验（错误能带原文件名与行号）。``root`` 是相对路径基准，默认主文件目录。
    """
    root_dir = root.resolve() if root is not None else path.parent.resolve()
    files: list[tuple[Path, list[BlockNode]]] = []
    blocks = _load(path, root=root_dir, stack=(), files=files)
    return blocks, files


def _load(
    path: Path,
    *,
    root: Path,
    stack: tuple[Path, ...],
    files: list[tuple[Path, list[BlockNode]]],
) -> list[BlockNode]:
    resolved = path.resolve()
    if resolved in stack:
        raise DocGenError(E_CONFIG, f"include 循环引用: {path}")
    if len(stack) >= MAX_DEPTH:
        raise DocGenError(E_CONFIG, f"include 嵌套超过 {MAX_DEPTH} 层: {path}")
    text = _read_text(path)
    try:
        parsed = parse_dfm(text)
    except DocGenError as exc:
        raise DocGenError(
            exc.code, exc.message, file=str(path), line=exc.line, col=exc.col
        ) from None
    parsed = [_rewrite_block(block, path.parent, root) for block in parsed]
    files.append((path, parsed))
    return _expand_blocks(parsed, path.parent, root, stack + (resolved,), files)


def _read_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise DocGenError(E_CONFIG, f"include 文件不存在: {path}") from None
    except IsADirectoryError:
        raise DocGenError(E_CONFIG, f"include 目标不是文件: {path}") from None
    except OSError as exc:
        raise DocGenError(E_CONFIG, f"无法读取 include 文件: {path}: {exc}") from None
    return normalize_text(decode_text(raw, path=str(path)))


def _expand_blocks(
    blocks: list[BlockNode],
    base: Path,
    root: Path,
    stack: tuple[Path, ...],
    files: list[tuple[Path, list[BlockNode]]],
) -> list[BlockNode]:
    result: list[BlockNode] = []
    for block in blocks:
        if isinstance(block, Include):
            target = Path(block.path)
            if not target.is_absolute():
                target = base / target
            result.extend(_load(target, root=root, stack=stack, files=files))
            continue
        result.append(_expand_container(block, base, root, stack, files))
    return result


def _expand_container(
    block: BlockNode,
    base: Path,
    root: Path,
    stack: tuple[Path, ...],
    files: list[tuple[Path, list[BlockNode]]],
) -> BlockNode:
    """命名块 / 引用块 / 列表项 / 表格单元格里的 include 都要展开。"""
    if isinstance(block, NamedBlock):
        return replace(block, content=_expand_blocks(block.content, base, root, stack, files))
    if isinstance(block, BlockQuote):
        return replace(block, content=_expand_blocks(block.content, base, root, stack, files))
    if isinstance(block, ListBlock):
        items = [
            replace(item, content=_expand_blocks(item.content, base, root, stack, files))
            for item in block.items
        ]
        return replace(block, items=items)
    if isinstance(block, Table):
        # 用户自己写在单元格里的块由 validate 裁决（带文件:行）。这里只检查
        # **include 展开产生**的块：这些块在原文件里是独立块，validate 看不到
        # 「落进单元格」这件事。
        cells = []
        for row in block.cells:
            new_row = []
            for cell in row:
                markers = [child for child in cell.blocks if isinstance(child, Include)]
                expanded = _expand_blocks(cell.blocks, base, root, stack, files)
                if markers:
                    bad = [
                        type(child).__name__
                        for child in expanded
                        if not isinstance(
                            child,
                            (
                                Paragraph,
                                Heading,
                                ListBlock,
                                Formula,
                                CodeBlock,
                                ImageBlock,
                                Table,
                                StyleRule,
                            ),
                        )
                    ]
                    if bad:
                        raise DocGenError(
                            E_SYNTAX,
                            "include 到表格单元格的内容含不支持的块: "
                            + ", ".join(sorted(set(bad)))
                            + f"（{markers[0].path}）",
                            line=markers[0].source_line,
                        )
                new_row.append(replace(cell, blocks=expanded))
            cells.append(new_row)
        return replace(block, cells=cells)
    return block


def _rewrite_block(block: BlockNode, base: Path, root: Path) -> BlockNode:
    """把被包含文件里的相对图片路径改写为相对主输入目录（渲染/校验一致）。"""
    if isinstance(block, ImageBlock):
        return replace(block, src=_relative_src(block.src, base, root))
    if isinstance(block, (NamedBlock, BlockQuote)):
        return replace(
            block, content=[_rewrite_block(child, base, root) for child in block.content]
        )
    if isinstance(block, ListBlock):
        items = [
            replace(item, content=[_rewrite_block(child, base, root) for child in item.content])
            for item in block.items
        ]
        return replace(block, items=items)
    if isinstance(block, Table):
        cells = [
            [
                replace(cell, blocks=[_rewrite_block(child, base, root) for child in cell.blocks])
                for cell in row
            ]
            for row in block.cells
        ]
        cell_nodes = [
            [[_rewrite_inline(node, base, root) for node in cell] for cell in row]
            for row in block.cell_nodes
        ]
        return replace(block, cells=cells, cell_nodes=cell_nodes)
    if isinstance(block, (Heading, Paragraph)):
        return replace(block, content=[_rewrite_inline(node, base, root) for node in block.content])
    return block


def _rewrite_inline(node: InlineNode, base: Path, root: Path) -> InlineNode:
    if isinstance(node, Image):
        return replace(node, src=_relative_src(node.src, base, root))
    if isinstance(node, (Styled, Link)):
        return replace(node, content=[_rewrite_inline(child, base, root) for child in node.content])
    return node


def _relative_src(src: str, base: Path, root: Path) -> str:
    if not src or "://" in src or src.startswith("data:"):
        return src
    candidate = Path(src)
    if candidate.is_absolute():
        return src
    try:
        return (base / candidate).resolve().relative_to(root).as_posix()
    except ValueError:
        # 目标在 root 之外：用绝对路径，渲染器照常能读
        return str((base / candidate).resolve())
