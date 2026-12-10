"""DOCX Compiler 中间表示（IR）。

契约（手册 5.2）：

- 所有节点是 ``frozen`` dataclass：按值相等、不可变、字段全类型标注。
- 行内节点继承 :class:`Inline`，块级节点继承 :class:`Block`。
- 每个块级节点都带 ``source_line``（1 起，指向 DFM 源文件行号）。
- 字段名与 Markdown 语法无关，渲染层只认 IR。
"""

from dataclasses import dataclass, field

__all__ = [
    "Anon",
    "AuxLine",
    "Bibliography",
    "Block",
    "BlockQuote",
    "Break",
    "CaptionList",
    "CellBorder",
    "Cite",
    "Code",
    "CodeBlock",
    "Conditional",
    "DiagonalHeader",
    "Endnote",
    "Footnote",
    "Formula",
    "Heading",
    "Image",
    "ImageBlock",
    "Include",
    "Inline",
    "Link",
    "ListBlock",
    "ListItem",
    "Math",
    "NamedBlock",
    "PageBreak",
    "Paragraph",
    "Ref",
    "RowHeight",
    "SectionBreak",
    "StyleRule",
    "Styled",
    "Table",
    "TableCell",
    "TableOption",
    "Text",
    "ThematicBreak",
    "Toc",
    "Var",
]


# --------------------------------------------------------------------------
# 行内节点
# --------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Inline:
    """行内节点基类：只作为类型标记，不携带字段。"""


@dataclass(frozen=True, slots=True)
class Text(Inline):
    content: str


@dataclass(frozen=True, slots=True)
class Styled(Inline):
    """``[文字]{.样式名}``：content 为样式作用域内的行内节点。"""

    content: list["InlineNode"]
    style_name: str


@dataclass(frozen=True, slots=True)
class Code(Inline):
    content: str


@dataclass(frozen=True, slots=True)
class Math(Inline):
    latex: str
    display: bool = False


@dataclass(frozen=True, slots=True)
class Link(Inline):
    url: str
    content: list["InlineNode"]


@dataclass(frozen=True, slots=True)
class Image(Inline):
    """``[[img:path]]``：src 为原始路径，alt 为可选替代文本。"""

    src: str
    alt: str = ""


@dataclass(frozen=True, slots=True)
class Break(Inline):
    """硬换行。"""


@dataclass(frozen=True, slots=True)
class Anon(Inline):
    """``[[anon:文本]]``：盲审版渲染成占位符，正常版渲染原文（姓名 / 导师）。"""

    text: str


@dataclass(frozen=True, slots=True)
class Conditional(Inline):
    """``[[if-blind:文本]]`` / ``[[if-public:文本]]``：按构建模式取内容。"""

    mode: str
    text: str


@dataclass(frozen=True, slots=True)
class Var(Inline):
    """``[[var:name]]``：构建期变量（日期 / 版本 / 学校名），由 CLI ``--var`` 或 ``[vars]`` 提供。"""

    name: str


@dataclass(frozen=True, slots=True)
class Ref(Inline):
    """``[[ref:目标]]``：交叉引用（渲染成 Word 的 REF 域）。"""

    target: str


@dataclass(frozen=True, slots=True)
class Endnote(Inline):
    """``[[en:文字]]``：行内**尾注**（渲染成引用 run + ``word/endnotes.xml`` 条目）。

    与脚注同一套机制：编号由 Word 自动生成，条目落在文末（或节末）。
    """

    text: str


@dataclass(frozen=True, slots=True)
class Footnote(Inline):
    """``[[fn:...]]``：行内脚注（渲染成引用 run + ``word/footnotes.xml`` 条目）。

    ``content`` 支持行内样式/公式/引用；超链接与图片暂不支持。
    """

    content: list["InlineNode"]


@dataclass(frozen=True, slots=True)
class DiagonalHeader(Inline):
    """``[[diag:右上;左下]]``：表格单元格的**斜线表头**。

    分隔符用 ``;`` 而不是 ``|``——``|`` 是 GFM 表格的单元格分隔符，
    写在单元格里会把表格结构拆坏。

    渲染时给单元格加 ``w:tcBorders/w:tl2br`` 斜线（左上→右下），并把两段文字
    分成两段：右上那段右对齐、左下那段左对齐。
    """

    upper: str = ""
    lower: str = ""


@dataclass(frozen=True, slots=True)
class RowHeight(Inline):
    """``[[row-height:1.2cm]]``：给表格当前行设置行高（标记不渲染文字）。"""

    height: str = ""


