# 语义手册：每种排版元素 → 默认效果 → 怎么改

> **日常查字段先用 [cheatsheet.md](cheatsheet.md)（一页速查）**；本文是细节版：
> 讲默认值从哪来、覆盖层级、边界情况。配置完整语法见
> [config.md](config.md)，Word/OOXML 细节见 [word.md](word.md)，语法见 [dfm.md](dfm.md)。

## 0. 先理解三件事

1. **config 是唯一真源**：除「母版自带样式」外，引擎不写死视觉属性。
   例如 `[styles.strong]` 不声明，`**粗体**` 就**不会加粗**（内容照常输出）。
2. **默认值来自母版**（python-docx 自带模板），下文的数值是**实测的模板值**，
   不是引擎硬编码。改 config 会覆盖它们。
3. **「默认效果」一列写的是「不写任何 config」时的样子**；「字段」一列是
   config 里的**精确键名**，格式为 `[段名] 键`。

默认页面（未配 `[[sections]]` 时）：**Letter 21.59×27.94cm**，
页边距 上下 2.54cm / 左右 3.17cm。

> **输入编码**：DFM / config / 文献库统一按「UTF-8（含 BOM）优先，GB18030 兜底」
> 读取（best effort，兼容 Windows 记事本存的 GBK/GB2312）；其它编码报 `E5001`。
> 产物 `.docx` 始终是 UTF-8。

---

## 1. 文档级：`[document]`

| 字段 | 默认效果 | 说明 |
|---|---|---|
| `font.name` | 主题字体（西文 minorHAnsi / 中文 minorEastAsia） | 中文字体；只写它时西文也用它 |
| `font.latin` | 无（跟随 `font.name`） | **西文字体**（ascii/hAnsi/cs）；写它就只换西文，中文仍用 `font.name` |
| `font.size` | 11pt | 字号：`12pt` / `1.5em` / `16px`，或**中文字号**（`小四` / `三号`） |
| `font.east_asia` | 无 | 代码块里中文的回退字体（可选） |
| `line_spacing` | 1.15 倍（276/240） | 正文行距：数字 = **倍数**（`1.5`）；带 `pt`/`磅` = **固定磅值**（`"20pt"` → `w:lineRule="exact"`） |
| `heading_numbering` | **开**（decimal） | 标题编号：`false` 关闭；`decimal` / `chapter`（第一章）/ `chinese`（一、） |
| `caption_numbering` | `continuous` | 图/表编号：`chapter` = 按章编号（图 2-1） |
| `heading_indent` | 母版缩进（`left=720` + `hanging=360`） | 三种写法：`false` / 表 / 数字，见 §2 |
| `alignment` | 无（继承） | 段落对齐，会被 `[styles.*]` 覆盖，见 §3 |
| `space_before` / `space_after` | 无 | 段前/段后，见 §3 |
| `hr.style` / `hr.color` / `hr.size` | `single` / `auto` / `6`（0.75pt） | `---` 分隔线的线型/颜色/粗细 |
| `east_asia_lang` | `zh-CN` | 避头尾用哪套禁则表（`zh-TW` / `ja-JP` / `ko-KR`） |
| `kinsoku` / `overflow_punct` | 开 / 开 | 行首尾禁则、行尾标点溢出边界 |
| `compress_punctuation` | 开 | 标点压缩（优先挤回上一行） |
| `auto_space` | 开 | 中西文/中文与数字自动留白 |

> **避头尾**：引擎默认写 `docDefaults/eastAsia="zh-CN"` 并打开上述开关，
> 标点不会落到行首。实测：模板原样（`en-US` + `doNotCompress`）有 2 处行首标点，
> 改成 `zh-CN` 后 0 处——**语言标记才是决定性因素**，只写 `kinsoku` 不够。
> 细节与实测表见 [word.md](word.md) 的「避头尾」一节。

> `font.*` 是点号键，展开后是嵌套表。`[document] font.name = "宋体"` 与
> `[document.font] name = "宋体"` 等价。

> **中文字号（号数制）**：`font.size = "小四"` 会换算成 12pt（Word/WPS 同口径）。
> 常用换算：初号 42 / 小初 36 / 一号 26 / 小一 24 / 二号 22 / 小二 18 /
> 三号 16 / 小三 15 / 四号 14 / 小四 12 / 五号 10.5 / 小五 9 /
> 六号 7.5 / 小六 6.5 / 七号 5.5 / 八号 5（单位 pt）；写「小四号」也认。
> 严格印刷标准按毫米定义号数，与这套软件口径差异 <1%，文档排版可忽略。

## 2. 标题：`[styles.heading1]` … `[styles.heading9]`

不写 config 时的母版值：

| 样式 | 字号 | 加粗 | 颜色 | 段前 | 缩进 |
|---|---|---|---|---|---|
| `heading1` | 14pt | 是 | 黑色（继承正文） | 24pt | `left 720` + `hanging 360` |
| `heading2` | 13pt | 是 | 黑色 | 10pt | 同上 |
| `heading3` | 11pt（继承） | 是 | 黑色 | 10pt | 同上 |
| `heading4`–`heading9` | 11pt（继承） | 4 是 / 5–6 否 | 黑色 | 10pt | 同上 |

> **颜色默认黑色**：python-docx 默认母版的标题带主题蓝（`365F91` / `4F81BD`），
> 那套颜色不是排版要求（中文学位论文与正式报告的标题都是黑体/宋体加黑），
> 所以引擎会清掉标题样式里的颜色、让它继承正文颜色。需要彩色标题时显式写
> `[styles.headingN] font.color`。

可用字段：`font.name` / `font.latin` / `font.size` / `font.bold` / `font.italic` / `font.color` /
`font.underline` / `font.strike` / `alignment` / `space_before` / `space_after`。

> `font.size` 同样接受中文字号（`三号` / `小四` …），换算表见 §1。

- **编号**：`[document] heading_numbering = false` 关闭；缩进用 `heading_indent`。
- **不编号标题**：标题末尾写 `{-}` 或 `{.unnumbered}`（Pandoc 风格），该标题不参与编号、
  也不推进章号（摘要 / 致谢 / 附录这类前置或后置部分）：

  ```markdown
  # 摘要 {-}

  # 致谢 {.unnumbered}
  ```

  不编号标题仍按 `Heading N` 样式排版、仍进目录与导航窗格；按章题注 / 公式的章号
  不会把它算成一章（第一章仍是 `1`）。
- **每章另页起**：`[styles.heading1] page_break_before = true`（写 `w:pageBreakBefore`）；
  节首不会多出空白页，无需手写 `[[pagebreak]]`。需要从奇数页开始时见 `[[sections]]` 的 oddPage 分节。
- **编号格式预设**（`chapter` / `chinese` 为构建期烘焙文本，TOC 里同样显示）：

  ```toml
  [document]
  heading_numbering = "chapter"   # 第一章 / 1.1 / 1.1.1
  # heading_numbering = "chinese" # 一、 / （一） / 1. / （1）
  # heading_numbering = "decimal" # 1 / 1.1 / 1.1.1（默认，Word 多级编号）
  ```

  `chapter` 只影响一级标题的显示（第一章），二级/三级仍用阿拉伯章号（1.1 / 1.1.1）；
  `chinese` 的一级为「一、」、二级「（一）」、三级「1.」、四级「（1）」。
  切换后标题样式不再挂 Word 自动编号（避免「1 第一章」双重编号），
  改动后重建即可。
- `heading_indent` 的三种写法：

  ```toml
  heading_indent = false              # 全部取消缩进
  heading_indent = 0                  # 所有级别都不缩进
  [document.heading_indent]           # 分级别
  "1" = { left = 0, hanging = 0 }
  "2" = { left = 420, hanging = 0 }
  ```

- 标题只吃「对齐 + 段距」，**不会**继承正文的行距与首行缩进。
- 标题的 `font.*` 同时写进 **run** 和 `Heading N` **样式定义**（否则 Word 里
  「新敲一个标题」会回到母版默认值而不是 config 的值）。

## 3. 正文段落：`[styles.body]`、对齐与间距

