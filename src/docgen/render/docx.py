"""IR -> Word（.docx）。

渲染层只认 IR + config：

- 块级节点用 Word 样式承载（``Heading1``…``Heading6``、``Normal``、``Quote``）；
- 行内样式（``Styled``）的**最终值来自 config**，逐 run 写入字体/加粗/斜体/颜色，
  于是「输出中的样式属性 == config 声明值」这条不变量可以直接在 XML 上断言；
- 所有 OOXML 片段走 :mod:`docgen.render.ooxml`，本模块不直接拼 XML。

W0 覆盖：标题、段落、行内样式、代码块、列表、引用、分隔线、分页、表格。
后续阶段补：数学（OMML）、编号/题注/交叉引用、脚注、分节/页眉页脚、目录。
"""

from __future__ import annotations

import io
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from docx.oxml import OxmlElement

from ..config import INLINE_STYLE_NAMES, Config, build_style_table
from ..errors import E_CONFIG, E_UNKNOWN_STYLE, DocGenError
from ..ir import (
    Anon,
    AuxLine,
    Bibliography,
    BlockNode,
    BlockQuote,
    Break,
    CaptionList,
    CellBorder,
    Cite,
    Code,
    CodeBlock,
    Conditional,
    DiagonalHeader,
    Endnote,
    Footnote,
    Formula,
    Heading,
    Image,
    ImageBlock,
    Include,
    InlineNode,
    Link,
    ListBlock,
    ListItem,
    Math,
    NamedBlock,
    PageBreak,
    Paragraph,
    Ref,
    RowHeight,
    SectionBreak,
    Styled,
    StyleRule,
    Table,
    TableCell,
    TableOption,
    Text,
    ThematicBreak,
    Toc,
    Var,
)
from ..media import EMU_PER_INCH, read_image_info
from ..numbering import CAPTION_KINDS, caption_kind
from .math import latex_to_omml, math_settings
from .ooxml import (
    FLOAT_DEFAULT_DIST,
    FLOAT_WRAPS,
    allocate_list_num_id,
    append_field,
    append_omml,
    append_text,
    apply_font,
    apply_three_line_borders,
    character_spacing_values,
    clean_document_xml,
    drop_empty_runs,
    length_from_text,
    make_bookmark_end,
    make_bookmark_start,
    make_caption_field,
    make_math_paragraph,
    make_page_break,
    make_reference_field,
    page_content_width,
    parse_line_spacing,
    repeat_table_header,
    set_cell_alignment,
    set_cell_border,
    set_cell_vertical_alignment,
    set_cell_width,
    set_character_spacing,
    set_floating_picture,
    set_list_numbering,
    set_paragraph_alignment,
    set_paragraph_border,
    set_paragraph_indent,
    set_paragraph_numbering_none,
    set_paragraph_shading,
    set_paragraph_spacing,
    set_picture_crop,
    set_row_cant_split,
    set_row_height,
    set_run_border,
    set_run_shading,
    set_table_autofit,
    set_table_borders,
    set_table_cell_margins,
    set_table_width,
)
from .template import NOTE_STYLE_NAME, create_document

__all__ = ["render_docx", "render_docx_bytes"]

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

#: 代码块缺省等宽字体（config 没声明 font.name 时兜底）
DEFAULT_MONO_FONT = "Consolas"

#: 行内代码的默认底纹（与代码块的 F5F5F5 略区分；config 可覆盖或置空关闭）
DEFAULT_INLINE_CODE_FILL = "F2F2F2"

#: ``[image] dpi`` 缺省值：Word 对没有分辨率信息的图片按 96 DPI 插入（屏幕口径）
DEFAULT_IMAGE_DPI = 96


def render_docx(
    blocks: list[BlockNode],
    config: Config,
    output: Path,
    template: Path | None = None,
    base_dir: Path | None = None,
    refs: Path | None = None,
) -> Path:
    """渲染为 ``.docx`` 文件，返回写入路径。"""
    data = render_docx_bytes(blocks, config, template, base_dir, refs)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return output


def render_docx_bytes(
    blocks: list[BlockNode],
    config: Config,
    template: Path | None = None,
    base_dir: Path | None = None,
    refs: Path | None = None,
) -> bytes:
    """渲染到内存（测试用，避免落盘）。

    收尾顺序：存盘 → 删 ``stylesWithEffects`` 部件 → 清理多余的命名空间声明
    → 注入脚注部件。
    """
    from .footnotes import inject_endnotes, inject_footnotes
    from .template import _strip_effects_part

    document, _footnotes, state = _build_document(blocks, config, template, base_dir, refs)
    buffer = io.BytesIO()
    document.save(buffer)
    data = buffer.getvalue()
    drop_part = getattr(document, "_docgen_drop_part", "")
    if drop_part:
        data = _strip_effects_part(data, drop_part)
    data = _rewrite_zips_part(data, "word/document.xml", clean_document_xml)
    footnote_style = state.styles.get("footnote")
    data = inject_footnotes(
        data, state.footnotes, style=footnote_style if isinstance(footnote_style, dict) else None
    )
    endnote_style = state.styles.get("endnote")
    return inject_endnotes(
        data, state.endnotes, style=endnote_style if isinstance(endnote_style, dict) else None
    )


def _rewrite_zips_part(data: bytes, name: str, transform: Any) -> bytes:
    """把 zip 里某个部件的字节替换成 ``transform(旧字节)``。"""
    import zipfile

    source = zipfile.ZipFile(io.BytesIO(data))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            payload = source.read(item.filename)
            if item.filename == name:
                payload = transform(payload)
            target.writestr(item, payload)
    source.close()
    return buffer.getvalue()


def _build_document(
    blocks: list[BlockNode],
    config: Config,
    template: Path | None,
    base_dir: Path | None,
    refs: Path | None = None,
) -> tuple[Any, list[Any], _RenderState]:
    document = create_document(config, template)
    # 内容里有 [[sectionbreak]] 时按需建节，内容才能分进前面的节；
    # 否则沿用旧行为（一次建好所有节）。
    lazy = _has_section_break(blocks)
    sections = _apply_sections(document, config, lazy=lazy)
    state = _RenderState(
        document=document,
        config=config,
        styles=build_style_table(config),
        base_dir=base_dir,
    )
    state.sections = sections
    state.blocks = blocks
    # 域缓存值：渲染时把真实编号写进产物，别指望查看器去更新域
    from ..numbering import (
        baked_fields,
        baked_heading_labels,
        caption_numbering_mode,
        caption_numbers,
        equation_numbers,
        subfigure_numbers,
    )

    state.caption_fields = baked_fields(blocks, config)
    state.caption_numbers = caption_numbers(blocks, config)
    state.caption_static = caption_numbering_mode(config) == "chapter"
    state.heading_labels = baked_heading_labels(blocks, config)
    from ..numbering import toc_static

    if toc_static(config):
        state.toc_entries, state.heading_bookmarks = _static_toc_entries(
            blocks, state.heading_labels
        )
    state.equation_numbers = equation_numbers(blocks, config)
    state.subfigure_labels = set(subfigure_numbers(blocks, config))
    # 文献引用：先分配编号、生成条目（没有 [[cite:]] 时为 None）
    from ..bibliography import has_bibliography_marker, plan_bibliography

    state.bibliography = plan_bibliography(blocks, config, base_dir=base_dir, refs=refs)
    _render_blocks(state, blocks)
    if state.bibliography is not None and not has_bibliography_marker(blocks):
        # 没写 [[bibliography]]：参考文献表追加到文末
        _render_bibliography(state)
    sections.finish()
    from .notes import apply_note_settings

    apply_note_settings(document, config)
    _ensure_update_fields(document)
    _normalise_root(document)
    return document, state.footnotes, state