@dataclass(frozen=True, slots=True)
class TableOption(Inline):
    """逐表覆盖 ``[table]`` 配置的标记：``[[table-width:80%]]`` / ``[[col-widths:3,2,5]]``。

    写在**表格任意单元格**里，作用于整张表；同一张表写多个同名标记时取第一个。
    标记本身不渲染文字。``name`` 为选项名（``table-width`` / ``col-widths``），
    ``value`` 为原样的值串（解析与校验在渲染层，便于统一报 ``E5001`` 类错误）。
    """

    name: str = ""
    value: str = ""


@dataclass(frozen=True, slots=True)
class CellBorder(Inline):
    """``[[border:all]]`` / ``[[border:top,bottom style=double size=1.5pt]]``。

    写在**表格单元格**里，给该单元格逐边加边框；标记本身不渲染文字。
    ``edges`` 支持 ``all`` 或 ``top,left,bottom,right`` 组合。
    """

    edges: tuple[str, ...] = ("all",)
    style: str = "single"
    size: str = "0.5pt"
    color: str = "auto"
    space: str = "0"


@dataclass(frozen=True, slots=True)
class AuxLine(Inline):
    """``[[aux]]``：给**表格当前行**上方加一条辅助横线（三线表的「合计线」）。

    三线表在「合计 / 小计 / 统计处理结果」行上方常需要一条辅助细线。
    标记写在任意单元格里都作用于整行，标记本身不渲染文字：

    ```markdown
    | 项目 | 金额 |
    | --- | --- |
    | A | 10 |
    | [[aux]] 合计 | 10 |
    ```
    """


@dataclass(frozen=True, slots=True)
class Cite(Inline):
    """``[[cite:key1,key2]]``：文献引用（顺序编码制，编号在构建期烘焙）。

    ``keys`` 是文献库里的条目名；渲染成 ``[1]`` / ``[1,2]`` / ``[1-3]``，
    编号按**首次出现顺序**分配，与题注的 ``SEQ``/``REF`` 烘焙思路一致。
    """

    keys: tuple[str, ...] = ()


InlineNode = (
    Text
    | Styled
    | Code
    | Math
    | Link
    | Image
    | Break
    | Ref
    | Endnote
    | Footnote
    | DiagonalHeader
    | AuxLine
    | CellBorder
    | RowHeight
    | TableOption
    | Cite
    | Anon
    | Conditional
    | Var
)


# --------------------------------------------------------------------------
# 块级节点
# --------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Block:
    """块级节点基类：每个块级节点都必须能指回源行号。"""

    source_line: int


@dataclass(frozen=True, slots=True)
class Heading(Block):
    """标题：``level`` 1–9；``unnumbered`` 来自 ``# 摘要 {-}`` 标记。

    ``unnumbered`` 只影响编号/章号计算，不影响大纲级别（仍进 TOC 与导航窗格）。
    """

    level: int
    content: list[InlineNode]
    unnumbered: bool = False


@dataclass(frozen=True, slots=True)
class Paragraph(Block):
    content: list[InlineNode]


@dataclass(frozen=True, slots=True)
class ListItem(Block):
    """列表项：内容本身是块级节点序列（支持嵌套列表）。"""

    content: list["BlockNode"] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ListBlock(Block):
    ordered: bool
    items: list[ListItem]


@dataclass(frozen=True, slots=True)
class CodeBlock(Block):
    language: str
    content: str


@dataclass(frozen=True, slots=True)
class Formula(Block):
    latex: str
    display: bool = True


@dataclass(frozen=True, slots=True)
class ImageBlock(Block):
    """独立一行的 ``[[img:path]]``；属性可来自标记或 ``[image]`` 配置。

    ``wrap`` 非空时渲染成**浮动图片**（``wp:anchor``）：文字环绕方式见
    :func:`docxc.render.ooxml.set_floating_picture`；``dist`` 是四周留白、
    ``vpos`` 是相对所在段落的垂直偏移（两者都带单位）。
    """

    src: str
    alt: str = ""
    width: str = ""
    align: str = ""
    wrap: str = ""
    dist: str = ""
    vpos: str = ""
    crop: str = ""


@dataclass(frozen=True, slots=True)
class Include(Block):
    """``[[include:相对路径]]``：把另一个 DFM 文件按块拼进当前位置。

    解析期只产出节点；由 :func:`docxc.include.expand_includes` 递归展开
    （CLI ``build`` / ``check`` 自动展开）。相对路径按**包含它的文件**所在目录解析。
    """

    path: str