正文段落默认：**主题字体 11pt、段后 10pt、1.15 倍行距、无首行缩进、左对齐**。

| 字段 | 默认效果 | 说明 |
|---|---|---|
| `font.*` | 继承 `[document]` | 写进 `Normal` 样式 |
| `line_spacing` | 继承 `[document]` | 段后/段前见下 |
| `first_line_chars` | 无（0） | 首行缩进，单位是**字符**：`200` = 2 字符 |
| `left_chars` | 无（0） | 段落左缩进，单位同 `first_line_chars`：`200` = 2 字符 |
| `alignment` | 无（继承） | `left` / `right` / `center` / `justify`(=both) |
| `space_before` / `space_after` | 无 | 见下 |
| `letter_spacing` | 无（0） | 字符间距：正数加宽、负数紧缩，如 `"0.5pt"` / `"-0.2pt"` |
| `char_scale` | 无（100%） | 字符缩放百分比（1–600，`95` = 95%） |
| `kerning` | 无 | 为字体调整字间距的最小磅值（`"12pt"`），`false` 关闭 |

对齐与段距的**层级**：`[document]` 兜底 → `[styles.body]` / `[styles.headingN]` /
`[styles.caption]` 覆盖。只设 `[document] alignment` 时标题也会跟着对齐。

段前/段后的单位：

| 写法 | 产出 | 说明 |
|---|---|---|
| `"6pt"` / `"12px"` / `"0.2cm"` / `6` | `w:before` / `w:after` | 1pt = 20 twips；裸数字按磅 |
| `"0.5 line"` / `"1行"` | `w:beforeLines` / `w:afterLines` | 百分之一行（0.5 行 = 50） |

写错单位会报 `E5001`（不再静默丢弃）。

**字符间距 / 缩放**：`letter_spacing` / `char_scale` / `kerning` 对正文、标题、题注、
图注与行内样式都生效（同时写进 run 与 Word 样式定义），见 [config.md](config.md)。

**逐段覆盖**：`[文字]{.样式名}` 的样式里可写 `alignment` / `first_line_chars` /
`left_chars` / `space_before` / `space_after`，作用于**所在段落**——封面署名这类需求就靠它：

```toml
[styles.signature]
first_line_chars = 0
alignment = "center"
```

```markdown
[学号：5120242907　姓名：官畅宇　班级：软件2406]{.signature}
```

### 段边框 / 底纹 / 分页约束（含 `[[style:名称]]`）

`[styles.*]` 还能写**段落装饰**（正文、标题、题注、图注、`[[style:名称]]` 通用）：

```toml
[styles.rule-thin]
border.bottom = { style = "single", size = "0.5pt", color = "000000" }

[styles.note]
border = "CCCCCC"              # 字符串 = 四边同色
shading.fill = "F2F2F2"        # 段落底纹
keep_next = true               # 与下一段同页
keep_together = true           # 段内不跨页
```

空段落（只有格式、没有文字）用 `[[style:名称]]`：

```markdown
[[style:rule-thin]]
```

封面「分类号：______」这类填写下划线就用它：段落底边框 + 留空。

- `[[style:...]]` 在 `tablegrid` 单元格里同样生效；单元格里单独一行的 `______` / `---`
  会被当成 Markdown 分隔线（`E4001`），填空线请写 `[______]{.样式}` 或转义 `\______`。

- `border` 逐边键 `top` / `left` / `bottom` / `right`，值可写 `style` / `size`（如 `"0.5pt"`）/ `color` / `space`；
- 线型：`single` / `double` / `dashed` / `dotted` / `none` / `thick` / `triple` / `wave`；
- 非法边名 / 线型 / 尺寸报 `E5001`；`[[style:...]]` 指向未声明的样式报 `E1003`；
- 不承诺「多段内容包一个框」：Word 会把连续同边框段落合并成框，缩进/段距/分页一改就断；需要框请用表格。
- 行内样式（`[文字]{.样式名}`）的 `border` / `shading` 是**字符级**（`w:rPr`）：
  只框住 `[文字]` 这部分，不拉满整行、也不会与相邻段合并；字符边框四周统一
  （逐边配置只取第一条），需要逐边差异请用 `[[style:...]]` 的段落边框。

## 4. 行内语义：`strong` / `em` / `strike` / `sup` / `sub` / 链接 / 代码

| 语法 | 语义名 | 不写 config 时 | 字段 |
|---|---|---|---|
| `**粗体**` | `strong` | **不加粗**（内容照常） | `[styles.strong] font.bold = true` |
| `*斜体*` | `em` | 不倾斜 | `[styles.em] font.italic = true` |
| `~~删除~~` | `strike` | 不删除线 | `[styles.strike] font.strike = true` |
| `^上标^` / `[字]{.sup}` | `sup` | 上标（语义固定） | 字号可配 `[styles.sup] font.size` |
| `~下标~` / `[字]{.sub}` | `sub` | 下标（语义固定） | 同上 |
| `[字]{.任意名}` | 该名字 | 无格式 | `[styles.任意名]` 任意字体键 |
| `` `code` `` | 行内代码 | Consolas + 底纹 `F2F2F2` | `[code_block] font.name` / `inline_background` |
| `[文字](url)` | 超链接 | 黑色（跟随正文）+ 无下划线 | `[styles.hyperlink]` 可改颜色/加下划线（支持 `font.color` / `underline`） |

超链接默认**黑色（跟随正文）+ 无下划线**（学位论文要求全文黑色文字）；电子版要
Word 惯例的蓝链：`[styles.hyperlink] font.color = "0563C1"`、`underline = "single"`。

> 关下划线请写字符串 `"none"`，不要写 `false`——样式层把 `false` 当删除继承键。

**改名映射**：`[inline] sup = "sup_caret"` 让 `^x^` 去找 `[styles.sup_caret]`。
映射目标必须声明，否则报 `E1003`（错误里会打出整条映射链）。

## 5. 列表

| 语法 | 默认效果 | 字段 |
|---|---|---|
| `- 项` | Word 内置 `List Bullet`（缩进按样式） | 无专用键；`[styles.*]` 不作用于内置列表样式 |
| `1. 项` | Word 内置 `List Number`，**每个列表独立从 1 开始** | 无 |

- 多级列表用缩进：`- 项` 下再缩进 2 空格 → 层级 +1（上层样式 `List Bullet 2/3`）。
- 有序列表的「独立计数」是渲染时给每个列表分配独立 `w:num` 实现的；
  嵌套有序列表同样各自从 1 开始。
- 列表段落的字体/缩进目前来自 Word 内置样式，**没有**逐级 config 键。

## 6. 代码块：`[code_block]` / `[code_block.<语言>]`

| 项 | 默认效果 | 字段 |
|---|---|---|
| 字体 | Consolas（中文回退走样式链） | `font.name` / `font.size` / `font.color` / `font.bold` 等 |
| 行距 | 固定 1.0 | 不可配 |
| 背景 | 无 | `background = "F5F5F5"` |
| 外框 | 无 | `border = "CCCCCC"` |
| 语言变体 | 按围栏语言名匹配 | `[code_block.python]` 覆盖 base |
| 行内代码底纹 | 默认 `F2F2F2` | `inline_background`（空串 = 不画） |

`[code_block]` 与 `[code_block.<lang>]` **深合并**（变体只覆盖同名字段）。

## 7. 表格：`[table]`

默认（不写 `[table]`）：**三线表** + 表头加粗 + 跨页重复表头 + 列宽均分正文宽度；
**表头与首行数据同页**（表头不孤行）。三线表线宽按学术规范：
**顶/底线 1.5pt（粗）、栏目线 0.5pt（细）**，两者必须有区分。