def _apply_sections(document: Any, config: Config, *, lazy: bool = False) -> Any:
    """``[[sections]]``：设置纸张/页边距/页码/页眉页脚（无配置时保持默认）。"""
    from .sections import apply_sections

    raw = config.extra.get("sections")
    specs = [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []
    return apply_sections(document, specs, lazy=lazy)


def _has_section_break(blocks: list[BlockNode]) -> bool:
    """内容里有没有 ``[[sectionbreak]]``（含嵌套在命名块/引用里的）。"""
    for block in blocks:
        if isinstance(block, SectionBreak):
            return True
        children = getattr(block, "content", None)
        if isinstance(children, list) and _has_section_break(children):
            return True
        items = getattr(block, "items", None)
        if isinstance(items, list):
            for item in items:
                if _has_section_break(item.content):
                    return True
    return False


def _normalise_root(document: Any) -> list[str]:
    """渲染完成后整理根元素的命名空间声明（见 ``normalise_document_root``）。"""
    from .ooxml import normalise_document_root

    return normalise_document_root(document)


class _RenderState:
    __slots__ = (
        "_bookmark_id",
        "base_dir",
        "bibliography",
        "blocks",
        "caption_fields",
        "caption_numbers",
        "caption_static",
        "config",
        "default_east_asia",
        "doc_settings",
        "document",
        "endnote_reference_maker",
        "endnotes",
        "equation_numbers",
        "float_height",
        "footnote_reference_maker",
        "footnotes",
        "heading_bookmarks",
        "heading_labels",
        "math_engine",
        "math_on_fail",
        "math_xsl",
        "sections",
        "styles",
        "subfigure_labels",
        "toc_entries",
    )

    def __init__(
        self,
        document: Any,
        config: Config,
        styles: dict[str, dict[str, Any]],
        base_dir: Path | None,
    ) -> None:
        self.document = document
        self.config = config
        self.styles = styles
        self.subfigure_labels: set[str] = set()
        self.base_dir = base_dir
        self.doc_settings = dict(config.document)
        self.math_engine, self.math_on_fail, self.math_xsl = math_settings(config)
        self.sections: Any = None
        self.blocks: list[BlockNode] = []
        self.equation_numbers: dict[int, str] = {}
        self.float_height = 251658240
        self.endnotes: list[str] = []
        self.endnote_reference_maker: Any = None
        self.caption_fields: dict[str, str] = {}
        self.caption_numbers: dict[str, str] = {}
        self.caption_static = False
        self.heading_labels: dict[int, str] = {}
        self.heading_bookmarks: dict[int, str] = {}
        self.toc_entries: list[tuple[int, str, str, str]] = []
        self.bibliography: Any = None
        self._bookmark_id = 1000
        self.footnotes: list[Any] = []
        self.footnote_reference_maker: Any = None
        # 可选的配置键：代码块等场景要显式指定中文字体时用
        self.default_east_asia = str(config.document.get("font.east_asia", "")) or None

    def next_bookmark_id(self) -> int:
        self._bookmark_id += 1
        return self._bookmark_id

    def next_float_height(self) -> int:
        """浮动图片的叠放次序：每张图递增，多张浮动图之间顺序稳定。"""
        self.float_height += 1
        return self.float_height

    def new_list_num_id(self) -> int | None:
        """给一个有序列表分配**独立的**编号实例，让它从 1 开始。

        逻辑在 :func:`ooxml.allocate_list_num_id`（要点：复用 ``List Number``
        样式指向的 ``abstractNum`` 保住外观，只追加一个新的 ``w:num``）。
        返回 ``None`` 时调用方退回“只挂样式”的老行为，构建不会失败。
        """
        return allocate_list_num_id(self.document)


# --------------------------------------------------------------------------
# 块级
# --------------------------------------------------------------------------
def _render_blocks(state: _RenderState, blocks: list[BlockNode]) -> None:
    for index, block in enumerate(blocks):
        previous = blocks[index - 1] if index else None
        following = blocks[index + 1] if index + 1 < len(blocks) else None
        _render_block(state, block, previous=previous, following=following)


def _render_block(
    state: _RenderState,
    block: BlockNode,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    """渲染一个块级节点。

    ``previous`` / ``following``：紧邻的前后块，用于两类排版约束：

    - 图片后面的图题：图片段落要 ``keepNext``（见 :func:`_renders_as_caption`）；
    - 表格前后的段落：Word 表格没有段距属性，间距要写到相邻段落上
      （见 :func:`_apply_table_gap`）。
    """
    if isinstance(block, Heading):
        _render_heading(state, block, previous=previous, following=following)
    elif isinstance(block, Bibliography):
        _render_bibliography(state)
    elif isinstance(block, CaptionList):
        _render_caption_list(state, block)
    elif isinstance(block, Paragraph):
        paragraph = state.document.add_paragraph()
        _apply_body_paragraph(state, paragraph, previous=previous, following=following)
        _render_inlines(state, paragraph, block.content, None)
    elif isinstance(block, ListBlock):
        _render_list(state, block)
    elif isinstance(block, CodeBlock):
        _render_code_block(state, block)
    elif isinstance(block, Formula):
        _render_formula(state, block)
    elif isinstance(block, ImageBlock):
        _render_image_block(state, block, following=following)
    elif isinstance(block, ThematicBreak):
        _render_thematic_break(state)
    elif isinstance(block, PageBreak):
        _render_page_break(state)
    elif isinstance(block, SectionBreak):
        _render_section_break(state)
    elif isinstance(block, BlockQuote):
        _render_block_quote(state, block)
    elif isinstance(block, Table):
        _render_table(state, block)
    elif isinstance(block, Include):
        raise DocGenError(
            E_CONFIG,
            f"[[include:{block.path}]] 未展开（请用 docgen build/check，或先调用 include.expand_includes）",
        )
    elif isinstance(block, StyleRule):
        _render_style_rule(state, block)
    elif isinstance(block, NamedBlock):
        _render_named_block(state, block, previous=previous, following=following)
    elif isinstance(block, Toc):
        _render_toc(state)


def _renders_as_caption(block: BlockNode | None) -> bool:
    """这个块会不会渲染成**题注段落**（与 :func:`_render_named_block` 的分支一致）。

    用来判断图片后面是否紧跟图题：是的话图片段落要 ``keepNext``。
    """
    if not isinstance(block, NamedBlock) or not block.label:
        return False
    from ..numbering import CAPTION_KINDS, caption_kind

    kind = caption_kind(block)
    # equation 走公式/编号分支，不会渲染成 Caption 段落
    return kind != "equation" and kind in CAPTION_KINDS


def _render_heading(
    state: _RenderState,
    block: Heading,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    level = max(1, min(9, block.level))
    # 用样式「名」（Heading 1）而不是 style_id：python-docx 1.2 起后者会告警
    paragraph = state.document.add_paragraph(style=f"Heading {level}")
    paragraph.paragraph_format.keep_with_next = True
    # 标题只吃「对齐 + 段距」：不该继承正文的行距与首行缩进
    properties = {**state.doc_settings, **state.styles.get(f"heading{level}", {})}
    _apply_paragraph_properties(paragraph, properties, keys=("alignment", "space"))
    _apply_table_gap(state, paragraph, previous=previous, following=following)
    label = None if block.unnumbered else state.heading_labels.get(id(block))
    if block.unnumbered:
        # decimal 模式的编号挂在 HeadingN 样式上：这一段显式关掉
        set_paragraph_numbering_none(paragraph)
    elif label:
        # chapter/chinese 预设：编号在构建期烘焙成文本（与题注/文献编号同一思路），
        # 样式上的 numPr 已关闭；这里再显式清一次，防止母版样式残留。
        set_paragraph_numbering_none(paragraph)
        separator = "" if label.endswith(("、", "）", ")")) else " "
        paragraph.add_run(label + separator)
    _render_inlines(state, paragraph, block.content, f"heading{level}")
    bookmark = state.heading_bookmarks.get(id(block))
    if bookmark:
        # static 目录的 PAGEREF 要一个包住标题内容的书签
        set_paragraph_bookmark(paragraph, bookmark, state.next_bookmark_id())


def _body_font_points(state: _RenderState) -> float:
    """正文字号（pt）：悬挂缩进的字符数 → twips 换算用。"""
    properties = {**state.doc_settings, **state.styles.get("body", {})}
    font = properties.get("font")
    font = font if isinstance(font, dict) else {}
    size = font.get("size", properties.get("font.size"))
    if size is None:
        return 12.0
    from ..units import to_points

    try:
        return float(to_points(size).pt)
    except DocGenError:
        return 12.0


def _apply_body_paragraph(
    state: _RenderState,
    paragraph: Any,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    """正文段落：把 body 样式与 ``[document]`` 的段落级属性写进去。

    document 的值作为兜底，body 样式覆盖它（config 只有一个真源，但层级不同）。
    字体类属性不在这里写——它们进 ``Normal`` 样式（见
    :func:`template.apply_document_defaults`），否则每个 run 都要重复一遍。

    ``previous`` / ``following`` 用来实现「表格与相邻段落的间距」：Word 的表格
    没有段距属性，只能由表格前后的段落各写一条。
    """
    properties = {**state.doc_settings, **state.styles.get("body", {})}
    _apply_paragraph_properties(paragraph, properties)
    _apply_table_gap(state, paragraph, previous=previous, following=following)


def _apply_paragraph_properties(
    paragraph: Any,
    properties: dict[str, Any],
    *,
    keys: tuple[str, ...] = (
        "space",
        "line_spacing",
        "first_line_chars",
        "left_chars",
        "alignment",
    ),
) -> None:
    """写段落级键：段前段后 / ``line_spacing`` / ``first_line_chars`` / ``left_chars`` / ``alignment``。

    ``keys`` 用来限制哪些键生效：标题只取对齐与段距（不该继承正文的行距/首行缩进）。

    正文段落、题注段落共用——两处如果各写一套，很容易只在一处生效
    （「config 写了但不生效」的老毛病）。
    """
    if "space" in keys:
        before = properties.get("space_before")
        if before is not None:
            _apply_space(paragraph, "before", before)
        after = properties.get("space_after")
        if after is not None:
            _apply_space(paragraph, "after", after)
    if "line_spacing" in keys:
        spacing = properties.get("line_spacing")
        if spacing is not None:
            set_paragraph_spacing(paragraph, line_spacing=spacing)
    if "first_line_chars" in keys:
        indent = properties.get("first_line_chars")
        if indent is not None:
            set_paragraph_indent(paragraph, first_line_chars=int(indent))
    if "left_chars" in keys:
        left = properties.get("left_chars")
        if left is not None:
            set_paragraph_indent(paragraph, left_chars=int(left))
    if "alignment" in keys:
        alignment = properties.get("alignment")
        if alignment:
            set_paragraph_alignment(paragraph, _normalise_alignment(str(alignment)))
    _apply_style_paragraph_extras(paragraph, properties)


#: 段前段后的行单位写法：``0.5 line`` / ``1行``（也接受 ``lines``）
_LINE_UNIT = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(?:lines?|行)\s*$", re.IGNORECASE)


def _apply_space(paragraph: Any, edge: str, value: Any) -> None:
    """按 config 值写段前/段后；单位决定走 ``w:before`` 还是 ``w:beforeLines``。

    - ``"6pt"`` / ``"12px"`` / ``"0.2cm"`` / 裸数字（按磅）→ ``w:before`` / ``w:after``；
    - ``"0.5 line"`` / ``"1行"`` → ``w:beforeLines`` / ``w:afterLines``（百分之一行）。

    解析失败时**报错**而不是静默丢弃——「写了不生效」正是这次要消灭的问题。
    """
    match = _LINE_UNIT.match(str(value))
    if match:
        lines = float(match.group(1))
        if edge == "before":
            set_paragraph_spacing(paragraph, before_lines=lines)
        else:
            set_paragraph_spacing(paragraph, after_lines=lines)
        return

    text = str(value).strip()
    length = length_from_text(text)
    if length is None:
        try:
            length = length_from_text(f"{float(text)}pt")
        except ValueError:
            length = None
    if length is None:
        raise DocGenError(
            E_CONFIG,
            f"无法解析段前/段后数值: {value!r}（支持 6pt / 12px / 0.2cm / 0.5 line）",
        )
    if edge == "before":
        set_paragraph_spacing(paragraph, before_points=length.pt)
    else:
        set_paragraph_spacing(paragraph, after_points=length.pt)


def _apply_table_gap(
    state: _RenderState,
    paragraph: Any,
    *,
    previous: BlockNode | None,
    following: BlockNode | None,
) -> None:
    """表格与相邻段落的间距（``[table] space_before`` / ``space_after``）。

    Word 的表格**没有**「表格前/后间距」属性，标准做法是：表格**前**的段落写段后距、
    表格**后**的段落写段前距。这里就按这个约定映射，于是「表格底线与正文紧贴」
    可以用一行 config 解决。
    """
    if not isinstance(previous, Table) and not isinstance(following, Table):
        return
    properties = _table_properties(state)
    if isinstance(previous, Table):
        value = properties.get("space_after")
        if value is not None:
            _apply_space(paragraph, "before", value)
    if isinstance(following, Table):
        value = properties.get("space_before")
        if value is not None:
            _apply_space(paragraph, "after", value)


#: config 里常见的对齐写法 → OOXML ``w:jc`` 的取值
ALIGNMENT_VALUES = {
    "left": "left",
    "start": "left",
    "right": "right",
    "end": "right",
    "center": "center",
    "centre": "center",
    "justify": "both",
    "both": "both",
    "distribute": "distribute",
}


def _normalise_alignment(value: str) -> str:
    """对齐值归一化：接受 ``justify`` 这类习惯写法，非法值退回 ``left``。

    不抛错是有意的：对齐是纯外观，写错不该让整篇文档构建失败；
    但也不静默丢弃——非法值按左对齐处理，并可通过 ``dump-styles`` 看到原值。
    """
    return ALIGNMENT_VALUES.get(value.strip().lower(), "left")


def _render_list(state: _RenderState, block: ListBlock) -> None:
    """渲染列表。

    有序列表**每个列表一个独立编号实例**（``w:num``）：Markdown 里两个列表是两段
    独立的列表，Word 里也应各自从 1 开始。原先所有段落共用 ``List Number`` 样式自带
    的 ``numId``，于是全文连续编号（第 2 段列表接着第 1 段往下数）——这是缺陷，
    不是设计。详见 ``_allocate_list_num_id``。
    """
    num_id = state.new_list_num_id() if block.ordered else None
    for item in block.items:
        _render_list_item(state, item, ordered=block.ordered, level=0, num_id=num_id)


def _render_list_item(
    state: _RenderState,
    item: ListItem,
    *,
    ordered: bool,
    level: int,
    num_id: int | None = None,
) -> None:
    base = "List Number" if ordered else "List Bullet"
    style = base if level == 0 else f"{base} {min(level + 1, 3)}"

    first = item.content[0] if item.content else None
    paragraph = state.document.add_paragraph(style=style)
    if ordered and num_id is not None:
        set_list_numbering(paragraph, num_id=num_id, level=level)
    if isinstance(first, Paragraph):
        _render_inlines(state, paragraph, first.content, None)
    elif first is not None:
        _render_block(state, first)

    for block in item.content[1:]:
        if isinstance(block, ListBlock):
            # 嵌套列表是**另一个**列表：有序时它也该从 1 开始
            nested_num_id = state.new_list_num_id() if block.ordered else None
            for nested in block.items:
                _render_list_item(
                    state,
                    nested,
                    ordered=block.ordered,
                    level=level + 1,
                    num_id=nested_num_id,
                )
        else:
            _render_block(state, block)


def _render_code_block(state: _RenderState, block: CodeBlock) -> None:
    properties = _code_properties(state, block.language)
    paragraph = state.document.add_paragraph()
    set_paragraph_spacing(paragraph, line_spacing=1.0)
    run = paragraph.add_run(block.content.rstrip("\n"))
    # eastAsia 留给样式链：等宽字体没有中文字形
    _apply_run_style(state, run, properties, east_asia=False)
    if "font.name" not in properties and "font" not in properties:
        # 只设西文字体：把 eastAsia 留给样式链，否则代码块里的中文会掉字体
        apply_font(run, DEFAULT_MONO_FONT, east_asia=state.default_east_asia)

    # 背景与边框：config 里可以写 ``background = "F5F5F5"``、``border = "CCCCCC"``
    fill = properties.get("background") or properties.get("shading.fill")
    if isinstance(fill, str) and fill:
        set_paragraph_shading(paragraph, fill)
    border = properties.get("border")
    if isinstance(border, str) and border:
        for edge in ("top", "left", "bottom", "right"):
            set_paragraph_border(paragraph, edge, color=border)


def _math_fallback(state: _RenderState, paragraph: Any, latex: str) -> bool:
    """公式转 OMML 失败时的兜底：``[math] fallback = "image"`` 画 PNG，否则 LaTeX 文本。

    返回 ``True`` 表示已写入（图片或文本），调用方不需要再处理。
    """
    if state.math_on_fail == "image":
        from .math import render_mathtext_png

        data = render_mathtext_png(latex)
        if data is not None:
            from io import BytesIO

            from docx.shared import Cm

            try:
                paragraph.add_run().add_picture(BytesIO(data), height=Cm(0.6))
            except Exception:  # noqa: BLE001 - 图片写入失败退回文本
                data = None
            if data is not None:
                return True
    paragraph.add_run(latex).font.italic = True
    return True


def _render_formula(state: _RenderState, block: Formula) -> None:
    """块级公式：编号模式走三列表格；否则 LaTeX → OMML 居中段落。"""
    number = state.equation_numbers.get(id(block))
    if number:
        _render_numbered_table(state, block, number)
        return
    paragraph = state.document.add_paragraph()
    result = latex_to_omml(
        block.latex.strip(),
        engine=state.math_engine,
        on_fail=state.math_on_fail,
        xsl_path=state.math_xsl,
    )
    if result.ok and make_math_paragraph(paragraph, result.omml or ""):
        return
    set_paragraph_indent(paragraph, first_line_chars=0)
    _math_fallback(state, paragraph, block.latex.strip())


def _render_image_block(
    state: _RenderState, block: ImageBlock, *, following: BlockNode | None = None
) -> None:
    """块级图片。紧跟图题时把两者绑成**不可跨页**的整体。

    学术排版的基本要求：图片与它的图题必须同页、图题紧贴图片下方。
    Word 里靠 ``w:keepNext``（段落与下一段同页）实现——原先只有标题设了它，
    图片没有，于是分页时会出现「图片在上一页、图题在下一页」。

    ``wrap=``（或 ``[image] wrap``）出现时改成**浮动图片**：段落只当锚点，
    文字按环绕方式绕排（见 :func:`docgen.render.ooxml.set_floating_picture`）。
    """
    paragraph = state.document.add_paragraph()
    width = block.width or _image_setting(state, "width")
    crop = _image_crop(state, block)
    floating = _image_float(state, block)
    if floating is None:
        align = block.align or _image_setting(state, "align")
        if align:
            set_paragraph_alignment(paragraph, align)
        # 图片与正文的间距：``[image] space_before`` / ``space_after``
        for key, edge in (("space_before", "before"), ("space_after", "after")):
            value = _image_setting(state, key)
            if value:
                _apply_space(paragraph, edge, value)
        _add_picture(state, paragraph, block.src, width=width, crop=crop)
    else:
        # 浮动图片：位置由锚点（positionH/positionV）决定，段距与段落对齐不再生效
        _add_picture(state, paragraph, block.src, width=width, crop=crop)
        set_floating_picture(
            paragraph,
            wrap=floating["wrap"],
            align=floating["align"],
            dist=floating["dist"],
            offset=floating["offset"],
            relative_height=state.next_float_height(),
        )
    if _renders_as_caption(following):
        paragraph.paragraph_format.keep_with_next = True


def _image_float(state: _RenderState, block: ImageBlock) -> dict[str, Any] | None:
    """浮动图片参数：``wrap=`` 为空返回 ``None``（按 inline 渲染）。

    值来自标记属性或 ``[image]`` 配置；非法值报 ``E5001``（写错不静默）。
    """
    wrap = (block.wrap or _image_setting(state, "wrap")).strip().lower()
    if not wrap:
        return None
    if wrap not in FLOAT_WRAPS:
        raise DocGenError(
            E_CONFIG,
            f"[image] wrap 不支持: {wrap!r}（可用 {' / '.join(FLOAT_WRAPS)}）",
        )
    align = _normalise_alignment((block.align or _image_setting(state, "align")).strip())
    dist = _image_length(state, block.dist, "dist", FLOAT_DEFAULT_DIST, allow_negative=False)
    offset = _image_length(state, block.vpos, "vpos", 0, allow_negative=True)
    return {"wrap": wrap, "align": align, "dist": dist, "offset": offset}


def _image_length(
    state: _RenderState,
    attribute: str,
    key: str,
    default: int,
    *,
    allow_negative: bool,
) -> int:
    """``dist=`` / ``vpos=``：标记属性 > ``[image] <key>`` > 默认值（EMU）。"""
    text = (attribute or _image_setting(state, key)).strip()
    if not text:
        return default
    length = length_from_text(text)
    if length is None:
        raise DocGenError(
            E_CONFIG,
            f"[image] {key} 无法识别: {text!r}（带单位，如 0.2cm）",
        )
    value = int(length)
    if value < 0 and not allow_negative:
        raise DocGenError(E_CONFIG, f"[image] {key} 不能为负数: {text!r}")
    return value


def _image_setting(state: _RenderState, key: str) -> str:
    """``[image]`` 配置：尺寸/对齐的默认值。"""
    settings = state.config.extra.get("image")
    if isinstance(settings, dict):
        value = settings.get(key)
        if value:
            return str(value)
    return ""


def _image_crop(state: _RenderState, block: ImageBlock) -> tuple[int, int, int, int] | None:
    """``crop=``：按百分比裁剪，返回 ``(left, top, right, bottom)``（1/1000 百分比）。

    写法与 CSS 简写一致：一个值 = 四边相同，四个值 = 上 / 右 / 下 / 左。
    裁剪在缩放之前生效，所以 ``width=`` 指的是**裁剪后**的显示宽度。
    """
    text = (block.crop or _image_setting(state, "crop")).strip()
    if not text:
        return None
    parts = [part.strip().rstrip("%").strip() for part in text.split(",")]
    if len(parts) not in (1, 4):
        raise DocGenError(
            E_CONFIG,
            f"[image] crop 需要 1 个或 4 个百分比: {text!r}"
            "（如 crop=10 或 crop=10,5,10,5，顺序为上右下左）",
        )
    if len(parts) == 1:
        parts = parts * 4
    values: list[int] = []
    for part in parts:
        try:
            percent = float(part)
        except ValueError:
            raise DocGenError(
                E_CONFIG, f"[image] crop 无法识别: {part!r}（用百分比数字，如 10 或 10%）"
            ) from None
        if not 0.0 <= percent <= 100.0:
            raise DocGenError(E_CONFIG, f"[image] crop 每边需在 0–100 之间: {part!r}")
        values.append(round(percent * 1000))
    top, right, bottom, left = values
    if left + right >= 100000 or top + bottom >= 100000:
        raise DocGenError(E_CONFIG, f"[image] crop 相对两边之和需小于 100%: {text!r}")
    return (left, top, right, bottom)


def _image_default_dpi(state: _RenderState) -> int:
    """``[image] dpi``：只用于**没有内嵌分辨率**的图片（PNG/JPEG 自己带 DPI 时以文件为准）。

    直接读 ``[image]`` 原表：``_image_setting`` 把 ``0`` 当「没写」，而这里要报错。
    """
    settings = state.config.extra.get("image")
    raw = settings.get("dpi") if isinstance(settings, dict) else None
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return DEFAULT_IMAGE_DPI
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value <= 0:
        raise DocGenError(E_CONFIG, f"[image] dpi 需要正整数: {text!r}")
    return value


def _picture_native_size(path: Path, fallback_dpi: int) -> tuple[int, int] | None:
    """按内嵌 DPI 换算物理尺寸（EMU）；PNG / JPEG 之外的格式返回 ``None``。

    返回 ``None`` 时调用方沿用 python-docx 的默认尺寸（GIF/BMP/TIFF 没有解析 DPI，
    SVG/WebP 也走这条兜底路径）。
    """
    info = read_image_info(path)
    if info is None:
        return None
    horz, vert = info.dpi if info.dpi is not None else (fallback_dpi, fallback_dpi)
    return (
        round(info.px_width * EMU_PER_INCH / horz),
        round(info.px_height * EMU_PER_INCH / vert),
    )


def _add_picture(
    state: _RenderState,
    paragraph: Any,
    src: str,
    width: str = "",
    crop: tuple[int, int, int, int] | None = None,
) -> None:
    """图片：相对路径按源文件所在目录解析；``width`` 支持 ``2cm`` / ``1in`` / ``120px``。

    ``width`` 缺省时按图片内嵌 DPI 算物理尺寸（分辨率缺失用 ``[image] dpi``，默认 96，
    与 Word 插入同口径）；``crop`` 是 ``(left, top, right, bottom)``（1/1000 百分比），
    非空时写进 ``a:srcRect``。
    """
    candidate = Path(src)
    if not candidate.is_absolute() and state.base_dir is not None:
        candidate = state.base_dir / src
    if not candidate.is_file():
        paragraph.add_run(f"[图片缺失: {src}]")
        return
    run = paragraph.add_run()
    length = length_from_text(width) if width else None
    if length is not None:
        run.add_picture(str(candidate), width=length)
    else:
        native = _picture_native_size(candidate, _image_default_dpi(state))
        if native is None:
            run.add_picture(str(candidate))
        else:
            run.add_picture(str(candidate), width=native[0], height=native[1])
    if crop is not None:
        set_picture_crop(paragraph, left=crop[0], top=crop[1], right=crop[2], bottom=crop[3])


_PARA_BORDER_STYLES = frozenset(
    {"single", "double", "dashed", "dotted", "none", "thick", "triple", "wave"}
)
_PARA_BORDER_EDGES = ("top", "left", "bottom", "right")


def _border_specs(properties: dict[str, Any]) -> list[tuple[str, str, str, str, str]]:
    """``[styles.*] border`` → ``(edge, style, size, color, space)`` 列表。

    字符串形式表示四边同色（默认 single / 0.5pt / space=4）；表形式逐边配置。
    """
    spec = properties.get("border")
    if spec is None:
        return []
    if isinstance(spec, str):
        text = spec.strip()
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}|auto", text):
            raise DocGenError(E_CONFIG, f"[styles.*] border 颜色不合法: {spec!r}")
        return [(edge, "single", "4", text, "4") for edge in _PARA_BORDER_EDGES]
    if not isinstance(spec, dict):
        raise DocGenError(E_CONFIG, f"[styles.*] border 需要颜色字符串或逐边表: {spec!r}")
    specs: list[tuple[str, str, str, str, str]] = []
    for edge, raw in spec.items():
        key = str(edge).strip().lower()
        if key not in _PARA_BORDER_EDGES:
            raise DocGenError(
                E_CONFIG,
                f"[styles.*] border 不支持的边: {key!r}（top / left / bottom / right）",
            )
        options = raw if isinstance(raw, dict) else {"color": raw}
        style = str(options.get("style", "single")).strip().lower() or "single"
        if style not in _PARA_BORDER_STYLES:
            raise DocGenError(
                E_CONFIG,
                f"[styles.*] border 线型不支持: {style!r}"
                f"（{' / '.join(sorted(_PARA_BORDER_STYLES))}）",
            )
        specs.append(
            (
                key,
                style,
                _border_size(options.get("size", "0.5pt")),
                str(options.get("color", "000000")),
                str(options.get("space", "4")),
            )
        )
    return specs


def _apply_style_border(paragraph: Any, properties: dict[str, Any]) -> None:
    """段落边框（``w:pBdr``）：正文 / 题注 / ``[[style:名称]]``。"""
    for edge, style, size, color, space in _border_specs(properties):
        set_paragraph_border(paragraph, edge, style=style, size=size, color=color, space=space)


def _border_size(value: Any) -> str:
    """``"0.5pt"`` / ``0.5`` -> ``w:sz`` 的八分之一磅字符串（1–96）。"""
    length = length_from_text(str(value).strip())
    if length is None:
        raise DocGenError(E_CONFIG, f"[styles.*] border size 无法识别: {value!r}（如 0.5pt）")
    eighths = round(float(length.pt) * 8)
    if eighths < 1:
        raise DocGenError(E_CONFIG, f"[styles.*] border size 不能小于 0.125pt: {value!r}")
    return str(min(96, eighths))


def _shading_fill(properties: dict[str, Any]) -> str | None:
    """``[styles.*] shading.fill`` → 6 位十六进制（无配置返回 None）。"""
    spec = properties.get("shading")
    if spec is None:
        return None
    if isinstance(spec, dict):
        fill = str(spec.get("fill", "") or "").strip()
    else:
        fill = str(spec).strip()
    if not fill:
        return None
    if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", fill):
        raise DocGenError(E_CONFIG, f"[styles.*] shading.fill 需要 6 位十六进制: {fill!r}")
    return fill


def _apply_style_shading(paragraph: Any, properties: dict[str, Any]) -> None:
    """段落底纹（``w:pPr/w:shd``）：提示框 / 摘要框。"""
    fill = _shading_fill(properties)
    if fill is not None:
        set_paragraph_shading(paragraph, fill)


def _apply_style_run_extras(run: Any, properties: dict[str, Any]) -> None:
    """行内样式的边框 / 底纹写进 **run**（字符级），不污染整个段落。

    字符边框是单条 ``CT_Border``（四周统一）：逐边配置只会取第一条；
    需要逐边差异时请用 ``[[style:名称]]`` 的段落边框。
    """
    specs = _border_specs(properties)
    if specs:
        _, style, size, color, space = specs[0]
        set_run_border(run, style=style, size=size, color=color, space=space)
    fill = _shading_fill(properties)
    if fill is not None:
        set_run_shading(run, fill)


def _apply_style_keep(paragraph: Any, properties: dict[str, Any]) -> None:
    """``keep_next`` / ``keep_together`` / ``page_break_before``：段落分页约束。"""
    if properties.get("keep_next"):
        paragraph.paragraph_format.keep_with_next = True
    if properties.get("keep_together"):
        paragraph.paragraph_format.keep_together = True
    if properties.get("page_break_before"):
        # 每章另页起：``w:pageBreakBefore``（段前强制分页；在节首不会多出空白页）
        from .ooxml import insert_child

        insert_child(paragraph._p.get_or_add_pPr(), "w:pageBreakBefore")


def _apply_style_paragraph_extras(paragraph: Any, properties: dict[str, Any]) -> None:
    """样式里的「段落装饰」三件套：边框 / 底纹 / 分页约束。"""
    _apply_style_border(paragraph, properties)
    _apply_style_shading(paragraph, properties)
    _apply_style_keep(paragraph, properties)


def _render_style_rule(state: _RenderState, block: StyleRule) -> None:
    """``[[style:名称]]``：空段落 + 该样式的段落级属性（边框 / 底纹 / 段距）。

    用于封面填写下划线、签名线、提示框这类只有格式没有文字的段落。
    """
    paragraph = state.document.add_paragraph()
    _apply_paragraph_properties(paragraph, _style_rule_properties(state, block))


def _style_rule_properties(state: _RenderState, block: StyleRule) -> dict[str, Any]:
    """``[[style:名称]]`` 的段落级配置；未声明时报 ``E_UNKNOWN_STYLE``。"""
    properties = state.styles.get(block.style_name)
    if properties is None:
        raise DocGenError(
            E_UNKNOWN_STYLE,
            f"[[style:{block.style_name}]] 引用的样式未声明：需要 [styles.{block.style_name}]",
        )
    return properties


def _render_thematic_break(state: _RenderState) -> None:
    """``---`` 分隔线：写**段落底边框**，不要输出一长串破折号。

    以前输出 ``"———" * 8``，产物里就是一行字面破折号——复制、检索、换字号都成问题。
    正确做法是空段落 + ``w:pBdr/w:bottom``（Word 会把边框画满正文宽度）。
    线段样式取 ``[document] hr.style`` / ``hr.color`` / ``hr.size``，缺省单实线。
    """
    paragraph = state.document.add_paragraph()
    set_paragraph_spacing(paragraph, before_points=6, after_points=6)
    style = str(state.config.setting("hr.style", "single")) or "single"
    color = str(state.config.setting("hr.color", "auto")) or "auto"
    size = str(state.config.setting("hr.size", "6")) or "6"
    set_paragraph_border(paragraph, "bottom", style=style, size=size, color=color)


def _render_page_break(state: _RenderState) -> None:
    paragraph = state.document.add_paragraph()
    paragraph.add_run()._element.append(make_page_break())


def _render_section_break(state: _RenderState) -> None:
    """``[[sectionbreak]]``：切到 ``[[sections]]`` 的下一条配置。

    分节标记比配置条数多时忽略多余标记（不报错——作者多写一个标记不该让构建失败）。
    """
    state.sections.advance()


def _render_block_quote(state: _RenderState, block: BlockQuote) -> None:
    for child in block.content:
        if isinstance(child, Paragraph):
            paragraph = state.document.add_paragraph(style="Quote")
            _render_inlines(state, paragraph, child.content, None)
        else:
            _render_block(state, child)


def _render_named_block(
    state: _RenderState,
    block: NamedBlock,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    """命名块容器。

    - ``equation`` 带 ``number`` 属性 → 无边框三列表格（公式编号，W3）
    - ``caption``/``table``/``equation`` 带 ``#id`` → 题注（书签 + SEQ 域）
    - 其余情况：内容照常渲染

    ``previous`` / ``following`` 只对题注有用：表格题注也要吃
    ``[table] space_before/space_after``（表格间距写在相邻段落上）。
    """
    if block.name == "subfigures":
        _render_subfigures(state, block)
        return
    if block.name == "note":
        _render_note(state, block, previous=previous, following=following)
        return
    if block.name == "cover":
        _render_cover(state, block)
        return
    kind = caption_kind(block)
    if kind == "equation":
        # 方程：手动 number 或自动/按章编号时走三列表格；否则是普通块级公式
        if block.attributes.get("number") or id(block) in state.equation_numbers:
            _render_numbered_formula(state, block)
            return
    elif block.label and kind in CAPTION_KINDS:
        _render_caption(state, block, previous=previous, following=following)
        return
    for child in block.content:
        _render_block(state, child)


def _render_subfigures(state: _RenderState, block: NamedBlock) -> None:
    """``\\begin{subfigures}``：子图并排 + 子题注 + 各自的编号书签。

    子图编号（a/b/c…）由渲染顺序决定；完整引用值（如 ``2-1（a）``）由
    :func:`docgen.numbering.subfigure_numbers` 在构建期烘焙。总图题仍由后面的
    ``\\begin{caption}`` 负责，这样题注编号/插图清单/REF 都复用现有机制。
    """
    items: list[tuple[NamedBlock, str, str, str, list[NamedBlock]]] = []
    for child in block.content:
        if not isinstance(child, NamedBlock) or child.name != "subfigure":
            continue
        image_block = next((node for node in child.content if isinstance(node, ImageBlock)), None)
        if image_block is not None:
            caption = next((node for node in child.content if isinstance(node, Paragraph)), None)
            text = "".join(_plain_text(node) for node in caption.content) if caption else ""
            items.append((child, image_block.src, image_block.width, text, _note_children(child)))
            continue
        # 兼容「图片 + 子题注同一段」：没有空行时 markdown 会合并成一个段落
        paragraph = next(
            (
                node
                for node in child.content
                if isinstance(node, Paragraph)
                and any(isinstance(inline, Image) for inline in node.content)
            ),
            None,
        )
        if paragraph is None:
            continue
        image = next(inline for inline in paragraph.content if isinstance(inline, Image))
        text = "".join(
            _plain_text(inline) for inline in paragraph.content if not isinstance(inline, Image)
        ).strip()
        items.append((child, image.src, "", text, _note_children(child)))
    if not items:
        for child in block.content:
            _render_block(state, child)
        return

    # 有图元注时多一行放注：注在同一个表里才能与各自的子图对齐
    rows = 3 if any(item[4] for item in items) else 2
    table = state.document.add_table(rows=rows, cols=len(items))
    set_table_borders(
        table,
        top="none",
        left="none",
        bottom="none",
        right="none",
        insideH="none",
        insideV="none",
    )
    width = _subfigure_setting(state, "width") or f"{max(20, 90 // len(items))}%"
    for index, (child, src, image_width, text, notes) in enumerate(items):
        top = table.cell(0, index)
        image_paragraph = top.paragraphs[0]
        set_paragraph_alignment(image_paragraph, "center")
        _add_picture(state, image_paragraph, src, image_width or width)

        bottom = table.cell(1, index)
        subcaption = bottom.paragraphs[0]
        try:
            subcaption.style = state.document.styles["Caption"]
        except KeyError:
            pass
        set_paragraph_alignment(subcaption, "center")
        letter = chr(ord("a") + index)
        separator = _separator_setting(state.config.namespace("caption"), "subfigure_separator", "")
        append_text(subcaption, f"（{letter}）{separator}{text}" if text else f"（{letter}）")
        if child.label:
            set_paragraph_bookmark(subcaption, child.label, state.next_bookmark_id())
        if notes:
            _render_subfigure_note(state, table.cell(2, index), notes)


def _subfigure_setting(state: _RenderState, key: str) -> str:
    settings = state.config.namespace("subfigure")
    value = settings.get(key)
    return str(value) if value else ""


def _render_cover(state: _RenderState, block: NamedBlock) -> None:
    """``\\begin{cover}``：封面 / 声明页——内容单独成页，默认页面垂直居中。

    块级属性可覆盖 ``[cover]``：``valign=center|top``、``page=A4|B5|…``、
    ``margin=3cm``、``orientation=landscape``；每块独立成节，因此封面与声明页
    可以有不同纸张/页边距/垂直对齐。
    封面不套正文首行缩进：段落属性仍由正文那一套管，需要缩进/居中的行用
    ``[文字]{.样式名}`` 指到样式（与署名行同一套机制）。
    """
    for child in block.content:
        _render_block(state, child)
    valign = str(block.attributes.get("valign", "") or "").strip().lower()
    if not valign:
        valign = _cover_setting(state, "valign", "center")
    if valign not in ("center", "top"):
        raise DocGenError(E_CONFIG, f"[cover] valign 不支持: {valign!r}（center / top）")
    from .sections import insert_cover_section_break

    insert_cover_section_break(state.document, valign=valign, page=_cover_page(state, block))


def _cover_page(state: _RenderState, block: NamedBlock) -> dict[str, Any]:
    """封面页面覆盖：``[cover] page.*`` 打底，块级属性覆盖。"""
    page: dict[str, Any] = {}
    settings = state.config.extra.get("cover")
    if isinstance(settings, dict) and isinstance(settings.get("page"), dict):
        page.update(settings["page"])
    for attribute, key in (
        ("page", "size"),
        ("size", "size"),
        ("margin", "margin"),
        ("margin_top", "margin_top"),
        ("margin_right", "margin_right"),
        ("margin_bottom", "margin_bottom"),
        ("margin_left", "margin_left"),
        ("orientation", "orientation"),
    ):
        value = block.attributes.get(attribute)
        if value is not None:
            page[key] = value
    return page


def _cover_setting(state: _RenderState, key: str, default: str) -> str:
    """``[cover]`` 配置：``valign``（``center`` / ``top``）。"""
    settings = state.config.extra.get("cover")
    raw = settings.get(key) if isinstance(settings, dict) else None
    if raw is None:
        return default
    value = str(raw).strip().lower()
    if value not in ("center", "top"):
        raise DocGenError(E_CONFIG, f"[cover] {key} 不支持: {raw!r}（center / top）")
    return value


def _render_note(
    state: _RenderState,
    block: NamedBlock,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    """``\\begin{note}``：图注 / 表注（整图注、来源注、数据来源）。

    写在哪就渲染在哪：紧跟图题就是整图注，放在表格后面就是表注，写进
    ``\\begin{subfigure}`` 内就是图元注（那种情况由 :func:`_render_subfigure_note`
    渲染到子图单元格里）。段落挂「Caption Note」样式（基于 Caption、左对齐），
    ``[styles.caption_note]`` 可覆盖字体/字号/对齐/段距。
    """
    properties = state.styles.get("caption_note") or {}
    first = True
    for child in block.content:
        if not isinstance(child, Paragraph):
            continue
        paragraph = state.document.add_paragraph(style=NOTE_STYLE_NAME)
        _format_note_paragraph(paragraph, properties)
        if first:
            # 表格间距只能写在紧邻表格的段落上（Word 表格没有段距属性）
            _apply_table_gap(state, paragraph, previous=previous, following=following)
            first = False
        _render_inlines(state, paragraph, child.content, None)


def _format_note_paragraph(paragraph: Any, properties: dict[str, Any]) -> None:
    """图注段落：整段不跨页 + 吃 ``[styles.caption_note]`` 的段落级键。"""
    paragraph.paragraph_format.keep_together = True
    _apply_paragraph_properties(paragraph, properties)


def _is_note(block: BlockNode | None) -> bool:
    """这个块是不是 ``\\begin{note}``。"""
    return isinstance(block, NamedBlock) and block.name == "note"


def _note_children(block: NamedBlock) -> list[NamedBlock]:
    """命名块内直接内嵌的 ``\\begin{note}``（图题里写图注的写法）。"""
    notes: list[NamedBlock] = []
    for child in block.content:
        if isinstance(child, NamedBlock) and child.name == "note":
            notes.append(child)
    return notes


def _render_subfigure_note(state: _RenderState, cell: Any, notes: list[NamedBlock]) -> None:
    """子图单元格里的图元注：接在子题注下面，样式与整图注一致。"""
    properties = state.styles.get("caption_note") or {}
    first = True
    for note in notes:
        for child in note.content:
            if not isinstance(child, Paragraph):
                continue
            if first:
                paragraph = cell.paragraphs[0]
                drop_empty_runs(paragraph)
                first = False
            else:
                paragraph = cell.add_paragraph()
            paragraph.style = NOTE_STYLE_NAME
            _format_note_paragraph(paragraph, properties)
            _render_inlines(state, paragraph, child.content, None)


def _render_numbered_formula(state: _RenderState, block: NamedBlock) -> None:
    """公式编号：无边框三列表格（左空 / 中公式 / 右编号），编号带书签。"""
    formula = next((child for child in block.content if isinstance(child, Formula)), None)
    if formula is None:
        for child in block.content:
            _render_block(state, child)
        return
    number = state.equation_numbers.get(id(block)) or str(block.attributes.get("number", ""))
    _render_numbered_table(state, formula, number, label=block.label)


def _render_numbered_table(
    state: _RenderState, formula: Formula, number: str, *, label: str = ""
) -> None:
    """编号公式三列表格（左空 / 中公式 / 右编号）；有 label 时编号包书签。

    用表格是为了让编号贴右边界——段落制表位在不同 Word 版本里表现不一致。
    """
    table = state.document.add_table(rows=1, cols=3)
    set_table_borders(
        table,
        top="none",
        left="none",
        bottom="none",
        right="none",
        insideH="none",
        insideV="none",
    )
    for cell in table.rows[0].cells:
        drop_empty_runs(cell.paragraphs[0])

    middle = table.cell(0, 1)
    _fill_formula_cell(state, middle, formula)

    number_cell = table.cell(0, 2)
    paragraph = number_cell.paragraphs[0]
    # 先放文本，再整体包书签：反过来会得到「空书签」，REF 域取不到东西
    append_text(paragraph, f"({number})")
    if label:
        set_paragraph_bookmark(paragraph, label, state.next_bookmark_id())


def _fill_formula_cell(state: _RenderState, cell: Any, formula: Formula) -> None:
    from .math import latex_to_omml as _convert

    paragraph = cell.paragraphs[0]
    result = _convert(
        formula.latex.strip(),
        engine=state.math_engine,
        on_fail=state.math_on_fail,
        xsl_path=state.math_xsl,
    )
    if result.ok and make_math_paragraph(paragraph, result.omml or "", align="center"):
        return
    _math_fallback(state, paragraph, formula.latex.strip())


def _render_caption(
    state: _RenderState,
    block: NamedBlock,
    *,
    previous: BlockNode | None = None,
    following: BlockNode | None = None,
) -> None:
    from ..numbering import CAPTION_KINDS, caption_kind

    label = CAPTION_KINDS[caption_kind(block)]
    paragraph = state.document.add_paragraph(style="Caption")
    # 题注本身不能被分页拆开（两行的图题跨页读起来就是断的）
    paragraph.paragraph_format.keep_together = True
    notes = _note_children(block)
    # 表题在上：必须和下面的表格同页（否则题注孤零零留在上一页底部）；
    # 图题后面紧跟图注时同理——题注与它自己的注不能被分页拆开
    if (
        _is_note(following)
        or notes
        or (caption_kind(block) == "table" and isinstance(following, Table))
    ):
        paragraph.paragraph_format.keep_with_next = True
    # 段落级样式键（对齐/缩进/段距）也要吃 config，与正文段落同一套语义
    _apply_paragraph_properties(paragraph, state.styles.get("caption", {}))
    _apply_table_gap(state, paragraph, previous=previous, following=following)
    label_separator, title_separator = _caption_separators(state)
    append_text(paragraph, f"{label}{label_separator}")
    number = state.caption_fields.get(block.label, "1")
    if state.caption_static:
        # 按章编号（图 2-1）不能用 SEQ 域：SEQ 只给章内整数，更新域会把 "2-1" 改回 "1"。
        # 这里把编号烘成静态文本，书签仍包住编号，REF 交叉引用取到的也是 "2-1"。
        bookmark_id = state.next_bookmark_id()
        paragraph._p.append(make_bookmark_start(block.label, bookmark_id))
        append_text(paragraph, number)
        paragraph._p.append(make_bookmark_end(bookmark_id))
    else:
        append_field(
            paragraph,
            make_caption_field(label),
            # 缓存值写**真实序号**：Word 会自动重算，但 WPS/预览/解包 XML 只认这个值
            number,
            bookmark=block.label,
            bookmark_id=state.next_bookmark_id(),
        )
    text = _caption_text(block)
    if text:
        append_text(paragraph, f"{title_separator}{text}")
    for note in notes:
        _render_note(state, note)


def set_paragraph_bookmark(paragraph: Any, name: str, bookmark_id: int) -> None:
    """把段落**已有内容**包进一个书签（start 放最前、end 放最后，同 id）。

    必须在内容写入之后调用——先插空书签会让 REF 域取不到任何东西。
    """
    target = paragraph._p
    # pPr 必须是 w:p 的第一个子元素；书签起点要插在它后面
    position = 1 if len(target) and target[0].tag.endswith("pPr") else 0
    target.insert(position, make_bookmark_start(name, bookmark_id))
    target.append(make_bookmark_end(bookmark_id))


def _caption_separators(state: _RenderState) -> tuple[str, str]:
    """``[caption]``：``label_separator``（图与编号之间）/ ``title_separator``（编号与题名之间）。"""
    settings = state.config.namespace("caption")
    return (
        _separator_setting(settings, "label_separator", " "),
        _separator_setting(settings, "title_separator", " "),
    )


def _separator_setting(settings: dict[str, Any], key: str, default: str) -> str:
    """读取分隔符：必须是字符串（允许空串 / 全角空格 / 多个空格）。"""
    value = settings.get(key, default)
    if not isinstance(value, str):
        raise DocGenError(E_CONFIG, f"[caption] {key} 需要字符串: {value!r}")
    return value


def _caption_text(block: NamedBlock) -> str:
    """题注文本：命名块内第一个段落的纯文本。"""
    for child in block.content:
        if isinstance(child, Paragraph):
            return "".join(_plain_text(node) for node in child.content)
    return ""


def _plain_text(node: InlineNode) -> str:
    if isinstance(node, Text):
        return node.content
    if isinstance(node, Code):
        return node.content
    if isinstance(node, Math):
        return node.latex
    if isinstance(node, Ref):
        return node.target
    nested = getattr(node, "content", None)
    if isinstance(nested, list):
        return "".join(_plain_text(child) for child in nested)
    return ""


def _render_toc(state: _RenderState) -> None:
    """``[[toc]]`` → TOC 域（field，默认）或构建期静态条目（static）。"""
    from ..numbering import toc_levels, toc_static

    if toc_static(state.config):
        _render_static_toc(state)
        return
    levels = toc_levels(state.config)
    paragraph = state.document.add_paragraph()
    append_field(paragraph, f'TOC \\o "{levels}" \\h \\z \\u', "按 F9 更新目录")


def _static_toc_entries(
    blocks: list[BlockNode], labels: dict[int, str]
) -> tuple[list[tuple[int, str, str, str]], dict[int, str]]:
    """预扫描标题，分配 ``_TocNNNN`` 书签并算出目录条目（级别 / 书签 / 编号 / 标题）。"""
    from ..numbering import iter_blocks

    entries: list[tuple[int, str, str, str]] = []
    bookmarks: dict[int, str] = {}
    index = 0
    for block in iter_blocks(blocks):
        if not isinstance(block, Heading):
            continue
        index += 1
        name = f"_Toc{index:04d}"
        bookmarks[id(block)] = name
        text = "".join(_plain_text(node) for node in block.content)
        entries.append((max(1, min(9, block.level)), name, labels.get(id(block), ""), text))
    return entries, bookmarks


def _render_static_toc(state: _RenderState) -> None:
    """构建期生成目录条目：标题文字 + 制表位（引导线）+ ``PAGEREF`` 页码域。"""
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
    from docx.shared import Twips

    from ..numbering import toc_level_range, toc_tab_leader

    leaders = {
        "dot": WD_TAB_LEADER.DOTS,
        "hyphen": WD_TAB_LEADER.DASHES,
        "underscore": WD_TAB_LEADER.LINES,
        "none": WD_TAB_LEADER.SPACES,
    }
    leader = leaders[toc_tab_leader(state.config)]
    start, end = toc_level_range(state.config)
    page_width = page_content_width(state.document)
    for level, bookmark, label, text in state.toc_entries:
        if not start <= level <= end:
            continue
        paragraph = state.document.add_paragraph(style=f"TOC {level}")
        paragraph.paragraph_format.keep_together = True
        paragraph.paragraph_format.tab_stops.add_tab_stop(
            Twips(page_width), WD_TAB_ALIGNMENT.RIGHT, leader
        )
        line = f"{label} {text}" if label else text
        paragraph.add_run(line)
        paragraph.add_run().add_tab()
        append_field(paragraph, f"PAGEREF {bookmark} \\h", "1")


def _render_ref(state: _RenderState, paragraph: Any, target: str) -> None:
    """``[[ref:目标]]`` → ``REF 目标 \\h`` 域（域结果是题注编号）。

    缓存值取目标题注的真实编号（含前向引用：渲染前就算好了）。
    算不出来时留**空**而不是 ``"1"``——写死 1 会让读者看到错误编号，
    空结果至少不会撒谎，Word 打开时仍会按域指令重算。
    """
    value = state.caption_fields.get(target, "")
    if target in state.subfigure_labels:
        # 子图书签包住整段子题注，REF 域更新后会返回「（a）说明」而不是编号；
        # 子图引用因此烘焙成静态文本（与按章题注同一取舍）。
        append_text(paragraph, value)
        return
    append_field(paragraph, make_reference_field(target), value)


def _render_footnote(state: _RenderState, paragraph: Any, content: list[Any]) -> None:
    """``[[fn:...]]`` → 正文引用 run；内容按行内节点渲染后存进条目。"""
    state.footnotes.append(_footnote_runs(state, content))
    if state.footnote_reference_maker is None:
        from .ooxml import make_footnote_reference

        state.footnote_reference_maker = make_footnote_reference
    run = paragraph.add_run()
    run._element.append(state.footnote_reference_maker(len(state.footnotes)))
    run.font.superscript = True


def _footnote_runs(state: _RenderState, content: list[Any]) -> tuple[list[Any], dict[str, Any]]:
    """把脚注内容渲染成一组 run/域/OMML 元素，并收集它们引用的关系项。

    临时段落挂在正文文档上（需要 part 关系/样式），渲染完立即移除。
    链接/图片的关系项属于正文 part，注入脚注部件时要复制到 footnotes rels。
    """
    _check_footnote_content(content)
    scratch = state.document.add_paragraph()
    try:
        _render_inlines(state, scratch, content, None)
        runs = [deepcopy(child) for child in scratch._p if not child.tag.endswith("}pPr")]
    finally:
        parent = scratch._p.getparent()
        if parent is not None:
            parent.remove(scratch._p)
    rels: dict[str, Any] = {}
    relation_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    for run in runs:
        for element in run.iter():
            for attr, value in list(element.attrib.items()):
                if not attr.startswith(relation_ns) or not value:
                    continue
                try:
                    rels[value] = state.document.part.rels[value]
                except KeyError:
                    continue
    return runs, rels


def _check_footnote_content(nodes: list[Any]) -> None:
    for node in nodes:
        if isinstance(node, (Footnote, Endnote)):
            raise DocGenError(E_CONFIG, "脚注内暂不支持嵌套脚注/尾注")
        if isinstance(node, Styled):
            _check_footnote_content(node.content)


def _render_endnote(state: _RenderState, paragraph: Any, text: str) -> None:
    """``[[en:文字]]`` → 正文里的尾注引用 run（尾注条目在存盘时注入部件）。"""
    state.endnotes.append(text)
    if state.endnote_reference_maker is None:
        from .ooxml import make_endnote_reference

        state.endnote_reference_maker = make_endnote_reference
    run = paragraph.add_run()
    run._element.append(state.endnote_reference_maker(len(state.endnotes)))
    run.font.superscript = True


def _render_table(state: _RenderState, block: Table) -> None:
    """表格：config 驱动三线表/网格/无框 + 重复表头 + 固定列宽 + 列对齐 + 合并。"""
    if block.cells:
        _render_cell_table(state, block)
        return
    if not block.rows:
        return

    properties = _table_properties_for(_table_properties(state), block)
    columns = max(len(row) for row in block.rows)
    # 先按正确列数建表：python-docx 的 ``add_table(rows, cols)`` 会为每行建 cols 个 ``w:tc``
    # （``cols`` 影响的是行内单元格，不是 ``tblGrid``），再确保 ``tblGrid`` 列数与之一致
    table = state.document.add_table(rows=len(block.rows), cols=columns)
    _fit_grid(table, columns)
    if properties.get("borders", "grid") == "grid":
        table.style = "Table Grid"

    autofit = _table_flag(properties, "autofit", False)
    if autofit and properties.get("col_widths") is not None:
        raise DocGenError(
            E_CONFIG, "[table] autofit = true 与 col_widths 不能同时设置（列宽交给 Word）"
        )
    if autofit:
        widths = None
        set_table_autofit(table)
    else:
        widths = _column_widths(properties, columns, state, block)
        set_table_width(table, widths)
    aux_spec = _three_line_aux_spec(properties)
    aux_style = str(properties.get("line_style", "single"))
    decimal_columns = _decimal_columns(properties, columns)
    valign = str(properties.get("cell_vertical_align", "") or "")
    for row_index, row in enumerate(block.rows):
        # 辅助线：任一单元格写了 [[aux]]，整行上方加线（三线表的「合计线」）
        aux_row = any(
            isinstance(node, AuxLine)
            for column in range(columns)
            for node in _cell_nodes(block, row_index, column)
        )
        for column_index in range(columns):
            cell = table.cell(row_index, column_index)
            drop_empty_runs(cell.paragraphs[0])
            nodes = _cell_nodes(block, row_index, column_index)
            border_node = next((node for node in nodes if isinstance(node, CellBorder)), None)
            if border_node is not None:
                _apply_cell_border_marker(cell, border_node)
                nodes = [node for node in nodes if not isinstance(node, CellBorder)]
            if aux_row:
                nodes = [node for node in nodes if not isinstance(node, AuxLine)]
                # 标记后面的空格不是内容：「[[aux]] 合计」应渲染成「合计」
                if nodes and isinstance(nodes[0], Text):
                    stripped = nodes[0].content.lstrip()
                    nodes = [Text(content=stripped), *nodes[1:]]
            diagonal = next((node for node in nodes if isinstance(node, DiagonalHeader)), None)
            aligned = False
            if row_index > 0 and diagonal is None and column_index in decimal_columns:
                # 数值列：按小数点/个位对齐（表头不参与，保持原对齐）
                plain = "".join(node.content for node in nodes if isinstance(node, Text)).strip()
                if plain and widths is not None:
                    aligned = _render_decimal_cell(cell.paragraphs[0], plain, widths[column_index])
            if aligned:
                pass
            elif diagonal is not None:
                # 斜线表头：线 + 两段文字（右上/左下），不能按普通 run 渲染
                _render_diagonal_cell(state, cell, diagonal, properties)
            elif nodes:
                # 有行内 IR 就渲染它：单元格里的粗体/代码/公式/链接都要保留
                _render_inlines(state, cell.paragraphs[0], nodes, None)
            elif aux_row or border_node is not None:
                # 这一格只剩 [[aux]] 标记：不渲染占位文字
                pass
            else:
                text = row[column_index] if column_index < len(row) else ""
                run = cell.paragraphs[0].add_run(text)
                if row_index == 0:
                    run.bold = True
            if row_index == 0 and diagonal is None:
                for run in cell.paragraphs[0].runs:
                    run.bold = True
            _apply_cell_format(
                cell,
                widths[column_index] if widths is not None else None,
                _column_alignment(block, column_index),
                valign,
            )
            _apply_table_text(state, cell, properties, header=block.header and row_index == 0)
        if aux_row:
            for cell in table.rows[row_index].cells:
                set_cell_border(cell, "top", val=aux_style, space="0", **aux_spec)

    _apply_row_heights(table, properties)
    _apply_row_height_markers(table, block, properties)
    if block.header:
        _apply_table_header_behavior(table, properties)
    _apply_table_row_splitting(table, properties)
    _apply_cell_margins(table, properties)
    _apply_table_borders(table, properties, header_rows=1 if block.header else 0)


def _table_flag(properties: dict[str, Any], key: str, default: bool) -> bool:
    """``[table]`` 里的布尔开关；非法值明确报错（不静默当真）。"""
    value = properties.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes", "on"):
        return True
    if text in ("false", "0", "no", "off"):
        return False
    raise DocGenError(E_CONFIG, f"[table] {key} 需要 true/false，收到 {value!r}")


def _apply_cell_margins(table: Any, properties: dict[str, Any]) -> None:
    """表格单元格内边距：``cell_margin``（四边统一）或 ``cell_margin_*`` 逐边覆盖。"""
    margins: dict[str, int] = {}

    def _length(value: Any, label: str) -> int:
        length = length_from_text(str(value)) if value is not None else None
        if length is None:
            raise DocGenError(E_CONFIG, f"[table] {label} 无法识别: {value!r}")
        return int(length.twips)

    uniform = properties.get("cell_margin")
    if uniform is not None:
        value = _length(uniform, "cell_margin")
        margins = {"top": value, "left": value, "bottom": value, "right": value}
    for edge in ("top", "left", "bottom", "right"):
        key = f"cell_margin_{edge}"
        if key in properties:
            margins[edge] = _length(properties[key], key)
    if margins:
        set_table_cell_margins(table, margins)


def _apply_table_row_splitting(table: Any, properties: dict[str, Any]) -> None:
    """表格行不跨页：所有行写 ``w:cantSplit``（默认开，可 ``rows_keep_together = false`` 关）。

    学位论文/期刊通常要求「表格行不跨页断行」；Word 的默认行为是允许拆行，
    长表格里会出现半行在上一页、半行在下一页。表头行始终不拆（见 header behavior）。
    """
    if not _table_flag(properties, "rows_keep_together", True):
        return
    for row in table.rows:
        set_row_cant_split(row)


def _apply_table_header_behavior(table: Any, properties: dict[str, Any]) -> None:
    """表头排版：行内不分页 + 与下一行同页 + 跨页重复。

    为什么需要「与下一行同页」：Word 允许在任意两行之间分页，所以表头可能
    **单独**留在上一页底部（实测：表头第 1 页、首行数据第 2 页）。给表头行的
    每个段落写 ``w:keepNext``，表头就必须和下一行留在同一页——这就是
    「表头不孤行」（学位论文/学术出版规范普遍要求）。

    ``cantSplit`` 保证表头行本身不被切成两半；``tblHeader`` 保证跨页后重复表头。
    只有一行的表格不做 keepNext（否则会把这一行和表后正文绑在一起）。
    """
    if len(table.rows) == 0:
        return
    header = table.rows[0]
    set_row_cant_split(header)
    if len(table.rows) > 1 and _table_flag(properties, "header_keep_with_body", True):
        for cell in header.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.keep_with_next = True
    if _table_flag(properties, "header_repeat", True):
        repeat_table_header(header)


def _render_diagonal_cell(
    state: _RenderState, cell: Any, node: DiagonalHeader, properties: dict[str, Any]
) -> None:
    """斜线表头单元格：``w:tcBorders/tl2br``（左上→右下）+ 右上/左下两段文字。

    Word 的斜线是**单元格级**边框（``CT_TblBorders`` 没有斜线元素），所以只能逐格写。
    文字分两段：右上那段右对齐、左下那段左对齐——这是「项目\\年份」式表头的常规排法。
    """
    spec = _border_spec(properties)
    set_cell_border(cell, "tl2br", val="single", space="0", **spec)

    first = cell.paragraphs[0]
    set_paragraph_alignment(first, "right")
    if node.upper:
        first.add_run(node.upper)

    second = cell.add_paragraph()
    set_paragraph_alignment(second, "left")
    if node.lower:
        second.add_run(node.lower)


_CELL_BORDER_EDGES = {"top", "left", "bottom", "right"}
_CELL_BORDER_STYLES = {"single", "double", "dashed", "dotted", "none"}


def _apply_cell_border_blocks(cell: Any, blocks: list[BlockNode]) -> None:
    """结构化表格：从单元格块里的 ``[[border:...]]`` 提取并应用。"""
    for block in blocks:
        if isinstance(block, Paragraph):
            for node in block.content:
                if isinstance(node, CellBorder):
                    _apply_cell_border_marker(cell, node)


def _apply_cell_border_marker(cell: Any, node: CellBorder) -> None:
    """给单元格逐边写 ``w:tcBorders``；标记本身不渲染文字。"""
    edges = (
        ["top", "left", "bottom", "right"]
        if "all" in node.edges
        else [edge.lower() for edge in node.edges]
    )
    for edge in edges:
        if edge not in _CELL_BORDER_EDGES:
            raise DocGenError(
                E_CONFIG,
                f"[[border:...]] 边名不支持: {edge!r}（可用 all / top,left,bottom,right）",
            )
    style = node.style.strip().lower()
    if style not in _CELL_BORDER_STYLES:
        raise DocGenError(
            E_CONFIG,
            f"[[border:...]] style 不支持: {node.style!r}（可用 single/double/dashed/dotted/none）",
        )
    points = _line_points(node.size, "border size")
    sz = str(max(2, min(96, round(points * 8))))
    color = node.color.strip()
    if color.lower() in ("", "auto"):
        color = "auto"
    else:
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", color):
            raise DocGenError(
                E_CONFIG, f"[[border:...]] color 需要 6 位十六进制或 auto: {node.color!r}"
            )
        color = color.lstrip("#").upper()
    try:
        space = str(int(float(node.space)))
    except ValueError:
        raise DocGenError(
            E_CONFIG, f"[[border:...]] space 需要数字（磅）: {node.space!r}"
        ) from None
    for edge in edges:
        set_cell_border(cell, edge, val=style, sz=sz, color=color, space=space)


def _cell_nodes(block: Table, row: int, column: int) -> list[InlineNode]:
    """取单元格的行内 IR；没有则返回空列表（调用方回退纯文本）。"""
    if row < len(block.cell_nodes) and column < len(block.cell_nodes[row]):
        return block.cell_nodes[row][column]
    return []


def _fit_grid(table: Any, columns: int) -> int:
    """把 ``w:tblGrid`` 的列数对齐到 ``columns``，返回实际列数。"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is None:
        grid = OxmlElement("w:tblGrid")
        table._tbl.insert(1, grid)
    while len(grid.findall(qn("w:gridCol"))) < columns:
        grid.append(OxmlElement("w:gridCol"))
    for extra in grid.findall(qn("w:gridCol"))[columns:]:
        grid.remove(extra)
    return columns


def _render_cell_table(state: _RenderState, block: Table) -> None:
    """结构化单元格（支持 ``colspan`` / ``rowspan`` 合并）。

    用 python-docx 的 ``cell.merge()`` 真正合并单元格（生成正确的
    ``w:gridSpan`` / ``w:vMerge``），而不是只写属性、留着重复的 ``w:tc``。
    """
    properties = _table_properties_for(_table_properties(state), block)
    rows = block.cells
    if not rows:
        return
    columns = max(len(row) for row in rows)
    if not columns:
        return
    table = state.document.add_table(rows=len(rows), cols=columns)
    _fit_grid(table, columns)
    if properties.get("borders", "grid") == "grid":
        table.style = "Table Grid"

    autofit = _table_flag(properties, "autofit", False)
    if autofit and properties.get("col_widths") is not None:
        raise DocGenError(
            E_CONFIG, "[table] autofit = true 与 col_widths 不能同时设置（列宽交给 Word）"
        )
    if autofit:
        widths = None
        set_table_autofit(table)
    else:
        widths = _column_widths(properties, columns, state, block)
        set_table_width(table, widths)
    valign = str(properties.get("cell_vertical_align", "") or "")
    for row_index, row in enumerate(rows):
        for column_index, cell_spec in enumerate(row):
            if cell_spec.is_merge_continuation:
                continue
            colspan = max(1, cell_spec.colspan)
            rowspan = max(1, cell_spec.rowspan)
            if colspan > 1 or rowspan > 1:
                cell = table.cell(row_index, column_index).merge(
                    table.cell(row_index + rowspan - 1, column_index + colspan - 1)
                )
            else:
                cell = table.cell(row_index, column_index)
            drop_empty_runs(cell.paragraphs[0])
            _apply_cell_border_blocks(cell, cell_spec.blocks)
            _write_cell_content(state, cell, cell_spec)
            if valign:
                set_cell_vertical_alignment(cell, valign)
            _apply_table_text(state, cell, properties, header=block.header and row_index == 0)
            alignment = _column_alignment(block, column_index)
            if alignment:
                set_cell_alignment(cell, alignment)

    _apply_row_heights(table, properties)
    _apply_row_height_markers(table, block, properties)
    if block.header:
        _apply_table_header_behavior(table, properties)
    _apply_table_row_splitting(table, properties)
    _apply_cell_margins(table, properties)
    _apply_table_borders(table, properties, header_rows=1 if block.header else 0)


class _CellWriter:
    """把块级内容写进**单元格**：第一个块复用单元格自带的空段落。"""

    __slots__ = ("cell", "first", "next_paragraph", "state")

    def __init__(self, state: _RenderState, cell: Any) -> None:
        self.state = state
        self.cell = cell
        self.first = True
        self.next_paragraph: Any = None

    def after_table(self, paragraph: Any) -> None:
        """嵌套表格后预留一个段落；后续文字直接写进去，避免空行。"""
        self.first = False
        self.next_paragraph = paragraph

    def paragraph(self, style: str = "") -> Any:
        if self.next_paragraph is not None:
            target = self.next_paragraph
            self.next_paragraph = None
            drop_empty_runs(target)
            if style:
                target.style = style
            return target
        if self.first:
            self.first = False
            target = self.cell.paragraphs[0]
            drop_empty_runs(target)
        else:
            target = self.cell.add_paragraph()
        if style:
            target.style = style
        return target


def _write_cell_content(state: _RenderState, cell: Any, spec: TableCell) -> None:
    """单元格内容：段落 / 列表 / 公式 / 代码块 / 图片都写进**这个单元格**。

    GFM 表格只能有行内内容；``\\begin{tablegrid}`` 的结构化单元格才有块，
    这时不能走 ``_render_block``——那是往 ``document`` 里加段落，内容会跑出表格。
    """
    if not spec.blocks:
        return
    writer = _CellWriter(state, cell)
    for child in spec.blocks:
        _write_cell_block(state, writer, child)


def _write_cell_block(state: _RenderState, writer: _CellWriter, child: BlockNode) -> None:
    if isinstance(child, (Paragraph, Heading)):
        _render_inlines(state, writer.paragraph(), child.content, None)
    elif isinstance(child, ListBlock):
        _write_cell_list(state, writer, child, 0)
    elif isinstance(child, Formula):
        _write_cell_formula(state, writer.paragraph(), child)
    elif isinstance(child, CodeBlock):
        _write_cell_code(state, writer.paragraph(), child)
    elif isinstance(child, ImageBlock):
        paragraph = writer.paragraph()
        width = child.width or _image_setting(state, "width")
        _add_picture(state, paragraph, child.src, width=width)
    elif isinstance(child, Table):
        _write_cell_table(state, writer, child)
    elif isinstance(child, StyleRule):
        _apply_paragraph_properties(writer.paragraph(), _style_rule_properties(state, child))
    # 其余块（分隔线 / 分页 / 题注等）由 validate 报错，不再静默丢内容


def _write_cell_table(state: _RenderState, writer: _CellWriter, block: Table) -> None:
    """嵌套表格：先按顶层表格渲染，再把 tbl 移进单元格并按单元格宽度缩放。"""
    before = len(state.document.tables)
    _render_table(state, block)
    tables = state.document.tables
    if len(tables) <= before:
        return
    nested = tables[-1]
    element = nested._tbl
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
    cell = writer.cell
    cell._tc.append(element)
    if cell.width is not None and len(nested.columns):
        from ..units import emu_to_twips

        columns = len(nested.columns)
        # ``cell.width`` 是 EMU，表格宽度要缇：直接整除会写出 635 倍宽的表格，
        # Word 打开正常、导出 PDF 报「无法准备用于导出的文档」。
        width = max(1, emu_to_twips(int(cell.width)) // columns)
        set_table_width(nested, [width] * columns)
    writer.after_table(cell.add_paragraph())


def _write_cell_list(
    state: _RenderState, writer: _CellWriter, block: ListBlock, level: int
) -> None:
    """单元格里的列表：项目符号/编号段落在单元格内部生成。"""
    num_id = state.new_list_num_id() if block.ordered else None
    base = "List Number" if block.ordered else "List Bullet"
    style = base if level == 0 else f"{base} {min(level + 1, 3)}"
    for item in block.items:
        paragraph = writer.paragraph(style)
        if num_id is not None and level == 0:
            set_list_numbering(paragraph, num_id=num_id, level=level)
        first = item.content[0] if item.content else None
        if isinstance(first, Paragraph):
            _render_inlines(state, paragraph, first.content, None)
        for nested in item.content[1:]:
            if isinstance(nested, ListBlock):
                _write_cell_list(state, writer, nested, level + 1)


def _write_cell_formula(state: _RenderState, paragraph: Any, block: Formula) -> None:
    """单元格里的块级公式：不编号（编号公式是三列表格，单元格里不能再嵌套表）。"""
    result = latex_to_omml(
        block.latex.strip(),
        engine=state.math_engine,
        on_fail=state.math_on_fail,
        xsl_path=state.math_xsl,
    )
    if result.ok and make_math_paragraph(paragraph, result.omml or ""):
        return
    _math_fallback(state, paragraph, block.latex.strip())


def _write_cell_code(state: _RenderState, paragraph: Any, block: CodeBlock) -> None:
    """单元格里的代码块：等宽字体 + 单倍行距（不额外加底纹，避免格子过重）。"""
    set_paragraph_spacing(paragraph, line_spacing=1.0)
    run = paragraph.add_run(block.content.rstrip("\n"))
    apply_font(run, DEFAULT_MONO_FONT, east_asia=state.default_east_asia)


def _table_properties(state: _RenderState) -> dict[str, Any]:
    """``[table]`` 配置（缺省：三线表 + 重复表头）。"""
    raw = state.config.extra.get("table")
    table = dict(raw) if isinstance(raw, dict) else {}
    style = str(table.get("style", "three_line"))
    if style not in TABLE_STYLES:
        raise DocGenError(
            E_CONFIG,
            f"[table] style 不支持: {style!r}（可用：{' / '.join(TABLE_STYLES)}）",
        )
    table["style"] = style
    # 边框行为直接由 style 决定；不再经过一层「未知就退回三线表」的映射，
    # 否则 custom 会被静默吞掉（实测踩到）
    table["borders"] = style
    if "header_repeat" not in table:
        table["header_repeat"] = True
    text_props = table.get("text")
    if text_props is not None and not isinstance(text_props, dict):
        raise DocGenError(
            E_CONFIG,
            '[table.text] 必须是表：如 [table.text] font.size = "10.5pt" / line_spacing = 1.0',
        )
    if isinstance(text_props, dict):
        spacing = text_props.get("line_spacing")
        if spacing is not None:
            # 统一解析：数字=倍数，"20pt"=固定磅值；非法值报 E5001
            parse_line_spacing(spacing)
    # header_bold 用与其它布尔开关相同的严格校验（写错不静默）
    _table_flag(table, "header_bold", True)

    # 行高 / 垂直对齐：值先校验，渲染时再写（写错不静默）
    for key in ("row_height", "header_row_height"):
        value = table.get(key)
        if value is not None and _height_twips(value, key) is None:
            raise DocGenError(E_CONFIG, f"[table] {key} 无法识别: {value!r}")
    rule = str(table.get("row_height_rule", "atLeast"))
    if rule not in ("atLeast", "exact", "auto"):
        raise DocGenError(
            E_CONFIG, f"[table] row_height_rule 不支持: {rule!r}（可用 atLeast / exact / auto）"
        )
    valign = str(table.get("cell_vertical_align", "") or "")
    if valign and valign not in ("top", "center", "bottom"):
        raise DocGenError(
            E_CONFIG,
            f"[table] cell_vertical_align 不支持: {valign!r}（可用 top / center / bottom）",
        )
    return table


#: 逐表覆盖用的标记名（``[[table-width:80%]]`` / ``[[col-widths:3,2,5]]``）
TABLE_OPTION_WIDTH = "table-width"
TABLE_OPTION_COLUMNS = "col-widths"


def _table_options(block: Table) -> dict[str, str]:
    """收集表格里的宽度类标记（同名取第一个）。

    普通 GFM 表看 ``cell_nodes``、合并单元格表看 ``cells`` 里的段落——
    两条渲染路径都要读到标记，否则就是「写了不生效」。
    """
    found: dict[str, str] = {}

    def collect(nodes: list[InlineNode]) -> None:
        for node in nodes:
            if isinstance(node, TableOption) and node.value and node.name not in found:
                found[node.name] = node.value

    if block.cells:
        for cell_row in block.cells:
            for cell in cell_row:
                for child in cell.blocks:
                    if isinstance(child, Paragraph):
                        collect(child.content)
        return found
    for nodes_row in block.cell_nodes:
        for nodes in nodes_row:
            collect(nodes)
    return found


def _table_properties_for(properties: dict[str, Any], block: Table) -> dict[str, Any]:
    """逐表覆盖 ``[table]`` 的宽度配置。

    - ``[[table-width:80%]]`` / ``[[table-width:12cm]]``：该表**总宽**；
    - ``[[col-widths:3,2,5]]`` / ``[[col-widths:3cm,auto]]``：该表**列宽**，
      语义与 ``[table] col_widths`` 相同（比例 / 绝对宽度 / auto 混写）。

    标记出现时按**固定宽度**渲染：``[table] autofit = true`` 对这种表不生效
    （autofit 把宽度交给 Word，与显式宽度互斥）。
    """
    options = _table_options(block)
    if not options:
        return properties
    result = dict(properties)
    columns = options.get(TABLE_OPTION_COLUMNS)
    if columns is not None:
        result["col_widths"] = _parse_col_widths_marker(columns)
    width = options.get(TABLE_OPTION_WIDTH)
    if width is not None:
        result["width"] = width.strip()
    result["autofit"] = False
    return result


def _parse_col_widths_marker(value: str) -> list[Any]:
    """``[[col-widths:3,2,5]]`` -> ``[3, 2, 5]``；支持 ``auto`` 与 ``3cm``。"""
    items: list[Any] = []
    for part in value.split(","):
        text = part.strip()
        if not text:
            raise DocGenError(E_CONFIG, f"[[col-widths:...]] 有空列: {value!r}")
        if text.lower() == "auto":
            items.append("auto")
            continue
        try:
            number = float(text)
        except ValueError:
            if _height_twips(text, "col-widths") is None:
                raise DocGenError(
                    E_CONFIG,
                    f"[[col-widths:...]] 无法识别: {text!r}（比例数字 / auto / 带单位宽度如 3cm）",
                ) from None
            items.append(text)
            continue
        if number <= 0:
            raise DocGenError(E_CONFIG, f"[[col-widths:...]] 必须是正数: {text!r}")
        items.append(int(number) if number.is_integer() else number)
    return items


def _table_total_width(properties: dict[str, Any], state: _RenderState) -> int:
    """表格总宽（缇）：默认正文宽度，``[[table-width:80%]]`` 可逐表覆盖。"""
    base = page_content_width(state.document)
    raw = properties.get("width")
    if not raw:
        return base
    text = str(raw).strip()
    if text.endswith("%"):
        try:
            percent = float(text[:-1])
        except ValueError:
            percent = -1.0
        if percent <= 0:
            raise DocGenError(
                E_CONFIG,
                f"[[table-width:...]] 无法识别: {raw!r}（写 80% 或 12cm）",
            )
        return max(1, round(base * percent / 100))
    twips = _height_twips(text, "table-width")
    if twips is None:
        raise DocGenError(
            E_CONFIG,
            f"[[table-width:...]] 无法识别: {raw!r}（写 80% 或 12cm）",
        )
    return max(1, twips)


#: 表格边框预设 + ``custom``（逐边配置）
TABLE_STYLES = ("three_line", "grid", "none", "custom")


def _height_twips(value: Any, label: str) -> int | None:
    """把 ``"0.8cm"`` / ``"20pt"`` / 数字（磅）换算成缇；无法识别返回 ``None``。"""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            return round(float(value) * 20)
        length = length_from_text(str(value))
        if length is None:
            return None
        return round(float(length.twips))
    except (TypeError, ValueError, AttributeError):
        return None


def _column_widths(
    properties: dict[str, Any], columns: int, state: _RenderState, block: Table
) -> list[int]:
    """列宽（twips）：``col_widths`` 数字比例 / 绝对宽度 / ``"auto"`` 按内容估算。

    ``auto`` 的计算是**构建期**做的（CJK 按 2 个宽度单位、ASCII 1 个），
    结果确定、可测试；不交给 Word 的 autofit（Word/WPS/LibreOffice 结果不一致）。
    列表里可以混写绝对宽度与 ``"auto"``：绝对列固定，其余按内容权重分剩余宽度。
    """
    total = _table_total_width(properties, state)
    spec = properties.get("col_widths")
    if spec == "auto":
        return _allocate_auto_widths(total, _column_content_weights(block, columns))
    if not isinstance(spec, list) or len(spec) != columns:
        return [total // columns] * columns

    if all(isinstance(item, (int, float)) and item > 0 for item in spec):
        weight_sum = float(sum(spec))
        widths = [int(total * float(item) / weight_sum) for item in spec]
        widths[-1] = max(1, widths[-1] - (sum(widths) - total))
        return widths

    has_auto = any(item == "auto" for item in spec)
    if has_auto:
        if any(not isinstance(item, str) for item in spec):
            raise DocGenError(
                E_CONFIG,
                '[table] col_widths 混合 auto 时，其余列必须是带单位的绝对宽度（如 "3cm"）',
            )
        fixed: list[int | None] = []
        for item in spec:
            if item == "auto":
                fixed.append(None)
            else:
                twips = _height_twips(item, "col_widths")
                if twips is None:
                    raise DocGenError(
                        E_CONFIG, f'[table] col_widths 无法识别: {item!r}（auto 或 "3cm"）'
                    )
                fixed.append(twips)
        remaining = total - sum(value or 0 for value in fixed)
        if remaining <= 0:
            raise DocGenError(E_CONFIG, "[table] col_widths 的固定列已占满表格宽度")
        weights = _column_content_weights(block, columns)
        auto_weights = [weights[i] for i in range(columns) if fixed[i] is None]
        auto_widths = _allocate_auto_widths(remaining, auto_weights)
        iterator = iter(auto_widths)
        widths = [next(iterator) if value is None else value for value in fixed]
        widths[-1] = max(1, widths[-1] - (sum(widths) - total))
        return [int(value) for value in widths]

    if all(isinstance(item, str) for item in spec):
        absolute = [_height_twips(item, "col_widths") for item in spec]
        if all(item is not None for item in absolute):
            return [int(item or 0) for item in absolute]
        raise DocGenError(
            E_CONFIG,
            '[table] col_widths 需全部是相对比例（数字）、带单位宽度（如 "3cm"）或 "auto"',
        )
    raise DocGenError(
        E_CONFIG,
        '[table] col_widths 需全部是相对比例（数字）、带单位宽度（如 "3cm"）或 "auto"',
    )


def _column_content_weights(block: Table, columns: int) -> list[int]:
    """每列内容宽度权重：最宽单元格的显示宽度（CJK=2、ASCII=1），至少 1。"""
    weights = [1] * columns
    for row_index in range(len(block.cell_nodes)):
        for column_index in range(min(columns, len(block.cell_nodes[row_index]))):
            nodes = block.cell_nodes[row_index][column_index]
            text = "".join(_plain_text(node) for node in nodes)
            if not text and row_index < len(block.rows):
                row = block.rows[row_index]
                text = row[column_index] if column_index < len(row) else ""
            if not text and block.cells and row_index < len(block.cells):
                cells = block.cells[row_index]
                if column_index < len(cells):
                    text = _cell_blocks_text(cells[column_index].blocks)
            units = sum(2 if ord(char) > 127 else 1 for char in text)
            weights[column_index] = max(weights[column_index], min(units, 80))
    return weights


def _cell_blocks_text(blocks: list[BlockNode]) -> str:
    parts: list[str] = []
    for block in blocks:
        if isinstance(block, (Paragraph, Heading)):
            parts.append("".join(_plain_text(node) for node in block.content))
    return " ".join(parts)


def _allocate_auto_widths(total: int, weights: list[int]) -> list[int]:
    """按权重分配总宽度；最后一份吸收取整误差。"""
    if not weights:
        return []
    safe = [max(1, weight) for weight in weights]
    weight_sum = sum(safe)
    widths = [max(1, int(total * weight / weight_sum)) for weight in safe]
    widths[-1] = max(1, widths[-1] - (sum(widths) - total))
    return widths


def _column_alignment(block: Table, index: int) -> str:
    if index < len(block.alignments):
        return block.alignments[index]
    return ""


def _apply_row_height_markers(table: Any, block: Table, properties: dict[str, Any]) -> None:
    """``[[row-height:1.2cm]]``：按行覆盖全局 ``row_height``。"""
    rule = str(properties.get("row_height_rule", "atLeast"))
    for row_index in range(len(table.rows)):
        height = ""
        if block.cells and row_index < len(block.cells):
            for cell in block.cells[row_index]:
                for child in cell.blocks:
                    if isinstance(child, Paragraph):
                        for node in child.content:
                            if isinstance(node, RowHeight) and node.height:
                                height = node.height
                                break
                    if height:
                        break
                if height:
                    break
        if not height and row_index < len(block.cell_nodes):
            for nodes in block.cell_nodes[row_index]:
                for node in nodes:
                    if isinstance(node, RowHeight) and node.height:
                        height = node.height
                        break
                if height:
                    break
        if not height:
            continue
        twips = _height_twips(height, "row-height")
        if twips is not None:
            set_row_height(table.rows[row_index], twips, rule=rule)


def _apply_row_heights(table: Any, properties: dict[str, Any]) -> None:
    """行高：``[table] row_height`` / ``header_row_height``。"""
    body_height = properties.get("row_height")
    header_height = properties.get("header_row_height", body_height)
    rule = str(properties.get("row_height_rule", "atLeast"))
    for index, row in enumerate(table.rows):
        value = header_height if index == 0 else body_height
        if value is None:
            continue
        twips = _height_twips(value, "row_height")
        if twips is None:
            continue
        set_row_height(row, twips, rule=rule)


def _apply_cell_format(cell: Any, width: int | None, alignment: str, valign: str = "") -> None:
    if width is not None:
        set_cell_width(cell, width)
    if alignment:
        set_cell_alignment(cell, alignment)
    if valign:
        set_cell_vertical_alignment(cell, valign)


def _apply_table_text(
    state: _RenderState,
    cell: Any,
    properties: dict[str, Any],
    *,
    header: bool,
) -> None:
    """单元格文字格式 / 行距：``[table.text]``。

    只写**显式配置**的键（行距、段前段后、字体），不继承 ``[styles.body]``——
    单元格默认走 ``Normal``，与正文段落是两条路径；要让表格文字更紧凑，
    在 ``[table.text]`` 里显式写 ``line_spacing`` / ``space_*``。

    ``header_bold``（``[table]`` 根级，默认 ``true``）控制表头加粗；
    ``[table.text] font.bold`` 显式写了就以它为准。
    """
    text_props = properties.get("text")
    props = dict(text_props) if isinstance(text_props, dict) else {}
    header_bold = bool(properties.get("header_bold", True))
    font = props.get("font")
    explicit_bold = (
        font.get("bold") if isinstance(font, dict) and "bold" in font else props.get("font.bold")
    )
    for paragraph in cell.paragraphs:
        if props:
            _apply_paragraph_properties(paragraph, props, keys=("space", "line_spacing"))
        if explicit_bold is None:
            for run in paragraph.runs:
                run.bold = header_bold if header else None
        if props:
            for run in paragraph.runs:
                _apply_run_style(state, run, props)


def _line_points(value: Any, label: str) -> float:
    """把 ``"1.5pt"`` / ``"8px"`` / 裸数字（按磅）换算成磅；失败报 ``E5001``。"""
    length = length_from_text(str(value))
    if length is None and str(value).strip():
        try:
            length = length_from_text(f"{float(str(value).strip())}pt")
        except ValueError:
            length = None
    if length is None:
        raise DocGenError(
            E_CONFIG,
            f"无法解析 {label}: {value!r}（支持 1.5pt / 0.5pt / 8px）",
        )
    return float(length.pt)


#: 数值单元格：可选正负号 + 整数 + 可选小数；不匹配的单元格保持原样
_DECIMAL_RE = re.compile(r"^([+-]?)(\d+)(?:\.(\d+))?$")


def _decimal_columns(properties: dict[str, Any], columns: int) -> set[int]:
    """``[table] decimal_align = [2, 3]``：按 1 起的列号做小数点/个位对齐。"""
    raw = properties.get("decimal_align")
    if raw is None:
        return set()
    if not isinstance(raw, list) or not all(
        isinstance(item, int) and not isinstance(item, bool) for item in raw
    ):
        raise DocGenError(
            E_CONFIG, f"[table] decimal_align 需要列号数组（1 起），如 [2, 3]；收到 {raw!r}"
        )
    for item in raw:
        if not 1 <= item <= columns:
            raise DocGenError(
                E_CONFIG, f"[table] decimal_align 列号越界: {item}（表格共 {columns} 列）"
            )
    return {item - 1 for item in raw}


def _render_decimal_cell(paragraph: Any, text: str, width_twips: int) -> bool:
    """数值对齐：整数部分右对齐到制表位、小数部分左对齐到同一点。

    为什么不用 Word 的 ``w:tab w:val="decimal"``：实测在**表格单元格**里 Word
    不执行 decimal 对齐（正文段落却正常）；「right tab + left tab 同位置」在
    单元格里稳定生效——Word 实测小数点坐标一致，整数则按个位对齐。

    只处理纯数字（``12`` / ``12.34`` / ``-0.5``）；``N/A``、带单位等保持原样。
    """
    match = _DECIMAL_RE.fullmatch(text.strip())
    if match is None:
        return False
    sign, integer, fraction = match.groups()
    # 制表位距单元格右边缘约 0.5 英寸（720 twips），保证常见数值放得下。
    # 注意：位置恰好落在 Word **默认制表位**（每 720 twips 一个）上时，
    # Word 会把它当作默认左制表位而丢掉对齐效果（实测 3600 失败、3540 正常），
    # 所以整数倍要错开 60 twips。
    stop = max(1, width_twips - 720)
    if stop % 720 == 0:
        stop = max(1, stop - 60)
    ppr = paragraph._p.get_or_add_pPr()
    from docx.oxml.ns import qn

    from .ooxml import insert_child

    tabs = insert_child(ppr, "w:tabs")
    for value in ("right", "left") if fraction is not None else ("right",):
        element = OxmlElement("w:tab")
        element.set(qn("w:val"), value)
        element.set(qn("w:pos"), str(stop))
        tabs.append(element)
    paragraph.add_run().add_tab()
    paragraph.add_run(sign + integer)
    if fraction is not None:
        paragraph.add_run().add_tab()
        paragraph.add_run("." + fraction)
    return True


def _line_spec(
    properties: dict[str, Any], size_key: str, default_pt: float | None
) -> dict[str, str]:
    """某类线的 CT_Border 属性：``sz``（1/8 磅）+ ``color``。

    ``size_key`` 未配置时回退到 ``line_size``（统一线宽），再回退到 ``default_pt``
    （``None`` = 不写 ``sz``，交给 Word 默认）。
    """
    raw = properties.get(size_key)
    if raw is None and size_key != "line_size":
        raw = properties.get("line_size")
    spec: dict[str, str] = {}
    if raw is not None:
        spec["sz"] = str(max(2, min(96, round(_line_points(raw, f"[table] {size_key}") * 8))))
    elif default_pt is not None:
        spec["sz"] = str(max(2, min(96, round(default_pt * 8))))
    color = properties.get("line_color")
    if color is not None:
        spec["color"] = str(color).lstrip("#").upper() if str(color) != "auto" else "auto"
    return spec


def _border_spec(properties: dict[str, Any]) -> dict[str, str]:
    """``[table] line_size`` / ``line_color`` → CT_Border 属性。

    只在用户显式配置时返回；不配置就保持 Word 默认线。
    用于 ``grid`` / ``custom`` / 行横线 / 斜线（三线表另有粗细规则，见
    :func:`_three_line_specs`）。
    """
    return _line_spec(properties, "line_size", None)


#: 三线表标准线宽（磅）：顶/底粗线、栏目线细线
THREE_LINE_OUTER_PT = 1.5
THREE_LINE_HEADER_PT = 0.5


def _three_line_specs(properties: dict[str, Any]) -> tuple[dict[str, str], dict[str, str], bool]:
    """三线表三条线的 spec：``(outer, header, draw_header)``。

    标准（学位论文/学术出版）：**顶线与底线为粗线（1.5pt），栏目线为细线（0.5pt）**，
    三者粗细必须有区分——之前默认反过来（栏目线 1pt、顶底 Word 默认细线），
    与规范不符。各期刊磅值略有不同，用 ``outer_line_size`` / ``header_line_size`` 覆盖。
    """
    outer = _line_spec(properties, "outer_line_size", THREE_LINE_OUTER_PT)
    header = _line_spec(properties, "header_line_size", THREE_LINE_HEADER_PT)
    draw_header = _table_flag(properties, "header_line", True)
    return outer, header, draw_header


def _three_line_aux_spec(properties: dict[str, Any]) -> dict[str, str]:
    """辅助线（``[[aux]]``）的线宽：默认与栏目线一致（细线）。"""
    header = _line_spec(properties, "header_line_size", THREE_LINE_HEADER_PT)
    if properties.get("aux_line_size") is None and properties.get("line_size") is None:
        return {"sz": header["sz"]} | ({"color": header["color"]} if "color" in header else {})
    return _line_spec(properties, "aux_line_size", THREE_LINE_HEADER_PT)


#: 表格可用到的边（与 CT_TblBorders 的元素名一致）
TABLE_EDGES = ("top", "left", "bottom", "right", "insideH", "insideV")


def _table_edges(properties: dict[str, Any], spec: dict[str, str]) -> dict[str, str]:
    """按 ``[table] style`` + ``[table.edges]`` 算出每条边的线型。"""
    style = properties.get("borders", "three_line")
    line_style = str(properties.get("line_style", "single"))

    if style == "grid":
        values: dict[str, str] = {edge: line_style for edge in TABLE_EDGES}
    elif style == "custom":
        # custom：默认无框线，逐边由 [table.edges] 打开
        values = {edge: "none" for edge in TABLE_EDGES}
    else:  # none
        values = {edge: "none" for edge in TABLE_EDGES}

    overrides = properties.get("edges")
    if isinstance(overrides, dict):
        for edge, value in overrides.items():
            if edge not in TABLE_EDGES:
                raise DocGenError(
                    E_CONFIG,
                    f"[table.edges] 不认识的边: {edge!r}（可用：{', '.join(TABLE_EDGES)}）",
                )
            values[edge] = str(value)
    return values


def _apply_table_borders(table: Any, properties: dict[str, Any], header_rows: int) -> None:
    spec = _border_spec(properties)
    style = properties.get("borders", "three_line")
    line_style = str(properties.get("line_style", "single"))
    if style == "three_line":
        outer, header, draw_header = _three_line_specs(properties)
        apply_three_line_borders(
            table,
            header_rows=header_rows,
            spec=outer,
            header_spec=header,
            draw_header=draw_header,
            style=line_style,
        )
    else:
        edges = _table_edges(properties, spec)
        borders: dict[str, Any] = {}
        for edge, value in edges.items():
            borders[edge] = {"val": value, **spec} if value != "none" else {"val": "none"}
        set_table_borders(table, **borders)

    # 行间横线：每行（除最后一行）底部加一条线——Word 没有「行分隔线」概念，
    # 只能逐单元格写 tcBorders/bottom
    row_lines = properties.get("row_lines")
    if row_lines:
        line = (
            row_lines if isinstance(row_lines, str) else str(properties.get("line_style", "single"))
        )
        for row in list(table.rows)[:-1]:
            for cell in row.cells:
                set_cell_border(cell, "bottom", val=line, space="0", **spec)


# --------------------------------------------------------------------------
# 行内
# --------------------------------------------------------------------------
def _render_inlines(
    state: _RenderState,
    paragraph: Any,
    nodes: list[InlineNode],
    context_style: str | None,
) -> None:
    for node in nodes:
        _render_inline(state, paragraph, node, context_style)


def _render_inline(
    state: _RenderState,
    paragraph: Any,
    node: InlineNode,
    context_style: str | None,
) -> None:
    if isinstance(node, Text):
        _add_text_run(state, paragraph, node.content, context_style)
    elif isinstance(node, Code):
        _render_inline_code(state, paragraph, node.content)
    elif isinstance(node, Break):
        paragraph.add_run().add_break()
    elif isinstance(node, Math):
        _render_math_inline(state, paragraph, node.latex)
    elif isinstance(node, Ref):
        _render_ref(state, paragraph, node.target)
    elif isinstance(node, Footnote):
        _render_footnote(state, paragraph, node.content)
    elif isinstance(node, Endnote):
        _render_endnote(state, paragraph, node.text)
    elif isinstance(node, Anon):
        raise DocGenError(
            E_CONFIG,
            "[[anon:...]] 未处理（请用 docgen build/check --blind，或先调用 blind.apply_blind）",
        )
    elif isinstance(node, Conditional):
        raise DocGenError(
            E_CONFIG,
            "[[if-blind:...]] / [[if-public:...]] 未处理（请先调用 blind.apply_blind）",
        )
    elif isinstance(node, Var):
        raise DocGenError(
            E_CONFIG,
            f"[[var:{node.name}]] 未处理（请用 docgen build/check，或先调用 vars.apply_vars）",
        )
    elif isinstance(node, Styled):
        _render_styled(state, paragraph, node, context_style)
    elif isinstance(node, Link):
        _render_link(state, paragraph, node, context_style)
    elif isinstance(node, Image):
        _add_picture(state, paragraph, node.src)
    elif isinstance(node, DiagonalHeader):
        # 表格之外没有斜线的载体：两段文字拼起来当普通文本（不静默丢内容）
        text = " ".join(part for part in (node.upper, node.lower) if part)
        paragraph.add_run(text)
    elif isinstance(node, AuxLine):
        # 表格之外没有「行」的概念，辅助线标记直接忽略（不产生文字）
        pass
    elif isinstance(node, Cite):
        # 编号在构建期分配并烘焙（见 bibliography.plan_bibliography）
        from ..bibliography import citation_text

        plan = state.bibliography
        text = (
            citation_text(
                node.keys,
                plan.numbers,
                labels=getattr(plan, "labels", None),
                style=getattr(plan, "citation_style", "numeric"),
                bracket=getattr(plan, "citation_bracket", "square"),
            )
            if plan is not None
            else ""
        )
        if text:
            run = paragraph.add_run(text)
            if plan is not None and getattr(plan, "citation_superscript", False):
                run.font.superscript = True


def _render_bibliography(state: _RenderState) -> None:
    """渲染「参考文献」标题 + 条目。

    标题借用 ``Heading 1`` 样式（字号/间距/大纲级别），但显式取消编号——
    否则会被自动编号成「6 参考文献」。
    """
    plan = state.bibliography
    if plan is None or not plan.entries:
        return
    heading = state.document.add_paragraph(style="Heading 1")
    set_paragraph_numbering_none(heading)
    heading.add_run(plan.title)
    hanging = getattr(plan, "hanging_chars", 0)
    base_points = _body_font_points(state)
    for entry in plan.entries:
        paragraph = state.document.add_paragraph()
        _apply_body_paragraph(state, paragraph)
        set_paragraph_indent(paragraph, first_line_chars=0)
        if hanging:
            set_paragraph_indent(paragraph, hanging_chars=hanging, base_points=base_points)
        paragraph.add_run(entry)


def _render_caption_list(state: _RenderState, block: CaptionList) -> None:
    """插图清单 / 附表清单：题注编号 + 文字 + ``PAGEREF`` 页码域。"""
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
    from docx.shared import Twips

    from ..numbering import CAPTION_KINDS, caption_kind, iter_blocks

    kind = "figures" if block.kind.strip().lower() in ("figures", "figure") else "tables"
    target_kind = "figure" if kind == "figures" else "table"
    settings = state.config.namespace("list")
    title = str(settings.get(kind) or ("插图清单" if kind == "figures" else "附表清单"))
    level = settings.get("heading_level", 1)
    try:
        level_int = int(level)
    except (TypeError, ValueError):
        raise DocGenError(E_CONFIG, f"[list] heading_level 需要整数: {level!r}") from None
    if not 1 <= level_int <= 9:
        raise DocGenError(E_CONFIG, f"[list] heading_level 需要在 1–9: {level!r}")
    entry_style = str(settings.get("entry_style", "") or "").strip()
    entry_properties: dict[str, Any] = {}
    if entry_style:
        raw_properties = state.styles.get(entry_style)
        if not isinstance(raw_properties, dict):
            raise DocGenError(E_CONFIG, f"[list] entry_style 未定义: {entry_style!r}")
        entry_properties = raw_properties

    heading = state.document.add_paragraph(style=f"Heading {level_int}")
    set_paragraph_numbering_none(heading)
    heading.add_run(title)

    label_separator, title_separator = _caption_separators(state)
    page_width = page_content_width(state.document)
    for caption in iter_blocks(state.blocks):
        if not isinstance(caption, NamedBlock) or not caption.label:
            continue
        if caption_kind(caption) != target_kind:
            continue
        number = state.caption_numbers.get(caption.label, "")
        text = _caption_text(caption)
        paragraph = state.document.add_paragraph()
        _apply_body_paragraph(state, paragraph)
        set_paragraph_indent(paragraph, first_line_chars=0)
        paragraph.paragraph_format.tab_stops.add_tab_stop(
            Twips(page_width), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS
        )
        line = f"{CAPTION_KINDS[target_kind]}{label_separator}{number}"
        if text:
            line += f"{title_separator}{text}"
        paragraph.add_run(line)
        paragraph.add_run().add_tab()
        append_field(paragraph, f"PAGEREF {caption.label} \\h", "1")
        if entry_properties:
            _apply_paragraph_properties(paragraph, entry_properties)
            for run in paragraph.runs:
                _apply_run_style(state, run, entry_properties)


def _render_link(
    state: _RenderState,
    paragraph: Any,
    node: Link,
    context_style: str | None,
) -> None:
    """``[文字](url)`` → 真正的 Word 超链接（关系项 + ``w:hyperlink``），不是只加下划线。"""
    from .ooxml import wrap_external_hyperlink

    start = len(paragraph._p)
    _render_inlines(state, paragraph, node.content, context_style)
    if not node.url:
        for run in paragraph.runs:
            run.font.underline = True
        return
    hyperlink = wrap_external_hyperlink(state.document.part, paragraph, node.url, start)
    _apply_hyperlink_style(state, hyperlink)


def _apply_hyperlink_style(state: _RenderState, hyperlink: Any) -> None:
    """超链接颜色/下划线：默认**黑色（跟随正文）+ 无下划线**。

    学位论文/正式报告的规范是「全文黑色文字」，Zotero 等工具插进来的蓝链、
    下划线在印刷稿里都算差错，所以默认不写颜色（继承段落样式 = 正文颜色）、
    也不加下划线；电子版想要 Word 惯例的蓝链可以显式配置
    ``[styles.hyperlink] font.color = "0563C1"`` / ``underline = "single"``。

    ``font.color = "auto"`` 表示不写颜色、跟随段落样式（正文黑）；``underline``
    只支持这两个键，别的一律忽略——超链接字体/字号跟随所在段落。
    """
    properties = state.styles.get("hyperlink")
    properties = properties if isinstance(properties, dict) else {}
    font_raw = properties.get("font")
    font = font_raw if isinstance(font_raw, dict) else {}
    raw_color = font.get("color", properties.get("color", properties.get("font.color", "auto")))
    raw_underline = font.get(
        "underline", properties.get("underline", properties.get("font.underline", False))
    )
    color = str(raw_color).strip() if raw_color is not None else "auto"
    if color.lower() in ("", "auto"):
        color = ""
    elif not re.fullmatch(r"#?[0-9A-Fa-f]{6}", color):
        raise DocGenError(
            E_CONFIG,
            f"[styles.hyperlink] font.color 需要 6 位十六进制或 auto: {raw_color!r}",
        )
    else:
        color = color.lstrip("#").upper()
    underline = _hyperlink_underline(raw_underline)

    for run in hyperlink.findall(f"{_W_NS}r"):
        rpr = run.find(f"{_W_NS}rPr")
        if rpr is None:
            rpr = OxmlElement("w:rPr")
            run.insert(0, rpr)
        if color:
            element = rpr.find(f"{_W_NS}color")
            if element is None:
                element = OxmlElement("w:color")
                rpr.append(element)
            element.set(f"{_W_NS}val", color)
        else:
            existing = rpr.find(f"{_W_NS}color")
            if existing is not None:
                rpr.remove(existing)
        if underline:
            element = rpr.find(f"{_W_NS}u")
            if element is None:
                element = OxmlElement("w:u")
                rpr.append(element)
            element.set(f"{_W_NS}val", "single")
        else:
            existing = rpr.find(f"{_W_NS}u")
            if existing is not None:
                rpr.remove(existing)


def _hyperlink_underline(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("true", "1", "yes", "single", "on"):
        return True
    if text in ("false", "0", "no", "none", "off", ""):
        return False
    raise DocGenError(E_CONFIG, f"[styles.hyperlink] underline 需要 true/false，收到 {raw!r}")


def _render_inline_code(state: _RenderState, paragraph: Any, text: str) -> Any:
    """行内代码：等宽字体 + **run 级灰底**。

    段落里与表格单元格里都走这里，保证两处外观一致。
    底纹必须画在 run 上（``w:rPr/w:shd``）——段落底纹会涂满整行、看起来像代码块。
    """
    run = paragraph.add_run(text)
    properties = _code_properties(state, "")
    # 行内代码同理：等宽字体不写 eastAsia，中文仍走正文字体
    _apply_run_style(state, run, properties, east_asia=False)
    # 底纹优先级：config 的 inline_background > shading.fill > 引擎默认浅灰。
    # 默认值是为了「开了就有、且和代码块的 F5F5F5 略有区分」。
    # 想彻底关掉：config 写 inline_background = ""（空串不画底纹）。
    fill = properties.get(
        "inline_background", properties.get("shading.fill", DEFAULT_INLINE_CODE_FILL)
    )
    if isinstance(fill, str) and fill:
        set_run_shading(run, fill)
    return run


def _render_styled(
    state: _RenderState,
    paragraph: Any,
    node: Styled,
    context_style: str | None,
) -> None:
    """``Styled``：先渲染内容，再把样式属性写到这一段新建的 run 上。

    ``sup`` / ``sub`` 是**语义名**：即便 config 未声明 ``[styles.sup]``，仍走上下标
    （手册 §6.2.3 的 ``[上标]{.sup}`` 与 ``H~2~O``）。

    ``node.style_name`` 先经 ``[inline]`` 映射解析成**实际样式名**：
    ``[inline] sup = "sup_caret"`` 时 ``^x^`` 会去找 ``[styles.sup_caret]``。
    """
    semantic = node.style_name
    if semantic in INLINE_STYLE_NAMES:
        semantic = state.config.inline_style_name(semantic)
    properties = state.styles.get(semantic, {})
    start = len(paragraph.runs)
    _render_inlines(state, paragraph, node.content, context_style or None)

    if properties:
        for run in paragraph.runs[start:]:
            _apply_run_style(state, run, properties)
            # 字符级边框/底纹：只框住这段文字，不整行、不与相邻段合并
            _apply_style_run_extras(run, properties)
        # 段落级键也能通过行内样式表达：「署名行要居中且不缩进」这类需求，
        # 逐段开关会让 DFM 语法变复杂，而 `[署名]{.signature}` 已经能指到样式名。
        # 只认 alignment / first_line_chars / left_chars —— 其余段落属性（间距等）仍归正文段落管。
        _apply_inline_paragraph_style(paragraph, properties)
    if node.style_name in ("sup", "sub"):
        # 上下标与 config 样式**都要生效**：以前这里提前 return，config 里的
        # [styles.sup] / [styles.sub]（如字号）会被整段丢掉（实测踩到）
        for run in paragraph.runs[start:]:
            _set_vertical_align(run, "superscript" if node.style_name == "sup" else "subscript")


def _apply_inline_paragraph_style(paragraph: Any, properties: dict[str, Any]) -> None:
    """把行内样式里的**段落级**键写到所在段落。

    支持 ``alignment`` / ``first_line_chars`` / ``left_chars`` / ``space_before`` / ``space_after``。

    为什么允许：正文段落统一套 ``first_line_chars``（中文首行缩进 2 字符），
    但封面署名、图表标题这类段落需要 0 缩进或居中，而 DFM 没有块级样式语法。
    ``[文字]{.样式名}`` 是唯一能「就近指到某个样式」的写法，所以让它承载这些键。
    """
    before = properties.get("space_before")
    if before is not None:
        _apply_space(paragraph, "before", before)
    after = properties.get("space_after")
    if after is not None:
        _apply_space(paragraph, "after", after)
    alignment = properties.get("alignment")
    if alignment:
        set_paragraph_alignment(paragraph, _normalise_alignment(str(alignment)))
    indent = properties.get("first_line_chars")
    if indent is not None:
        set_paragraph_indent(paragraph, first_line_chars=int(indent))
    left = properties.get("left_chars")
    if left is not None:
        set_paragraph_indent(paragraph, left_chars=int(left))


def _set_vertical_align(run: Any, value: str) -> None:
    """写 ``w:vertAlign``（上下标）；``w:sz`` 的缩放由 Word 自己处理。"""
    from docx.oxml.ns import qn

    from .ooxml import insert_child

    insert_child(run._element.get_or_add_rPr(), "w:vertAlign", **{"w:val": value})
    assert run._element.find(qn("w:rPr")) is not None


def _add_text_run(
    state: _RenderState,
    paragraph: Any,
    content: str,
    context_style: str | None,
) -> None:
    run = paragraph.add_run(content)
    properties = state.styles.get(context_style, {}) if context_style else {}
    if properties:
        _apply_run_style(state, run, properties)


def _apply_run_style(
    state: _RenderState,
    run: Any,
    properties: dict[str, Any],
    *,
    east_asia: bool = True,
) -> None:
    """把 config 的样式属性写进 run（只认已知字段，保证「config 驱动」）。

    支持两种取值写法：点号键展开成的嵌套表（``font.name``）与扁平键。

    ``east_asia``：`font.name` 是否同时写 ``w:eastAsia``。
    中文文档里**必须**写——Word 对 CJK 字符取的是 ``w:eastAsia``，
    只写 ascii/hAnsi/cs 时 `font.name = "黑体"` 对中文是空操作（实测反馈）。
    代码块/行内代码传 ``False``：等宽字体没有中文字形，eastAsia 要留给样式链，
    否则代码块里的中文会掉字体。
    """
    from ..units import to_points

    font = properties.get("font")
    font = font if isinstance(font, dict) else {}

    name = font.get("name", properties.get("font.name"))
    latin = font.get("latin", properties.get("font.latin"))
    size = font.get("size", properties.get("font.size"))
    color = font.get("color", properties.get("font.color"))
    bold = font.get("bold", properties.get("font.bold"))
    italic = font.get("italic", properties.get("font.italic"))
    strike = properties.get("strike", font.get("strike"))
    underline = font.get("underline", properties.get("font.underline"))

    # 中文（eastAsia）与西文（ascii/hAnsi/cs）可分开：latin 给了就只写西文
    western = latin if latin else name
    apply_font(
        run,
        str(western) if western else None,
        size=to_points(size) if size is not None else None,
        bold=bool(bold) if bold is not None else None,
        italic=bool(italic) if italic is not None else None,
        strike=bool(strike) if strike is not None else None,
        color=str(color) if color else None,
        underline=bool(underline) if underline is not None else None,
        east_asia=str(name) if name and east_asia else None,
    )
    spacing, scale, kerning = character_spacing_values(properties)
    if spacing is not None or scale is not None or kerning is not None:
        set_character_spacing(run._element, spacing=spacing, scale=scale, kerning=kerning)


def _render_math_inline(state: _RenderState, paragraph: Any, latex: str) -> None:
    """行内公式：OMML 直接挂在段落里（与文字同一行）；失败则降级成 LaTeX 文本。"""
    result = latex_to_omml(
        latex,
        engine=state.math_engine,
        on_fail=state.math_on_fail,
        xsl_path=state.math_xsl,
    )
    if result.ok and append_omml(paragraph, result.omml or ""):
        return
    _math_fallback(state, paragraph, latex)


def _code_properties(state: _RenderState, language: str) -> dict[str, Any]:
    """代码块样式：base ``[code_block]`` 与语言变体 ``[code_block.<lang>]`` **深合并**。

    必须深合并：两者都可能带嵌套表（``font.color`` / ``font.name``），
    浅合并会让变体的 ``font.color`` 被 base 的 ``font`` 整个覆盖掉。
    """
    from ..config import deep_merge

    properties = dict(state.styles.get("code_block", {}))
    language = language.strip()
    if language:
        variant = state.styles.get(f"code_block.{language}")
        if variant:
            properties = deep_merge(properties, variant)
    return properties


def _points(value: Any) -> float:
    """已由 :mod:`docgen.units` 统一，这里只保留给旧调用点的薄包装。"""
    from ..units import to_points

    return float(to_points(value).pt)


def _ensure_update_fields(document: Any) -> None:
    """settings.xml 补 ``updateFields``：Word 打开时自动更新目录/编号域。

    **必须按 schema 顺序插入**，不能 ``append`` 到末尾：``CT_Settings`` 的元素顺序
    固定，排在错误位置时严格按 schema 解析的实现会直接忽略它——那种情况下连 Word
    都不会自动更新域，读者看到的就全是缓存值（实测反馈点名的第二处问题）。
    """
    from .ooxml import insert_child

    settings = document.settings.element
    if settings.find(f"{_W_NS}updateFields") is None:
        insert_child(settings, "w:updateFields", **{"w:val": "true"})