@dataclass(frozen=True, slots=True)
class StyleRule(Block):
    """``[[style:名称]]``：空段落 + 该样式声明的段落级属性（边框 / 底纹 / 段距）。

    用于封面填写下划线、签名线、提示框这类「只有格式、没有文字」的段落；
    样式属性由渲染期从 ``[styles.名称]`` 读取，不要求存在同名 Word 样式。
    """

    style_name: str


@dataclass(frozen=True, slots=True)
class ThematicBreak(Block):
    """``---`` 分隔线。"""


@dataclass(frozen=True, slots=True)
class PageBreak(Block):
    """独立的 ``[[pagebreak]]``：与 ``---`` 不同，它是 DFM 自研的分页标记。"""


@dataclass(frozen=True, slots=True)
class Toc(Block):
    """``[[toc]]``：目录占位（渲染成 Word 的 TOC 域）。"""


@dataclass(frozen=True, slots=True)
class SectionBreak(Block):
    """``[[sectionbreak]]``：换到下一个 ``[[sections]]`` 配置描述的新节。

    有了它，多节文档才能把内容分到前几节里（否则渲染器只能在开头一次性建节，
    结果所有内容都落进最后一节、前面全是空页——实测反馈的「空白封面」）。
    """


@dataclass(frozen=True, slots=True)
class NamedBlock(Block):
    """``\\begin{名字 属性} ... \\end{名字}``：命名块容器（题注、公式、摘要……）。

    ``attributes`` 来自 Pandoc 属性语法（``{.class #id key=value}``），
    解析成 ``{"classes": ..., "id": ..., 其它键: ...}``。``label`` 是 ``#id`` 的快捷取用，
    供 ``[[ref:...]]`` 交叉引用；``name`` 不含 ``code:`` 前缀——``\\begin{code:lang}``
    直接变成 :class:`CodeBlock`。
    """

    name: str
    content: list["BlockNode"] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)
    label: str = ""


@dataclass(frozen=True, slots=True)
class BlockQuote(Block):
    content: list["BlockNode"]


@dataclass(frozen=True, slots=True)
class TableCell:
    """表格单元格（支持合并）。

    ``blocks`` 是单元格内容（段落/列表/公式/图片），**禁止嵌套表格**，
    且块序列最多 2 层（手册 §6.3.2 的硬约束）。
    """

    blocks: list["BlockNode"] = field(default_factory=list)
    colspan: int = 1
    rowspan: int = 1
    is_merge_continuation: bool = False
    diag: int = 0
    diag_parts: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Table(Block):
    """表格：``rows`` 是单元格文本行（GFM 简单表格），第一行是表头。

    ``cells`` 是结构化单元格（支持合并），给了它就优先于 ``rows``；
    ``alignments`` 来自 GFM 分隔行（``:---`` / ``:---:`` / ``---:``），
    每列取值 ``left`` / ``center`` / ``right``，空列表表示未声明。

    ``cell_nodes`` 是每个单元格的**行内 IR**（与 ``rows`` 同形状）：
    有了它，单元格里的加粗、行内代码、公式、链接才不会被拍平成纯文本。
    ``rows`` 保留原样文本，供不支持富文本的路径（如规范结构对比）使用。
    """

    rows: list[list[str]]
    cells: list[list[TableCell]] = field(default_factory=list)
    alignments: list[str] = field(default_factory=list)
    cell_nodes: list[list[list["InlineNode"]]] = field(default_factory=list)
    #: 首行是否为表头（GFM 表格恒为 ``True``；``tablegrid`` 可用 ``\\row noheader`` 关）
    header: bool = True


@dataclass(frozen=True, slots=True)
class CaptionList(Block):
    """``[[list:figures]]`` / ``[[list:tables]]``：插图清单 / 附表清单占位。

    条目由题注自动生成（编号 + 题注文字 + PAGEREF 页码域）；页码依赖查看器更新。
    """

    kind: str = "figures"


@dataclass(frozen=True, slots=True)
class Bibliography(Block):
    """``[[bibliography]]``：参考文献表占位（生成在当前位置）。

    不写这个标记时，只要正文里有 ``[[cite:...]]``，参考文献表会自动追加到文末。
    """


BlockNode = (
    Heading
    | Paragraph
    | ListBlock
    | CodeBlock
    | Formula
    | ImageBlock
    | Include
    | ThematicBreak
    | StyleRule
    | PageBreak
    | NamedBlock
    | Toc
    | SectionBreak
    | BlockQuote
    | Table
    | Bibliography
    | CaptionList
)