| 字段 | 默认 | 说明 |
|---|---|---|
| `style` | `three_line` | `three_line` / `grid` / `none` / `custom` |
| `header_repeat` | `true` | 跨页时表头重复 |
| `header_keep_with_body` | `true` | 表头与首行同页：表头段落 `keepNext` + 表头行 `cantSplit`。关掉会出现「表头单独留在页底」的排版缺陷 |
| `rows_keep_together` | `true` | 所有表格行 `cantSplit`，行内不跨页；`false` 允许长行拆到两页 |
| `col_widths` | 均分 | 相对比例 `[3, 2, 5]`、绝对宽度 `["3cm", "5cm"]`，或 `"auto"` 按内容估算；列表可混绝对宽度 + `"auto"` |
| `autofit` | `false` | `true` = 列宽交给 **Word autofit**；与 `col_widths` 互斥（同时写报 `E5001`） |
| `row_height` / `header_row_height` | 无 | 行高（如 `"0.8cm"` / `"20pt"`）；表头可单独设 |
| `row_height_rule` | `atLeast` | `atLeast` / `exact` / `auto` |
| `cell_vertical_align` | 无（Word 默认 top） | 单元格垂直对齐：`top` / `center` / `bottom` |
| `cell_margin` | 无（Word 默认：左右 0.19cm、上下 0） | 单元格内边距，四边统一，如 `"0.1cm"` |
| `cell_margin_top/bottom/left/right` | 无 | 逐边覆盖 `cell_margin`（单位必须写 cm/pt） |
| `line_style` | `single` | 线型：`single` / `double` / `dashed` / `dotted` / `none` |
| `outer_line_size` | `1.5pt` | 顶线/底线（粗线） |
| `header_line_size` | `0.5pt` | 栏目线（表头下，细线） |
| `aux_line_size` | 同栏目线 | 辅助线（`[[aux]]`，合计行上方） |
| `header_line` | `true` | `false` = **二线表**（只有顶线 + 底线） |
| `line_size` | 无 | **统一线宽**（旧行为）：设了它三线表三条线都用该值 |
| `line_color` | `auto`（黑） | 线色：`"000000"` / `"999999"` / `"auto"` |
| `edges` | 无 | **逐边**线型，仅 `style = "custom"` 时生效 |
| `row_lines` | `false` | 每行（除最后一行）底部加横线；`true` 或线型字符串 |
| `decimal_align` | 无 | 数值列（1 起列号，如 `[2, 4]`）：小数点/个位对齐；只处理纯数字，表头不参与 |
| `space_before` / `space_after` | 无 | 表格与上下文的间距（写到相邻段落） |
| `header_bold` | `true` | 表头加粗开关（`false` = 表头与正文同粗） |
| `[table.text]` | 无 | 单元格文字格式（见下）：`font.*` / `line_spacing` / `space_before` / `space_after` |

**Word autofit**：`autofit = true` 写 `tblLayout autofit` + `tblW auto`，列宽由查看器
按内容计算。优点是简单、贴近 Word 行为；缺点是 **Word/WPS/LibreOffice 结果可能不同**，
排版不可复现。需要确定性时用默认的构建期宽度（`col_widths` / `"auto"`）。

**自动列宽**：`col_widths = "auto"` 按单元格内容估算（CJK 记 2、ASCII 记 1），
短列自动变窄；也可 `["3cm", "auto"]` 固定第一列、其余按内容分剩余宽度。
这是**构建期**计算，结果确定，不依赖 Word/WPS 的 autofit 差异。

**单行行高**：在任意单元格写 `[[row-height:1.2cm]]`，只作用于该行；标记不渲染文字。
全局/表头仍用 `row_height` / `header_row_height`。

**逐单元格边框**：在单元格里写标记，给该格单独加边框（标记不渲染文字）：

```markdown
| 项目 | 数值 |
| --- | --- |
| [[border:all style=double size=1.5pt color=FF0000]] 重点 | 10 |
| 普通 | [[border:top,bottom]] 20 |
```

边名：`all` 或 `top,left,bottom,right` 组合；`style` 支持
`single/double/dashed/dotted/none`；`size` 如 `1.5pt`；`color` 6 位十六进制或 `auto`。
非法边名/线型/颜色/尺寸报 `E5001`。

表题写在表格**上方**且标 `kind=table` 时，题注段自动 `keepNext`，与表格同页；
表格行默认全部 `cantSplit`（行内不跨页，`rows_keep_together = false` 可关）。

**单元格文字与行距**（`[table.text]`）：表格单元格默认继承 `Normal`
（与正文段落是两条路径），需要更紧凑时显式配置：

```toml
[table.text]
line_spacing = 1.0        # 行距倍数（同 [styles.*] 的 line_spacing）
space_before = "0pt"      # 单元格段落段前
space_after = "0pt"       # 段后
font.size = "9pt"         # 字体类字段与 [styles.*] 相同：name/size/color/bold/italic
font.name = "黑体"
```

- 只写**显式配置**的键；不写就保持原样（继承 `Normal`）。字体字段与样式一致，
  支持 `font.name`（中文）+ `font.latin`（西文）分开设置。
  `font.size` 也接受中文字号（`五号` / `小五` …）。
- `header_bold` 是根级开关；`[table.text] font.bold` 显式写了则以它为准。
- 行距与样式一致：数字 = 倍数（`1.0` / `1.5`）；`"18pt"` / `"18磅"` = 固定磅值。

**辅助线**：合计 / 小计 / 统计处理结果行上方常需一条辅助线，在该行任一单元格写
`[[aux]]`（标记不渲染文字）：

```markdown
| 项目 | 金额 |
| --- | --- |
| A | 10 |
| [[aux]] 合计 | 10 |
```

**二线表**：横向阅读逻辑的表格更适合二线表（`header_line = false`），
强行套三线表反而破坏可读性。

**合并单元格**：在单元格开头写 `[[merge:列数]]`（横并）或 `[[merge:列数,行数]]`（横并 + 纵并）：

```markdown
| 项目 | 说明 [[merge:2]] | |
| --- | --- | --- |
| 合并 [[merge:1,2]] | B | C |
| | D | E |
```

- `[[merge:2]]` = 横跨 2 列；`[[merge:1,2]]` = 纵跨 2 行；`[[merge:2,2]]` = 2×2。
- 标记本身不渲染文字；横并时同一行后面要补占位格（`| |`）保证列数对齐。
- **纵并的续行要写占位格**（可以空着）：`| | D | E |` 里的第一个空单元格
  代表「被上面合并掉的那一列」。

**逐边线型**（`custom`）：

```toml
[table]
style = "custom"
line_size = "1pt"
line_color = "000000"
edges = { top = "single", bottom = "single", left = "none", right = "none", insideH = "single", insideV = "none" }
```

可用的边：`top` / `left` / `bottom` / `right` / `insideH` / `insideV`。
未写的边默认 `none`；写错边名报 `E5001`。

**行间横线**（模拟「每行一条分隔线」）：

```toml
[table]
style = "none"
row_lines = true          # 或 row_lines = "dashed"
```

**斜线表头**：在单元格里写 `[[diag:右上;左下]]`（**分隔符用 `;`**，
不能用 `|`——那是表格单元格分隔符）：

```markdown
| [[diag:年份;项目]] | 2024 | 2025 |
| --- | --- | --- |
| A | 1 | 2 |
```

效果：该单元格加一条左上→右下的斜线（`w:tcBorders/tl2br`，线宽/颜色同上），
「年份」右对齐、「项目」左对齐，分两段。

**表格与正文间距**：Word 表格没有「表格前/后间距」属性，所以：

| 配置 | 实际写到 | 效果 |
|---|---|---|
| `[table] space_before` | 表格**前**一段的段后距 | 表格与上文隔开 |
| `[table] space_after` | 表格**后**一段的段前距 | 表格与下文隔开 |

**逐表宽度 / 列宽**：`[table]` 的宽度配置是全局的；个别表要不一样时，
在该表任意单元格里写标记（标记不渲染文字，同名取第一个）：

```markdown
| [[table-width:80%]] 项目 | 金额 |
| --- | --- |
| A | 10 |

| [[col-widths:1,3]] 项目 | 金额 |
| --- | --- |
| B | 20 |
```

- `[[table-width:80%]]` / `[[table-width:12cm]]`：该表**总宽**（默认 = 正文宽度）；
- `[[col-widths:3,2,5]]` / `[[col-widths:3cm,auto]]`：该表**列宽**，语义同
  `[table] col_widths`（比例 / 绝对宽度 / `auto` 混写）；
