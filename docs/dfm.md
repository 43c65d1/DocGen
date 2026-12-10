# DFM 子集

DFM = DOCX Compiler Flavored Markdown。当前实现的是手册 §5.1 定义的子集，
所有语法最终都变成 [IR](../src/docxc/ir.py) 节点；解析器不产生 HTML。

## 块级

| 语法 | IR 节点 |
|---|---|
| `#` ~ `######` 标题 | `Heading(level=1..6, content=[...], source_line=N)` |
| 普通段落 | `Paragraph(content=[...], source_line=N)` |
| `-` `*` `+` 无序列表 | `ListBlock(ordered=False, items=[ListItem(...)])` |
| `1.` `2.` 有序列表 | `ListBlock(ordered=True, items=[...])` |
| 列表嵌套（缩进 2 空格） | 子 `ListBlock` 放进父 `ListItem.content` |
| `>` 引用 | `BlockQuote(content=[块级节点...])` |
| ```` ```lang ```` 代码块 | `CodeBlock(language="lang", content="...")` |
| `---` 分隔线 | `ThematicBreak` |
| `\|a\|b\|` 简单表格 | `Table(rows=[["a", "b"], ...])`（第一行是表头） |
| 独立一行的 `[[img:path]]` | `ImageBlock(src="path")` |
| 独立一行的 `[[pagebreak]]` | `PageBreak()`（分页符） |
| 独立一行的 `[[toc]]` | `Toc()`（Word 的 TOC 域） |
| 独立一行的 `[[sectionbreak]]` | `SectionBreak()`（切到下一个 `[[sections]]` 配置的新节） |
| 独立一行的 `[[bibliography]]` | `Bibliography()`（参考文献表占位；不写则自动追加到文末） |
| 独立一行的 `[[list:figures]]` / `[[list:tables]]` | `CaptionList(kind="figures"|"tables")`（插图/附表清单） |
| 独立成段的 `$$ ... $$` | `Formula(latex="...")` |

## 行内

| 语法 | IR 节点 |
|---|---|
| `**粗体**` | `Styled(content=[...], style_name="strong")` |
| `*斜体*` | `Styled(content=[...], style_name="em")` |
| `~~删除~~` | `Styled(content=[...], style_name="strike")` |
| `` `code` `` | `Code(content="...")` |
| `[文字](url)` | `Link(url="url", content=[...])` |
| `[文字]{.样式名}` | `Styled(content=[...], style_name="样式名")` |
| `[[img:path]]`（行内） | `Image(src="path")` |
| `[[var:name]]`（行内） | `Var(name)`（构建期替换为 `[vars]` / `--var` 的值） |
| `[[pagebreak]]`（行内） | `Break()` |
| `[[sectionbreak]]`（行内） | `Break()`（分节是块级动作，行内只当换行） |
| `[[diag:右上;左下]]` | `DiagonalHeader(upper="右上", lower="左下")`（表格单元格里的斜线表头；用 `;` 分隔） |
| `[[aux]]` | `AuxLine()`（表格**该行上方**加一条辅助横线，用于合计/小计行；标记不渲染文字） |
| `[[cite:key1,key2]]` | `Cite(keys=("key1", "key2"))`（文献引用；文献库用 `--refs` 或 `[bibliography] file`） |
| `[[fn:文字]]` | `Footnote(content=[...])`（脚注；内容按行内规则解析，支持样式/代码/公式/链接/图片） |
| `[[en:文字]]` | `Endnote(text=...)`（尾注；条目落在文末/节末） |
| `[[merge:2]]` / `[[merge:2,3]]` | `TableCell(colspan=2[, rowspan=3])`（仅表格单元格内；合并标记本身不渲染） |
| `$x^2$` | `Math(latex="x^2", display=False)` |
| `H~2~O` | `Styled(content=[Text("2")], style_name="sub")` |
| `E=mc^2^` | `Styled(content=[Text("2")], style_name="sup")` |
| `[上标]{.sup}` / `[下标]{.sub}` | `Styled(style_name="sup"/"sub")` |
| 硬换行（行尾两空格或 `\`） | `Break()` |

上下标是 Pandoc 风格的单字符标记：内容不能含空白或换行，
`~~删除~~` 仍是删除线（双写留给 strikethrough），代码块与数学内不解析。

粗体 / 斜体 / 删除线也统一表达为 `Styled`，**视觉由 config 的样式表决定**，
解析器不写死任何颜色、字号或字体。

代码围栏的 `lang` 会原样记进 `CodeBlock.language`；允许的语言见下文「诊断」。
`$` 后紧跟数字或空白不当作数学（`价格 $5 元`、`$ $` 都是普通文本）。

## 双语法：fence 与 `\begin`

CommonMark 的 fence 长度规则对 LLM 不友好：内部含 ` ``` ` 或需要嵌套同类结构时，fence 会提前终止。
所以 DFM 提供第二套语法，在交给 markdown-it 之前处理：

````markdown
```python
print("hi")
```