- 写了宽度标记的表按**固定宽度**渲染：`[table] autofit = true` 对这些表不生效；
- 标记作用于整张表，普通 GFM 表与合并单元格表都支持。

**单元格里的块级内容**（列表 / 公式块 / 图片 / 代码）：GFM 表格的单元格只能有行内内容，
需要块级内容时用结构化表格环境 `\begin{tablegrid}`（短名 `\begin{tgrid}`；单元格内容按 DFM 解析）：

```markdown
\begin{tablegrid}
\row header
\cell align=center 项目
\cell 说明
\row
\cell
- 列表项 1
- 列表项 2
\cell
$$ x^2 $$
\end{tablegrid}
```

- `\row` 开始一行（**首行默认是表头**，`\row noheader` 关闭）；
- `\cell` 开始一个单元格，内容**一直延续到下一个 `\cell` / `\row`**——列表、公式块、
  代码块直接写，不用包任何标记；首行内容也可以跟在标记后面（`\cell 项目`）；
- 单元格属性：`colspan=2` / `rowspan=2` 合并、`align=center`（在表头行里读，决定整列对齐）；
- 行首要写字面量 `\cell` / `\row` 时写成 `\\cell` / `\\row` 转义；
- 表题仍用 `\begin{table #tab:1}` 写在表格上方；
- `tablegrid` / `tgrid` 单元格里可再放 `tablegrid` / `tgrid`（嵌套表格按单元格宽度缩放）；
- `colspan` / `rowspan` 合并区域不能重叠，重叠报 `E4001`；
  出现 `\row` / `\cell` 之外的块报 `E4001`。

**边界**：GFM 单元格只有行内内容（块级列表/公式块/图片不能进单元格）；
行高、厘米列宽、逐单元格边框、合并语法均已支持。

## 8. 图片：`[image]`

| 字段 | 默认 | 说明 |
|---|---|---|
| `width` | 按内嵌 DPI 换算 | `"4cm"` / `"120px"` / `"2in"` |
| `dpi` | `96` | 图片**没有**内嵌分辨率时的兜底 DPI（不覆盖图片自带 DPI） |
| `align` | 无（左对齐） | `left` / `center` / `right` |
| `space_before` / `space_after` | 无 | 图片段落的段前/段后 |
| `wrap` | 无（inline 独占一行） | `square` 四周型 / `top-bottom` 上下型 / `behind` 衬于文字下方 / `front` 浮于文字上方 |
| `dist` | `0.32cm` | 浮动图片四周留白（带单位） |
| `vpos` | `0` | 浮动图片相对所在段落的垂直偏移（可负，带单位） |
| `crop` | 无 | 裁剪：原图每边裁掉的百分比（见下） |

缺省宽度的算法：PNG 读 `pHYs`、JPEG 读 JFIF / Exif 的 DPI，按「像素数 ÷ DPI」
换算成物理尺寸（与 Word「插入图片」同口径；没有分辨率信息时用 `[image] dpi`）。
GIF / BMP / TIFF / SVG / WebP 不做这项换算，这些格式建议显式写 `width`。

单张图片可覆盖默认：`[[img:pics/a.png width=3cm align=center]]`。

图片后**紧跟图题**时：图片段落自动 `keepNext`（不会图题跑到下一页）、
图题段落 `keepLines`（图题不被拆开）。图题默认居中。

### 图片裁剪

```markdown
[[img:pics/scan.png width=6cm crop=10]]        # 四边各裁 10%
[[img:pics/scan.png width=6cm crop=0,8,0,8]]   # 上右下左：左右各裁 8%
```

- 单位是**原图对应边被裁掉的百分比**（0–100，可带 `%`），不是显示尺寸；
- 一个值 = 四边相同；四个值 = 上 / 右 / 下 / 左（与 CSS 简写一致）；
- 裁剪先于缩放：`width=` 指的是裁剪后显示出来的宽度；
- 与 `wrap=` 可同时使用（浮动图片同样裁剪）；
- `[image] crop` 可设全局默认，标记里的 `crop=` 优先；
- 相对两边之和必须小于 100%，否则报 `E5001`；
- 只改显示范围、**不重采样**：`word/media` 里仍是原图，文件体积不变。

### 浮动图片 / 文字环绕

```markdown
[[img:pics/a.png width=4cm wrap=square align=right dist=0.3cm vpos=0.5cm]]

正文会绕在图片左侧，直到图片下沿。
```

- `wrap=square` 四周型（文字绕排）、`top-bottom` 上下型（图片独占一段高度）、
  `behind` 衬于文字下方、`front` 浮于文字上方（后两种不绕排）；
- `align` 是浮动图片的水平位置（相对页边距 `left` / `center` / `right`）；
  `dist` 是四周留白，`vpos` 是相对所在段落的垂直偏移（都带单位）；
- 锚点是图片所在的段落（通常只有图片），后续段落自动绕排；
- `[image] wrap / dist / vpos` 可设全局默认，单张图片的标记属性优先；
- 非法值报 `E5001`；**紧密型 / 穿越型**的多边形环绕未实现，四边环绕用 `square`。

### 子图：`\\begin{subfigures}`

```markdown
\\begin{subfigures}
\\begin{subfigure #fig:a}
![左图](pics/a.png)

左图说明
\\end{subfigure}
\\begin{subfigure #fig:b}
![右图](pics/b.png)

右图说明
\\end{subfigure}
\\end{subfigures}

\\begin{caption #fig:1}
总图题
\\end{caption}
```

- 子图并排成**无边框表格**：上行图片居中，下行子题注 `（a）说明`、`（b）说明`；
- 子题注可以写在图片下一行（同一段），也可以空一行单独成段；
- 子编号 a/b/c… 按容器内顺序自动生成；**总图题仍由后面的 figure 题注负责**，
  编号/插图清单/REF 都复用现有机制；
- 引用：`图 [[ref:fig:a]]` → `图 1（a）`，按章模式 `图 2-1（a）`。
  子图引用是**构建期静态文本**（不写 REF 域）：因为书签包的是整段子题注，
  REF 域更新后会返回整段说明而不是编号；
- 宽度：默认 n 张平分正文宽的 90%；`[[img:... width=3cm]]` 或
  `[subfigure] width = "45%"` 可覆盖。

### 图注 / 表注：`\begin{note}`

```markdown
\begin{caption #fig:1}
系统架构

\begin{note}
注：数据来源本课题组实验。
\end{note}
\end{caption}
```

| 写法 | 效果 |
|---|---|
| 紧跟图题（或写在题注块内） | **整图注**：图下注释 / 来源注 |
| 写在 `\begin{subfigure}` 内 | **图元注**：渲染到该子图单元格的第三行，与子图一一对齐 |
| 写在表格后面 | **表注**：接在表格下方，仍吃 `[table] space_after` |

- 图注段落挂 `Caption Note` 样式（跟题注同字号、**左对齐**、无首行缩进），
  字号/颜色/段距由 `[styles.caption_note]` 覆盖（见 [config.md](config.md)）；
- 图题后紧跟图注时题注自动 `keepNext`、图注 `keepLines`，不会被分页拆开；
- 图注不进插图清单：清单只取题注第一段。
- 写在别处不会报错，只是**绑不到图表**；`docgen check --strict` 会提示 `E4002`（位置可疑），布局仍按位置渲染、不自动纠正。

## 9. 题注 / 交叉引用 / 目录 / 公式 / 脚注

| 语法 | 默认效果 | 相关字段 |
|---|---|---|
| `\begin{caption #fig:1}` | 题注段落（`Caption` 样式：跟正文同字体、**居中**）+ `SEQ 图` 域自动编号 | `[styles.caption] font.*` / `alignment` / `space_*` |
| `\begin{table #tab:1}` | 同上，前缀「表」 | 同上 |
| `\begin{equation #eq:1 number=1}` | 无框三列表格：左空 / 公式居中 / 右编号；默认只给手动编号，`[math] numbering` 可自动编号 | `number` / `[math] numbering` |
| `[[ref:fig:1]]` | `REF` 域，显示目标编号 | 无 |
| `[[toc]]` | `TOC` 域（Word 打开时填充）；级别由 `[toc] levels` 控制 | `[toc] levels` |
| `[[fn:文字]]` | 脚注，编号由 Word 自动生成；内容支持行内样式 / 代码 / 公式 / 引用 / **链接 / 图片**，嵌套脚注 / 尾注不支持 | `[styles.footnote] line_spacing`（倍数） |
| `[[en:文字]]` | **尾注**（文末/节末），编号由 Word 自动生成；`EndnoteText` 单倍行距 | `[styles.endnote] line_spacing`（倍数） |

- **编号格式/重启**：`[footnote] num_format = "lowerRoman"`、`restart = "eachPage"`（每页重新编号）
  或 `"eachSection"`（每节重新编号）；尾注用 `[endnote]` 同名键，见 `docs/config.md`。

- **目录级别**：`[toc] levels = 3`（或 `"2-4"`）控制 TOC 域只收录到第几级标题，
  默认 `1-9`；条目仍需 Word 更新域（`updateFields` 已开）。
- **目录条目样式**：Word 内置 `TOC 1..9` 由 Word 管理（实测更新目录时会重置为内置值），
  DocGen 不预置字体/段距；需要改样式请在 Word 里更新目录后手动调 `TOC 1..9`。
- **静态目录**（`[toc] mode = "static"`）：构建期生成条目（标题 + 点线制表位 +
  `PAGEREF` 页码域），目录立刻可见、点线/缩进稳定；`tab_leader` 可选
  `dot` / `hyphen` / `underscore` / `none`。静态目录需要构建期编号：
  `heading_numbering = "decimal"` 会自动改为构建期烘焙（正文与目录编号一致）。
- 域缓存值**已烘焙**：`SEQ` / `REF` 写的是真实编号，WPS/预览也能看到正确编号；
  `PAGE` / `TOC` 仍需查看器更新（分页相关）。
- **脚注内容**：`[[fn:见 **粗体** 与 `代码`]]` 会按行内规则渲染；`^2^` 上标、`[[ref:...]]`、行内公式、`[链接](url)`、`[[img:...]]` 都可用；
  链接/图片的关系项会复制到 `word/_rels/footnotes.xml.rels`；嵌套脚注/尾注报 `E5001`。
- **尾注**：`[[en:文字]]` 与脚注同一套机制（引用 run + `word/endnotes.xml` 部件），
  位置由 Word 的尾注设置决定（默认文末）；脚注与尾注各自独立编号。
- 题注编号按类型独立计数（图 1、图 2、表 1…）。
- **按章编号**：`[document] caption_numbering = "chapter"` 时，图/表编号变成
  「章号-序号」（图 2-1、表 2-1），以一级标题（Heading 1）分章；第一个一级标题之前
  的题注不加章号前缀（保持图 1、图 2）。与 `heading_numbering` 预设无关，
  章号按一级标题顺序计算。
- 按章模式下题注编号是**静态文本**（不再用 `SEQ` 域）：`SEQ` 只会给章内整数，
  更新域会把「2-1」改回「1」；书签仍包住编号，`[[ref:...]]` 的 `REF` 域取到的
- 按章模式下题注编号是**静态文本**（不再用 `SEQ` 域）：`SEQ` 只会给章内整数，
  更新域会把「2-1」改回「1」；书签仍包住编号，`[[ref:...]]` 的 `REF` 域取到的
  也是「2-1」。
- **题注分隔符**（`[caption]`）：标签与编号、编号与题名、子图标记与说明之间都可配：

  ```toml
  [caption]
  label_separator = " "      # 「图 1」；写空串就是「图1」
  title_separator = "  "     # 规范常要求空半角 2 格：「图 1  题名」
  subfigure_separator = ""   # 「（a）说明」；写全角空格可留空
  ```

  题注、插图清单/附表清单、子题注共用这套配置；值必须是字符串（可空串/全角空格），
  按章编号的静态编号同样生效；非字符串报 `E5001`。

### 文献引用（顺序编码制 / 著者-出版年制）

```markdown
正如文献所述[[cite:zhang2024]]，另见[[cite:wang2023,zhao2022]]。

[[bibliography]]
```

- `[[cite:key1,key2]]` → `[1]` / `[1,2]` / `[1-3]`（连续 3 个以上压成区间）；
  编号按**首次出现顺序**分配、构建期烘焙，不依赖 Word 的引文功能。
- **中文条目名**可用，但 TOML 的非 ASCII key 必须加引号：
  `["张三2024"]` + 正文 `[[cite:张三2024]]`；作者/标题等字段直接写中文即可。
- 文献库是独立 TOML 文件（`--refs` 或 `[bibliography] file`）：

  ```toml
  [zhang2024]
  type = "article"              # article/book/conference/thesis/standard/online
  author = ["张三", "李四"]      # 或字符串
  title = "中文排版中的行首禁则研究"
  journal = "排版学报"
  year = "2024"
  volume = "12"
  issue = "3"
  pages = "45-52"
  ```

- `[[bibliography]]` 指定参考文献表位置；**不写则自动追加到文末**。
  标题默认「参考文献」（可用 `[bibliography] title` 改），借 `Heading 1` 样式但取消编号。

参考文献表相关的 `[bibliography]` 设置：

| 字段 | 默认 | 说明 |
|---|---|---|
| `entry_number` | `true` | 条目带 `[n]` 前缀（顺序编码制）；`false` 关闭 |
| `hanging_chars` | `0` | 条目**悬挂缩进**（字符数），如 `2` = 2 字符 |
| `citation_superscript` | `false` | 正文 `[[cite:...]]` 显示为**上标** |
| `citation_bracket` | `square` | 编号括号：`square` `[1]` / `round` `(1)` / `none` `1`（区间压缩不变） |
| `author_truncate` | `0` | `>0` 时作者超过 N 名截断；`3` = GB/T 常用「前 3 名」 |
| `et_al` | 自动 | 截断后缀；不写时中文用「等」、西文用「et al.」 |
| `western_initials` | `false` | `true` = 西文作者转「姓前名后 + 名缩写」；中文姓名不动 |

- **作者截断**只对 `author = ["a", "b", …]` 数组生效（字符串作者无法安全拆分）；
  3 名以内不截断，4 名以上列前 N 名 + 后缀。
- **外文姓名**：`western_initials = true` 时 `John A. Hewitt` / `Hewitt, John A.` /
  `Hewitt J A` 都输出 `HEWITT J A`；与 `author_truncate` 可叠加（先缩写再截断）。
  拼音姓名请写成 `Li, Ming`，`Li Ming` 会被当成「名 Li、姓 Ming」。
- 悬挂缩进的数值按正文字号换算（2 字符 × 正文字号），WPS/旧版 Word 也能正确显示。
- 条目按 GB/T 7714 顺序编码制格式化：`[J]` 期刊、`[M]` 专著、`[C]` 会议、
  `[D]` 学位论文、`[S]` 标准、`[EB/OL]` 电子资源；支持 `doi` 字段。
- 错误：引用不存在的 key → `E5004`；有 `[[cite:]]` 却没给文献库 → `E5001`；
  `[[cite:]]` 为空或 `[[bibliography]]` 重复 → `E4001`。
- 同作者同年多篇自动生成 `2024a` / `2024b`，正文与文献表一致；
- **著者-出版年制**：`[bibliography] citation_style = "author-year"`，正文变
  `(张三, 2024)` / `(张三 & 李四, 2024)` / `(张三等, 2024)`，文献表去编号并按作者+年份排序。
  条目用 APA 子集：`张三, 李四. (2024). 标题. 期刊, 12(3), 45-52.`；
  不做 BibTeX / CSL 完整引擎，也不生成 Word 原生 `CITATION` 域。

### 插图清单 / 附表清单

```markdown
[[list:figures]]

[[list:tables]]
```

- 条目由题注自动生成：图/表编号 + 题注文字 + **PAGEREF 页码域**；
  条目样式可用 `[list] entry_style = "样式名"` 单独指定（字体/对齐/缩进/段距）；
  标题默认「插图清单」/「附表清单」，可配：

  ```toml
  [list]
  figures = "插图清单"
  tables = "附表清单"
  heading_level = 1      # 标题用哪一级 Heading（1–9）
  ```