\begin{code:python}
print("hi")          <!-- 内部可以再出现 ``` -->
\end{code:python}

\begin{caption #fig:1 .wide}
图 1 系统架构
\end{caption}
````

| 规则 | 说明 |
|---|---|
| `\begin{code:lang}` / `\end{code:lang}` | 与 fence 等价的代码块，**内容原样保留**（内部不解析任何标记） |
| `\begin{名字 属性}` / `\end{名字}` | 命名块容器（`caption`/`equation`/`abstract`…），内容按 DFM 继续解析、可嵌套 |
| 表格单元格内 `[[border:all]]` / `[[border:top,bottom style=double size=1.5pt]]` | 逐单元格边框（标记不渲染文字） |
| 表格单元格内 `[[table-width:80%]]` / `[[col-widths:3,2,5]]` | 逐表总宽 / 列宽（标记不渲染文字） |
| `[[img:path ... wrap=square dist=0.3cm]]` | 浮动图片（文字环绕）：`wrap` 非空即浮动 |
| `[[img:path ... crop=10]]` / `crop=上,右,下,左` | 裁剪：原图每边裁掉的百分比（`a:srcRect`，1/1000 百分比） |
| `\\begin{tablegrid}` / `\\begin{tgrid}` 内 `\\row` / `\\cell` | 结构化表格（`tgrid` 短名）：单元格里可放列表/公式/图片/嵌套表（`colspan` / `rowspan` / `align`），嵌套表按单元格宽度（缇）缩放 |
| `[[style:名称]]` | 空段落：套用 `[styles.名称]` 的段落装饰（边框/底纹/段距），不渲染文字 |
| `[[include:相对路径]]` | 插入另一个 DFM 文件（按块拼接、可嵌套；相对路径按被包含文件解析） |
| `\begin{subfigures}` / `\begin{subfigure #fig:a}` | 子图容器；子图内图片 + 子题注，总图题仍用 figure caption |
| `\begin{note}` | 图注 / 表注：写在哪渲染在哪（紧跟图题 = 整图注；子图内 = 图元注；表后 = 表注） |
| 属性 | Pandoc 语法：`{.class #id key=value}` → `{"classes": ..., "id": ..., ...}` |
| 首尾名字 | 必须一致 → 否则 `E3002` |
| 独占一行 | `\begin` 必须独占一行；夹在段落中间报 `E4001` |
| 未闭合 | 缺 `\end` → `E3001` |
| 转义 | `\\begin` 是字面文本 |

**选择原则**：简单代码块用 fence；需要嵌套或内部含终止符时用 `\begin`。

## 冲突规则

1. 代码块（```lang … ```）内不解析任何标记。
2. 数学（`$...$`、`$$...$$`）内不解析 Markdown；LaTeX 原样保留（`\,`、`\frac` 不会被当转义吃掉）。
3. `[...]{...}` 的属性语法内不解析嵌套 `[...]`。
4. `\` 只转义后一个字符（`\*` → 字面 `*`）。

## 宽容解析 + 严格诊断

解析器把「解析」与「诊断」分成两层：

- **解析器永远宽容**：未闭合的标记退化为字面文本，不抛异常、不丢内容，
  所以 `docxc build` 任何时候都能产出结果。
- **`docxc check --strict` 负责报错**（普通 `check` 只报样式/图片这类语义错误）：

| 情况 | 输入示例 | 错误码 |
|---|---|---|
| 标记未闭合 | `[[img:a.png`、`[字]{.caption`、`$x^2 没闭合`、单独的 `$$`、未配对的 ` ``` ` | `E3001` |
| 代码围栏语言不在白名单 | ` ```rust ` → 允许；` ```cobol ` → 报错 | `E2001` |
| 代码围栏未配对（结构错误） | 只有一个 ` ``` ` | `E4001` |

语言白名单在 [`src/docxc/diagnostics.py`](../src/docxc/diagnostics.py) 的 `DEFAULT_LANGUAGES`
（python / markdown / bash / json / yaml / text 等 40 余个，含 `py`、`js` 这类别名；
空 info 一律允许）。扫描时跳过围栏、行内代码与块级公式内部的标记，
`\` 转义也不算未闭合。

静态类型等结构性错误（若将来引入）仍走 `E4001`。

| 输入（严格模式） | 结果 |
|---|---|
| `[[img:a.png` | `E3001:未闭合的标记: [[` @ 该行第 1 列 |
| `[[unknown]]` | 不是错误（合法标记 + 未知前缀会退化为字面文本） |
| `[文字]{.caption` | `E3001` |
| `价格是 $5 元` | 不是错误（`$` 后是数字） |
| `$$\nE = mc^2\n$$` | 不是错误（成对跨行） |

## 行号契约

每个块级节点的 `source_line` 是 **1 起的源文件行号**，指向该块在 DFM 中的起始行。
输入在解析前经过 `normalize_text`（去 BOM、统一 LF），所以行号与磁盘上的 LF 版本一致。

## 正文 include：`[[include:相对路径]]`

独立一行写标记，把另一个 DFM 文件按块插入当前位置：

```markdown
[[include:chapters/01.md]]
```

- 相对路径按**包含它的文件**所在目录解析，可嵌套；循环或超过 20 层报 `E5001`；
- 被包含文件按 DFM 独立解析：标题编号、目录、题注 / 引用编号跨文件连续；
- 文件里的图片相对路径会改写为相对**主输入文件目录**的路径，渲染与校验一致；
- 解析 / 内容错误带被包含文件与行号；`docxc check` 同样展开检查；
- `tablegrid` 表格单元格里也支持 include：单元格可放段落 / 标题 / 列表 / 公式 / 代码 /
  图片 / 嵌套表格 / `[[style:...]]`；分隔线（单独一行的 `______` / `---`）、分页、分节、
  目录、题注等块报 `E4001`（带文件:行），不再静默丢内容；
- 单元格里的填空线请写 `[______]{.样式}`（行内文本）或转义 `\______`；裸下划线会被
  Markdown 当作分隔线；
- `[[include:...]]` 必须独占一行；写在段落中间报 `E4001`。