- 页码是 `PAGEREF` 域，依赖查看器更新（Word 打开时 `updateFields` 会算；
  不更新域的预览显示占位 1）——与目录/页码同一类限制。
- 清单位置任意：渲染时按全文题注顺序生成，放在正文前也可以。

## 10. 公式：`[math]`

> OMML 不可用（没有 Word / MML2OMML.XSL）时，`[math] fallback = "image"` 会改用
> matplotlib mathtext 把公式渲染成 PNG 插入，保证在任意查看器里可见（代价：公式不可编辑）。

> 多行公式可用 `aligned` / `align` / `gathered`（写在 `$$...$$` 里）：
> 构建时转成 `array` 两列/一列矩阵，`&` 不会出现在正文；这是**近似对齐**
> （列边界对齐，不是 TeX 的等号严格对齐），见 LIMITATIONS B20。

| 字段 | 默认 | 说明 |
|---|---|---|
| `engine` | `auto` | `auto` / `xsl` / `plain` |
| `on_fail` | `plain` | 转换失败时降级为 LaTeX 文本；`error` 则报 `E5002` |
| `xsl` | 自动查找 | `MML2OMML.XSL` 路径；也可用环境变量 `DOCGEN_MML2OMML` |
| `numbering` | `none` | 公式编号：`none`（只用 `number=` 手写）/ `auto`（1、2、3…）/ `chapter`（按一级标题分章，2-1） |
| `number_display_math` | `false` | 让独立 `$$…$$` 也参与同一编号序列；需同时设 `numbering = auto/chapter` |

行内公式 `$x^2$` 与块级 `$$…$$` 都转 OMML（Word 里可编辑）。
没有 XSL（如 Linux CI）时降级为文本，不中断构建。

- 自动编号只作用于 **`\begin{equation}` 命名块**（普通 `$$…$$` 仍不编号）；
  `number=` 手写值优先，并把自动计数同步到该值（`number=7` 后下一项为 8）。
- 带 `#id` 的公式可用 `[[ref:eq:id]]` 引用；编号在构建期烘焙，更新域后仍正确。
- 独立 `$$…$$` 默认**不编号**（推导中间式通常不需要）；`number_display_math = true`
  时与 `\begin{equation}` 共用同一序列。`$$…$$` 没有标签，不能 `[[ref:...]]`——
  需要引用就写成带 `#id` 的 `\begin{equation}`。
- `chapter` 模式下第一个一级标题之前的公式按连续编号（1、2…），不出现 0-1。

## 11. 分节 / 页码 / 页眉页脚 / 封面：`[[sections]]`

不写 `[[sections]]`：单节，页面/页边距取母版（Letter、2.54/3.17cm），无页眉页脚、无页码。

写了之后，每条配置描述一节（**第一条作用于现有节，其余靠 `[[sectionbreak]]` 新建**）：

| 字段 | 默认 | 说明 |
|---|---|---|
| `page.size` | `A4` | `A4` / `A3` / `A5` / **B5** / `Letter` / `Legal` |
| `page.width` / `page.height` | — | 自定义尺寸（cm），覆盖 size |
| `page.margin.top/bottom/left/right` | 母版 | 单位 cm |
| `page.orientation` | `portrait` | `portrait` / `landscape`（横向；自动交换 size 宽高） |
| `page.gutter` | `0` | 装订线，单位 cm（写到 `w:pgMar/@w:gutter`） |
| `page.columns` | `1` | 栏数：`2`，或 `{ count = 2, space = "0.63cm", separator = true }`；每节独立 |
| `numbering.format` | 无 | `decimal` / `upperRoman` / `lowerRoman` / `upperLetter` / `lowerLetter` |
| `numbering.start` | 无 | 重启页码（1 起） |
| `header.text` / `footer.text` | 无 | 页眉/页脚文字；`{page}`/`PAGE` → 页码，`{pages}`/`NUMPAGES` → 总页数，`{chapter}`/`STYLEREF` → 章标题 |
| `header.alignment` / `footer.alignment` | `center` | `left` / `center` / `right` |
| `header.font.*` / `footer.font.*` | 无 | 字体：`name`（中文）/ `latin`（西文）/ `size`（支持中文字号）/ `color` / `bold` / `italic` |
| `header.line` | 无 | 页眉底部线：`single` / `double`（粗上细下）/ `thickThinSmallGap` / `thinThickSmallGap` / `dotted` / `dashed` / `none` |
| `header.line_size` / `line_color` | `1pt` / `000000` | 线宽（`pt`）/ 线色 |
| `header.distance` / `footer.distance` | 母版 | 页眉/页脚距边界（cm） |
| `header.odd` / `header.even` / `header.first` | 无 | 奇数页 / 偶数页 / 首页专用页眉（可写 `text`、`font.*`、`line` 等；`footer` 同理） |
| `cover` | `false` | `true` = 该节页面垂直居中（不是"生成封面内容"） |
| `start` | `newPage` | 该节如何开始：`newPage` / `oddPage`（奇数页）/ `evenPage` / `continuous` |

**每章从奇数页开始**：每条 `[[sections]]` 描述一节，第 2 节起用 `start = "oddPage"`；
正文里每个 `[[sectionbreak]]` 切到下一节的配置（章数多时逐节重复这条即可）：

```toml
[[sections]]
page.size = "A4"

[[sections]]
start = "oddPage"      # 需要时 Word 自动补一页空白，保证下一章在奇数页
```

```markdown
# 第一章
……
[[sectionbreak]]

# 第二章
……
```

> 只要求「每章另页起」而不管奇偶时，用 `[styles.heading1] page_break_before = true`（更简单）。

**页眉章标题 + 页脚「第 X 页 共 Y 页」**（学位论文常用）：

```toml
[[sections]]
header.text = "{chapter}"              # STYLEREF 1：当前页第一个一级标题
header.line = "single"
footer.text = "第 {page} 页 共 {pages} 页"
```

- `{chapter}` / `STYLEREF` → `STYLEREF 1 \* MERGEFORMAT` 域，Word 打开/打印时更新；
- 页码/总页数是 `PAGE` / `NUMPAGES` 域，缓存值为构建期的 1，打开时由 Word 重算；
- 奇偶页不同：`header.odd.text = "{chapter}"`、`header.even.text = "XX大学硕士学位论文"`；

### 封面：`\begin{cover}`

封面 / 声明页把内容写进 `\begin{cover}` 块——**单独成页**，默认**页面垂直居中**：

```markdown
\begin{cover}
[XX大学硕士学位论文]{.cover_title}

[题目：……]{.cover_line}

[作者：张三　　导师：李四]{.cover_line}

[2026 年 6 月]{.cover_line}
\end{cover}

# 第一章

正文……
```

```toml
[styles.cover_title]
font.size = "二号"
font.bold = true
alignment = "center"
space_after = "2cm"

[styles.cover_line]
font.size = "小三"
alignment = "center"
```

```toml
[cover]
valign = "center"        # 全局默认：页面垂直居中
page.size = "A4"         # 封面节纸张（默认沿用正文末节）
page.margin = "2.5cm"    # 四周页边距（也可 margin_top 等单独写）
```

两块封面（封面 + 声明页）可各自设纸张/边距/对齐：

```markdown
\begin{cover page=B5 margin=3cm}
封面……
\end{cover}

\begin{cover valign=top}
[独创性声明]{.cover_title}
……
\end{cover}
```

- 封面内容按普通 DFM 渲染（标题 / 段落 / 列表 / 行内样式都可），默认从垂直居中开始排；
- 日期 / 学校 / 版本等可变信息用构建期变量 `[[var:date]]`（见 `[vars]`）；
  封面样式行里也可直接嵌：`[日期：[[var:date]]]{.cover_line}`，
  避免每次手改封面：`docgen build --var date=2026年6月`；
- **逐块设置**：每块独立成节，块级属性覆盖 `[cover]`：`valign=center|top`、
  `page=A4|B5|…`、`margin=3cm`、`margin_top=…`、`orientation=landscape`；
- 封面填写下划线（分类号 / 作者等）用段落底边框：`[styles.cover_line] border.bottom` +
  `[[style:cover_line]]`（见 §3「段边框 / 底纹」）；
- 只克隆页面几何（纸张 / 页边距 / 分栏），**不复制正文页眉页脚**；
- 与 `[[sections]]` 二选一：需要每节不同页码 / 页眉时用 `[[sections]]`
  （`cover = true` 只是让该节垂直居中），两者同时用会多出一节。

分节后每节可独立设栏数——前置单栏、正文双栏：

```toml
[[sections]]
page.columns = 1          # 封面/摘要单栏

[[sections]]
page.columns = { count = 2, space = "0.63cm", separator = false }  # 正文双栏
```

正文里用 `[[sectionbreak]]` 切到下一节；不写标记时内容全部落在最后一节
（旧行为，前面各节是空页）。详见 [word.md](word.md) 的「分节」一节。

**奇偶页不同 + 粗细双线**（学位论文常见）：

```toml
[[sections]]
header.odd.text = "第一章 论文题目"
header.even.text = "XX大学硕士学位论文"
header.line = "double"           # 粗线在上、细线在下
header.line_size = "1.5pt"
header.font.name = "宋体"
header.font.size = "小五"
header.distance = 1.5            # cm
footer.text = "第 PAGE 页"
footer.odd.alignment = "right"   # 奇数页页码靠右
footer.even.text = "第 PAGE 页"
footer.even.alignment = "left"   # 偶数页靠左 → 外侧
footer.font.size = "小五"
footer.distance = 1.0
```

- 奇偶页可分别设 `alignment`：奇数页用 `header.odd.alignment` / `footer.odd.alignment`，
  偶数页用 `header.even.alignment` / `footer.even.alignment`；没写回退到 `header.alignment`
  / `footer.alignment`（默认 `center`）。页码放外侧就是「奇右偶左」；
- 配了 `header.even` / `footer.even` 会自动打开文档级 `evenAndOddHeaders`；
- 配了 `header.first` / `footer.first` 会自动设置该节 `titlePg`（首页不同）；
- 页眉页脚**每节独立**（不继承上一节），没配文字时仍会写空段落防止串页眉。

## 12. 输出与日志：`[output]`

| 字段 | 默认 | 说明 |
|---|---|---|
| `level` | `warn` | 终端阈值：`log` / `warn` / `err` / `none` |
| `logfile` | 无 | 日志文件路径（相对路径按当前工作目录） |
| `logfile_level` | `log` | 文件阈值，独立于终端 |

命令行 `-q` / `-v` / `--logfile` 覆盖它们；`level = "none"` 只静默打印，**退出码照常**。

## 12.5 PDF 输出：`[pdf]`

docx 是唯一真源；PDF 是**后处理**（先出 docx，再交给外部引擎转）。默认不转。

```toml
[pdf]
enabled = true          # build 时自动转（默认 false）
engine = "auto"         # auto / word / libreoffice
timeout = 120           # 秒
font_check = "warn"     # off / warn / error：生成后用 pdffonts 检查未嵌入字体
```

- **字体嵌入检查**：`font_check = "warn"`（默认）在转换后扫描 PDF，未嵌入字体时打印 warn；
  `"error"` 报 `E5005`，`"off"` 跳过；没有 `pdffonts` 时静默跳过。

命令行（优先级最高）：

```bash
docgen build in.md -c c.toml -o out.docx --pdf             # 生成 out.pdf
docgen build in.md -c c.toml -o out.docx --pdf --pdf-engine word
docgen build in.md -c c.toml -o out.docx --no-pdf          # 覆盖 enabled=true
```

| 引擎 | 依赖 | 特点 |
|---|---|---|
| `word` | Windows + 已装 Microsoft Word | **保真最高**：分页/字体/域按 Word 计算；`ExportAsFixedFormat` |
| `libreoffice` | `soffice`（PATH 或 `DOCGEN_SOFFICE`） | 跨平台；渲染细节与 Word 有差异（**会忽略右页边距**） |
| `auto` | 自动挑 | 优先 `word`，其次 `libreoffice` |

要点：

- PDF 失败**不会删掉已生成的 docx**；报 `E5005`，退出码 **3**（环境错误）。
- LibreOffice 转换用独立 `UserInstallation` 临时配置目录，不会和正在运行的
  LibreOffice 抢锁。
- 版式验收以 Word 为准：LibreOffice 的 PDF 只适合看内容，不适合当分页依据。
- Windows 上 Word 引擎通过 PowerShell COM 调用，**不需要** pywin32；
  PowerShell 5.1 与 7 都支持。

## 13. 错误码

| 码 | 含义 |
|---|---|
| `E1001` | 循环继承（`based_on` 成环） |
| `E1002` | 继承深度超限 |
| `E1003` | 引用不存在的样式 / `[inline]` 映射目标缺失 |
| `E2001` | 未知语言（代码块语言变体） |
| `E2010` | `keywords` 值非法 |
| `E3001` | 标记未闭合（含 `\begin` 未闭合） |
| `E3002` | `\begin` 与 `\end` 名字不一致 |
| `E4001` | 语法错误（含标签重复） |
| `E4002` | 图注 / 表注位置可疑（不在图题 / 子图内，也不紧跟图题或表格） |
| `E5001` | config / 母版缺失或版本不符（含非法键值） |
| `E5002` | 数学转换失败 |
| `E5003` | 分节配置错误 |
| `E5004` | 编号 / 交叉引用目标不存在 |
| `E5005` | PDF 转换失败（无可用引擎 / 外部工具报错 / 超时） |
| `E5006` | Word 自动化失败（刷新域缓存值：无 Word / 报错 / 超时） |

`docgen check --strict` 会把 `E3001` / `E2001` / `E4001` 一并报出。

---

## 14. 常见任务配方

**新建项目脚手架**

```bash
docgen init demo                    # 最小示例：config.toml + content.md
docgen init report --preset report  # 课程报告骨架
docgen init paper  --preset paper   # 期刊/会议短文骨架
docgen init thesis --preset thesis  # 学位论文骨架：封面 + 摘要 + 目录 + 绪论
docgen init eng --preset thesis-engineering  # 理工科：分类号/UDC/装订线/页码外侧
docgen init hum --preset thesis-humanities   # 文科：单页眉/居中页码
```

- 默认拒绝覆盖已有文件，确需重写加 `--force`；
- 预置内容可直接 `docgen check` / `docgen build`；
- 论文预设含 `[vars] date`、`[blind] names`、封面样式，可继续改。

**块名别名**

```toml
[aliases]
box = "cover"
grid2 = "tablegrid"
```

- `\begin{box}` / `\end{box}` 等同 `cover`，适合项目自定义短名；
- 只映射块名，不影响行内样式；include 文件也继承；
- 别名与内置名冲突时以别名映射为准，建议避免覆盖内置名。

**多文件合并（按参数顺序拼成一篇）**

```bash
docgen build 01-cover.md 02-abstract.md 03-chapter1.md -c config.toml -o thesis.docx
```

- 每个文件按自身 DFM 独立解析，块按参数顺序拼接（标题编号 / 目录 / 引用跨文件连续）；
- 图片 / 文献的相对路径统一按**第一个文件所在目录**解析（建议各部分放同一目录）；
- 解析错误带原文件名与行号；单文件用法不变。
- 需要把片段插到正文某个位置、或多处复用时，用 `[[include:相对路径]]`（见下）。

**写作时自动重建（`--watch`）**

```bash
docgen build thesis.md -c config.toml -o thesis.docx --watch
```

- 先构建一次，之后按 mtime 轮询（`--watch-interval`，缺省 0.5s），有变化即重建；
- 监视集：输入文件、config、文献库（`--refs` / `[bibliography] file`）、本次构建解析到的 include、
  正文引用的本地图片（改图直接触发重建；还不存在的图片创建时也触发）；
- 内容错误不退出，改完保存即重建；输出 docx 被 Word 占用时按 0.5s → 10s 退避重试，
  关掉 Word 后自动恢复并提示一次；
- `Ctrl+C` 退出（退出码 `130`）。

**修正常见的路径问题（`check --fix`）**

```bash
docgen check thesis.md -c config.toml --fix
```

只改「修正后仍指向同一个已存在文件」的路径，渲染结果不变：

| 修正 | 例 |
|---|---|
| 分隔符 `\` → `/` | `[[img:pics\a.png]]` → `[[img:pics/a.png]]` |
| 冗余前缀 / 重复分隔符 | `./pics/a.png`、`pics//a.png` → `pics/a.png` |
| 大小写按磁盘实际名字 | `Pics/Photo.PNG` → `pics/photo.png` |

- 同时修正 include 目标文件：每个文件按**自己所在目录**解析；主文件先修（让 include 路径先合法），再逐个修目标；
- **不修**正文、题注、标题编号、样式名、引用标签、未知语言、未闭合标记——这些要人判断；
- 找不到文件的路径不动（不替你猜位置）；
- `--fix` 与 `--json` 互斥；修完继续正常校验，仍有问题退出码 `1`；
- 写回保留 BOM 与原换行风格（LF / CRLF / 混合、末尾有无换行都不动），编码统一为 UTF-8（与内部约定一致）。

**让不更新域的查看器显示页码（`--bake-fields`）**

```bash
docgen build thesis.md -c config.toml -o thesis.docx --bake-fields
```

- Word 打开时会按 `updateFields` 自己更新目录与页码；WPS 预览、Office 预览、网页版
  等**不更新域**，只认域里缓存的数字——默认显示占位值（页码 1）。
- 这个开关在渲染后用 Word 打开一次：重新分页 → 更新正文域 → 更新目录 → 更新页眉页脚，
  保存回 docx；之后任何查看器都能看到真实页码，Word 打开仍会再算一遍，结果一致。
- 需要 Windows + Microsoft Word；没有 Word 报 `E5006`（退出码 3），docx 保留。
- 会启动 Word，比普通构建慢；`--watch` 每次重建都会跑一遍。
- 与 `--pdf` 可组合：先烘焙再转 PDF。

**盲审版（封面 / 声明页 / 致谢 / 成果列表）**

完整可构建示例：`examples/blind-package/`（`thesis.md` + `config.toml`）。
要点：**题目、学科专业保留；作者/导师/签名/致谢在正常版保留、盲审版删除；成果列表里的姓名替换。**

封面与声明页（`if-public` 包住身份行，盲审版整行消失）：

```markdown
\begin{cover}
[示例大学硕士学位论文]{.cover_title}

[题目：面向××的××研究]{.cover_line}

[学科专业：计算机科学与技术]{.cover_line}

\begin{if-public}
[作者：张三　　导师：李四]{.cover_line}
\end{if-public}

[2026 年 6 月]{.cover_line}
\end{cover}

\begin{cover valign=top}
[独创性声明]{.cover_title}

本人郑重声明：……

\begin{if-public}
[作者签名：______　　日期：______]{.signature}
\end{if-public}

\begin{if-blind}
（盲审版不附签名信息）
\end{if-blind}
\end{cover}
```

致谢与成果列表：

```markdown
\begin{if-public}
# 致谢

感谢导师李四。
\end{if-public}

# 攻读学位期间成果

1. 张三. 一种方法. 2026.
```

```toml
[blind]
placeholder = "***"
names = ["张三", "李四"]   # 兜底：成果列表/页眉等漏标处
```

```bash
docgen build thesis.md -c config.toml -o 正常版.docx
docgen build thesis.md -c config.toml -o 盲审版.docx --blind
```

- `[[anon:...]]` 换成 `[blind] placeholder`（默认 `***`）；
- `[blind] names = ["张三", "李四"]`：盲审版全文替换这些人名（覆盖漏标处）；
  **只替换名单内的姓名**——致谢里的老师/同学/合作者不在名单里就会保留，
  务必列全，或逐处写 `[[anon:姓名]]`；
- `if-public` 块（作者行/签名/致谢）在盲审版删除，`if-blind` 块只在盲审版出现；
- 默认设置写 `[blind] enabled = true`；条件内容在编号/目录之前处理；
- 交稿前检查：封面无姓名/导师/学号，页眉页脚无姓名，致谢已删，成果列表姓名已替换。

**正文 include（片段插入 / 复用）**

```markdown
[[include:chapters/01.md]]
```

- 相对路径按被包含文件所在目录解析，可嵌套；循环 / 超过 20 层报 `E5001`；
- 与 CLI 多输入可组合：`docgen build main.md` 里再 include 章节片段；
- `tablegrid` 单元格内也可 include（仅段落/标题/列表/公式/代码/图片）。

**把标题改成黑体、正文改宋体 12pt**

```toml
[document]
font.name = "宋体"
font.size = "12pt"

[styles.heading1]
font.name = "黑体"
font.size = "18pt"
```

**中文宋体 + 西文 Times New Roman，行距固定 20 磅**

```toml
[document]
font.name = "宋体"          # 中文
font.latin = "Times New Roman"  # 西文
line_spacing = "20pt"       # 固定值（不写 pt 则是倍数）
```

**正文首行缩进 2 字符，但署名行不缩进**

```toml
[styles.body]
first_line_chars = 200

[styles.signature]
first_line_chars = 0
alignment = "center"
```
```markdown
[学号：… 姓名：…]{.signature}
```

**表格用 1pt 黑框、行间横线**

```toml
[table]
style = "custom"
line_size = "1pt"
line_color = "000000"
row_lines = true
edges = { top = "single", bottom = "single", left = "single", right = "single", insideV = "none" }
```

**给表格加斜线表头**

```markdown
| [[diag:年份;项目]] | 2024 | 2025 |
| --- | --- | --- |
| A | 1 | 2 |
```

**图题与图片一起换页、题注红色**

```toml
[styles.caption]
font.color = "404040"
```
（图题自动与图片同页；颜色/字号由 `[styles.caption]` 控制）

**封面单独一页、罗马页码**

```toml
[[sections]]
page.size = "A4"
numbering.format = "upperRoman"
cover = true

[[sections]]
page.size = "A4"
numbering.format = "decimal"
numbering.start = 1
footer.text = "第 PAGE 页"
```
```markdown
# 报告标题

[[sectionbreak]]

# 一、正文
```

> 只需要「封面单独一页 + 正文」时，用 `\begin{cover}` 更省配置（不必写 `[[sections]]`）；
> 需要封面罗马页码、正文阿拉伯页码时再用上面的分节写法。

**段前留一行、段后 6pt**

```toml
[styles.body]
space_before = "1 line"
space_after = "6pt"
```
**统计字数与图表数量**

```bash
docgen stats content.md -c config.toml          # 人读：汉字 / 西文词 / 字符
docgen stats content.md -c config.toml --json   # 机器读
```

- 统计发生在 include 展开与变量替换之后；`--blind` 先按盲审规则过滤再统计；
- 汉字按 CJK 表意文字计，西文按字母/数字串计（`CSI`、`2024` 各算一个词）；
- 字符（不含空白）含标点与行内代码，**不含**代码块与公式源码；
- 图表与注记按 IR 节点计：块级图 / 行内图、表（含嵌套表）、块级 / 行内公式、
  脚注、尾注、文献引用处数与 key 数。

---

## 15. 排查：特性「写了没生效」

先定点，再改配置。`examples/features/` 是**一行一个特性**的矩阵示例，
每行都带一个肉眼可辨、机器可断言的信号值；对应断言在
`tests/integration/test_feature_matrix.py`。

```bash
docgen check examples/features/content.md -c examples/features/config.toml --strict
docgen build examples/features/content.md -c examples/features/config.toml -o features.docx
```

产物里哪一项不对，就定位到哪一层：

- **格式没变** → `docgen dump-styles -c config.toml` 看实际读到的键值
  （扁平键不生效，见 LIMITATIONS A5）；
- **结构不对** → `docgen dump-ir content.md` 看解析结果（标记是否被识别成对应节点）；
- **都没问题** → 换 Word 打开：LibreOffice 预览会忽略右页边距（LIMITATIONS C1）。
