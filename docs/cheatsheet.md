# DocGen 速查表

> 一页速查：**写什么 → 用哪个字段**。细节（默认值来源、OOXML 原理、限制）见
> [manual.md](manual.md)；完整语法见 [config.md](config.md) / [dfm.md](dfm.md)。

## 1. 最常用 config（直接抄）

```toml
config_version = "0.1"

# ── 文档默认 ─────────────────────────────
[document]
font.name = "宋体"
font.size = "12pt"
line_spacing = 1.5            # 数字=倍数；"20pt"=固定磅值
heading_numbering = true      # 标题编号；或 "chapter"（第一章）/ "chinese"（一、）

# ── 标题 ────────────────────────────────
[styles.heading1]
font.name = "黑体"
font.size = "18pt"
font.bold = true
font.color = "000000"

# ── 正文 ────────────────────────────────
[styles.body]
first_line_chars = 200        # 首行缩进 2 字符
left_chars = 0                # 左缩进（200 = 2 字符）
alignment = "justify"         # left / right / center / justify
space_before = "0"
space_after = "6pt"

# ── 行内语义（不声明就不生效！）──────────
[styles.strong]
font.bold = true
[styles.em]
font.italic = true

# ── 代码块 ──────────────────────────────
[code_block]
background = "F5F5F5"
border = "CCCCCC"

# ── 表格 ────────────────────────────────
[table]
style = "three_line"          # three_line / grid / none / custom
header_repeat = true
col_widths = [3, 2, 5]        # 相对比例

# ── 图片 ────────────────────────────────
[image]
width = "6cm"
align = "center"

# ── 输出与日志 ───────────────────────────
[output]
level = "warn"                # log / warn / err / none
logfile = ""
```

## 2. 字段总表

### `[document]`
| 字段 | 默认 | 例 |
|---|---|---|
| `font.name` / `font.latin` / `font.size` | 主题字体 / 无 / 11pt | `"宋体"` + 西文 `font.latin = "Times New Roman"`；字号写 `"小四"` 或 `"12pt"` |
| `line_spacing` | 1.15（倍数） | `1.5`（倍数）/ `"20pt"`（固定值） |
| `heading_numbering` | `true`（decimal） | `false` / `"chapter"`（第一章）/ `"chinese"`（一、） |
| `caption_numbering` | `continuous` | `"chapter"` = 图/表按章编号（图 2-1） |
| `heading_indent` | 母版（`left 720 hanging 360`） | `false` / `0` / 表 |
| `alignment` | 继承 | `"center"` |
| `space_before` / `space_after` | 无 | `"6pt"` / `"0.5 line"` |
| `hr.style` / `hr.color` / `hr.size` | `single` / `auto` / `6` | — |
| `east_asia_lang` | `"zh-CN"` | 避头尾用哪套禁则表；`zh-TW` / `ja-JP` |
| `kinsoku` / `overflow_punct` | `true` / `true` | 行首尾禁则、行尾标点溢出 |
| `compress_punctuation` | `true` | 标点压缩（优先挤回上一行） |
| `auto_space` | `true` | 中西文/中文与数字自动留白 |

### `[styles.*]`（`body`、`heading1..9`、`caption`、`strong`、`em`、`strike`、`sup`、`sub`、任意名）
| 字段 | 作用 |
|---|---|
| `font.name` / `size` / `color` / `bold` / `italic` / `underline` / `strike` | 字体类 |
| `line_spacing` | 行距（倍数） |
| `first_line_chars` | 首行缩进（**字符**单位，200 = 2 字符） |
| `left_chars` | 段落左缩进（同单位，200 = 2 字符） |
| `alignment` | `left` / `right` / `center` / `justify` |
| `space_before` / `space_after` | 段前/段后 |
| `letter_spacing` | 字符间距：`"0.5pt"` 加宽 / `"-0.2pt"` 紧缩 |
| `char_scale` | 字符缩放百分比（1–600） |
| `kerning` | 字距调整的最小磅值（`"12pt"`；`false` 关闭） |
| `border.*` | 段落边框：`border.bottom = { style = "single", size = "0.5pt", color = "000000" }`；字符串 = 四边 |
| `shading.fill` | 段落底纹（6 位十六进制） |
| `keep_next` / `keep_together` | 与下段同页 / 段内不跨页 |
| `based_on` | 继承另一段样式 |
| `[styles.hyperlink]` | 超链接：默认黑色（跟随正文）+ 无下划线；`font.color = "0563C1"` / `underline = "single"` 可恢复蓝链 |

### `[inline]`
| 写法 | 例 |
|---|---|
| 语义名 → 样式名 | `sup = "sup_caret"` |

### `[code_block]` / `[code_block.<语言>]`
| 字段 | 默认 | 例 |
|---|---|---|
| `font.name` / `size` / `color` | Consolas / 继承 | `font.name = "Consolas"` |
| `background` | 无 | `"F5F5F5"` |
| `border` | 无 | `"CCCCCC"` |
| `inline_background` | `F2F2F2` | 空串 = 不画 |

### `[table]`
| 字段 | 默认 | 例 |
|---|---|---|
| `style` | `three_line` | `grid` / `none` / `custom` |
| `header_repeat` | `true` | `false` |
| `header_keep_with_body` | `true` | 表头与首行同页（防「表头孤行」） |
| `rows_keep_together` | `true` | 所有行不跨页（`cantSplit`） |
| `cell_margin` / `cell_margin_*` | 无 | 单元格内边距（四边统一 / 逐边覆盖） |
| `col_widths` | 均分 | `[3,2,5]` / `["3cm","5cm"]` / `"auto"`（可混 `["3cm","auto"]`） |
| `autofit` | `false` | `true` = Word autofit；与 `col_widths` 互斥 |
| `row_height` / `header_row_height` | 无 | `"0.8cm"`；`row_height_rule = "atLeast"` / `"exact"` |
| `cell_vertical_align` | 无 | `"center"` / `"top"` / `"bottom"` |
| `line_style` | `single` | `double` / `dashed` / `dotted` |
| `outer_line_size` | `1.5pt`（顶/底粗线） | `"1pt"` |
| `header_line_size` | `0.5pt`（栏目线细线） | `"0.75pt"` |
| `aux_line_size` | 同栏目线 | `"0.5pt"`（`[[aux]]` 辅助线） |
| `header_line` | `true` | `false` = 二线表 |
| `line_size` | 无（统一线宽） | `"1pt"` / `"0.5pt"` / `"8px"` |
| `line_color` | `auto` | `"000000"` |
| `edges` | 无（仅 `custom` 用） | `{ top = "single", insideH = "dashed" }` |
| `row_lines` | `false` | `true` / `"dashed"`（每行底部横线） |
| `decimal_align` | 无（不对齐） | `[2, 4]`：数值列按小数点/个位对齐 |
| `space_before` / `space_after` | 无 | 表格与上下文间距 |
| `header_bold` | `true` | `false` = 表头不加粗 |
| `[table.text]` | 无 | 单元格文字：`font.size` / `font.name` / `font.latin` / `line_spacing` / `space_*` |

`edges` 可用的边：`top` `left` `bottom` `right` `insideH` `insideV`。
`[[aux]]` 写在单元格里 = 该行上方加辅助线（合计行常用），标记不渲染文字。
`[[merge:2]]` / `[[merge:2,3]]` = 表格单元格横并/纵横并（标记不渲染）。
表格文字默认继承正文（Normal）；要更紧凑就写 `[table.text]`：`line_spacing = 1.0`、`space_before = "0pt"`、`font.size = "9pt"`。

### `[image]`
| 字段 | 默认 | 例 |
|---|---|---|
| `width` | 内嵌 DPI 换算 | `"6cm"` |
| `dpi` | `96` | 无内嵌分辨率时的兜底 DPI |
| `align` | 无（左） | `"center"` |
| `space_before` / `space_after` | 无 | `"6pt"` |
| `wrap` | 无（inline） | `"square"` / `"top-bottom"` / `"behind"` / `"front"` |
| `dist` / `vpos` | `0.32cm` / `0` | 浮动图片四周留白、垂直偏移 |

### `[[sections]]`（数组，每项一节）
| 字段 | 默认 | 例 |
|---|---|---|
| `page.size` | `A4` | `A4` / `A3` / `A5` / `B5` / `Letter` / `Legal` |
| `page.orientation` / `page.gutter` | `portrait` / `0` | `landscape`；装订线 cm |
| `page.columns` | `1` | `2` 或 `{ count=2, space="0.63cm", separator=true }` |
| `page.margin.top/bottom/left/right` | 母版 | `2.5`（cm） |
| `numbering.format` | 无 | `decimal` / `upperRoman` |
| `numbering.start` | 无 | `1` |
| `header.text` / `footer.text` | 无 | `"第 PAGE 页"` |
| `[aliases]` | 无 | 块名别名，如 `tg = "tablegrid"`、`box = "cover"` |
| `header.odd.text` / `header.even.text` / `header.first.text` | 无 | 奇偶页/首页不同页眉 |
| `header.line` | 无 | `"double"`（粗上细下）/ `single` / `dotted` / `none` |
| `header.line_size` / `line_color` | `1pt` / `000000` | 线宽 / 线色 |
| `header.font.name/latin/size/color` | 无 | 页眉字体（支持中文字号） |
| `header.alignment` | `center` | `left` / `center` / `right` |
| `footer.odd.alignment` / `footer.even.alignment` | 回退全局 | 奇偶页分别对齐（页码外侧：奇右偶左） |
| `header.distance` / `footer.distance` | 母版 | 距边界（cm） |
| `cover` | `false` | `true`（该节垂直居中） |

### `[cover]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `valign` | `center` | 封面页垂直对齐：`center` / `top`（改普通分页） |

### `[output]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `level` | `warn` | `log` / `warn` / `err` / `none` |
| `logfile` | 无 | 日志文件 |
| `logfile_level` | `log` | 文件阈值 |

### `[pdf]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `enabled` | `false` | `true` = build 后自动转 PDF（也可用 `--pdf`） |
| `engine` | `auto` | `auto`（优先 Word）/ `word` / `libreoffice` |
| `timeout` | `120` | 秒；超时报 `E5005` |

### `[bibliography]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `file` | 无 | 文献库 TOML（相对输入文件目录；也可 `--refs`） |
| `title` | `"参考文献"` | 文献表标题（Heading 1 样式，取消编号） |
| `entry_number` | `true` | 条目带 `[n]` 前缀 |
| `hanging_chars` | `0` | 悬挂缩进（字符数，如 `2`） |
| `citation_superscript` | `false` | 正文引用上标 |
| `citation_bracket` | `square` | 编号括号：`square` / `round` / `none`（配 `citation_superscript` 即期刊上标制） |
| `author_truncate` | `0` | 超过 N 名截断（`3` = 前 3 + 等/et al.） |
| `et_al` | 自动 | 截断后缀；空 = 中文「等」/西文「et al.」 |
| `western_initials` | `false` | `true` = 西文作者转「姓大写 + 名缩写」（`HEWITT J A`） |

### `[toc]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `levels` | `1-9` | 收录到第几级标题；`3` 或 `"2-4"` |

### `[list]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `figures` | `"插图清单"` | 插图清单标题 |
| `tables` | `"附表清单"` | 附表清单标题 |
| `heading_level` | `1` | 标题级别（1–9，取消编号） |

### `[subfigure]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `width` | 自动（n 张平分 90%） | 子图图片宽度，如 `"45%"` |

### `[styles.caption_note]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `font.size` / `font.color` … | 跟题注 | 图注 / 表注的字号、颜色 |
| `alignment` | `left` | 图注默认左对齐、无首行缩进 |

### `[math]`
| 字段 | 默认 | 说明 |
|---|---|---|
| `engine` | `auto` | `auto` / `xsl` / `plain` |
| `on_fail` | `plain` | `error` 则报 `E5002` |
| `xsl` | 自动查找 | MML2OMML.XSL 路径 |
| `numbering` | `none` | `auto`（1、2、3）/ `chapter`（2-1） |
| `number_display_math` | `false` | `true` = 独立 `$$…$$` 也参与编号 |

## 3. 语法标记

| 标记 | 作用 |
|---|---|
| `[[img:path width=3cm align=center]]` | 图片（独占一行时是块级图） |
| `[[img:path wrap=square align=right dist=0.3cm]]` | 浮动图片 + 文字环绕（`square`/`top-bottom`/`behind`/`front`） |
| `[[img:path crop=10]]` / `crop=0,8,0,8` | 图片裁剪（百分比；一个值 = 四边相同，四个值 = 上右下左） |
| `[[pagebreak]]` | 分页 |
| `[[sectionbreak]]` | 切到下一个 `[[sections]]` 配置的新节 |
| `\begin{cover}` … `\end{cover}` | 封面/声明页单独成页（默认页面垂直居中；`[cover] valign = "top"` 改分页） |
| `[[style:名称]]` | 空段落 + `[styles.名称]` 的段落装饰（边框/底纹/段距），标记不渲染文字 |
| `[[include:相对路径]]` | 插入另一个 DFM 文件（可嵌套；相对路径按被包含文件解析） |
| `[[anon:文本]]` | 盲审版显示占位符（`[blind] placeholder`），正常版显示原文 |
| `\begin{if-public}` / `\begin{if-blind}` | 仅正常版 / 仅盲审版内容（致谢等） |
| `--blind` / `[blind] enabled` | 盲审构建：anon 换占位符、删 if-public 块 |
| `[blind] names = ["张三"]` | 盲审版全文替换这些人名（兜底漏标） |
| `[[var:date]]` | 构建期变量：`[vars] date = ...` 或 `--var date=...` |
| `--var NAME=VALUE` | 覆盖 `[vars]`（可重复，值允许含 `=`） |
| `# 摘要 {-}` / `# 致谢 {.unnumbered}` | 不编号标题：不进编号、不推进章号，仍进目录 |
| `[caption] label_separator` / `title_separator` | 图与编号 / 编号与题名之间（默认各一个空格） |
| `[caption] subfigure_separator` | 子图标记「（a）」与说明之间（默认空） |
| `[文字]{.样式名}` 的 `border` / `shading` | 字符级：只框文字，不整行、不与相邻段合并 |
| `header.text = "{chapter}"` | STYLEREF 1：页眉显示当前页章标题 |
| `[styles.heading1] page_break_before = true` | 每章另页起（`w:pageBreakBefore`；节首不会多空白页） |
| `[[sections]] start = "oddPage"` | 该节从奇数页开始（每章奇数页起，Word 自动补空白页） |
| `footer.text = "第 {page} 页 共 {pages} 页"` | PAGE / NUMPAGES 域 |
| `[toc] mode = "static"` | 构建期生成目录条目（点线 + PAGEREF 页码），不依赖 Word 更新 TOC |
| `[toc] tab_leader` | 静态目录引导线：`dot`（默认）/ `hyphen` / `underscore` / `none` |
| `[[toc]]` | 目录（TOC 域；级别见 `[toc] levels`） |
| `[[ref:fig:1]]` | 交叉引用（REF 域） |
| `[[fn:文字]]` | 脚注 |
| `[[en:文字]]` | 尾注（文末/节末，编号自动） |
| `[footnote] restart = "eachPage"` | 脚注编号格式/重启（`eachSection` / `eachPage`） |
| `[list] entry_style = "名"` | 插图/附表清单条目套用 `[styles.名]` |
| `[pdf] font_check` | `off` / `warn` / `error`：转 PDF 后检查未嵌入字体 |
| `[[diag:年份;项目]]` | **表格单元格**里的斜线表头（用 `;` 分隔，不能用 `\|`） |
| `[[cite:key1,key2]]` | 文献引用（顺序编码制，需文献库 `--refs` / `[bibliography] file`） |
| `[[bibliography]]` | 参考文献表位置（不写则自动追加到文末） |
| `[[list:figures]]` / `[[list:tables]]` | 插图清单 / 附表清单（题注自动生成，PAGEREF 页码） |
| `[[border:all]]` / `[[border:top,bottom style=double size=1.5pt]]` | 逐单元格边框（表格单元格内，标记不渲染） |
| `[[row-height:1.2cm]]` | 只设置当前行行高（单元格内，标记不渲染） |
| `[[table-width:80%]]` | 该表总宽（`80%` 或 `12cm`；单元格内，标记不渲染） |
| `[[col-widths:3,2,5]]` | 该表列宽（比例 / `3cm` / `auto`，语义同 `[table] col_widths`） |
| `\\begin{subfigures}` … `\\begin{subfigure #fig:a}` | 子图并排 + 子题注；总图题仍用 figure caption |
| `\\begin{tablegrid}` / `\\begin{tgrid}` 内 `\\row` / `\\cell` | 结构化表格（`tgrid` 为短名）：单元格内可放列表/公式/图片/嵌套表；`colspan` / `rowspan` / `align`；首行默认表头 |
| `\begin{note}` … `\end{note}` | 图注 / 表注（紧跟图题 = 整图注；子图内 = 图元注；表后 = 表注） |
| `` `code` `` | 行内代码（Consolas + 灰底） |
| `$x^2$` / `$$…$$` | 行内 / 块级公式 |
| `**粗**` `*斜*` `~~删~~` `^上^` `~下~` | 行内语义（需在 config 声明样式） |
| `[文字]{.样式名}` | 套任意样式；样式里的 `alignment`/`first_line_chars`/`space_*` 作用于该段 |
| `\begin{caption #fig:1}` … `\end{caption}` | 图题（SEQ 自动编号） |
| `\begin{table #tab:1}` … | 表题 |
| `\begin{equation #eq:1 number=1}` … | 编号公式（三列表格，书签供 `[[ref:eq:1]]`；可自动编号） |

## 4. 单位

| 场景 | 写法 |
|---|---|
| 长度/字号/图片宽 | `12pt` `16px` `2cm` `10mm` `1in` |
| 行距 | 倍数：`1.5` |
| 段前/段后 | `6pt` / `12px` / `0.5 line` / `1行` / 裸数字（磅） |
| 首行缩进 | **字符**：`200` = 2 字符 |
| 表格线宽 | `1pt` / `0.5pt` / `8px`（转 1/8 磅） |
| 表格列宽 | 相对比例：`[3, 2, 5]` |
| 表格间距 | 同段前/段后 |

## 5. CLI

```bash
docgen init   demo [--preset minimal|report|paper|thesis|thesis-engineering|thesis-humanities]
docgen check  input.md -c config.toml [--strict] [--json]   # 校验
docgen check  input.md -c config.toml --fix                 # 自动修路径（分隔符 / 大小写）
docgen stats  input.md -c config.toml [--json]              # 字数与图表统计
docgen build  input.md -c config.toml -o out.docx           # 生成 .docx
docgen build  input.md -c config.toml -o out.docx --pdf     # 同时转 out.pdf
docgen build  input.md -c config.toml -o out.docx --refs references.toml  # 文献引用
docgen build  input.md -c config.toml -o out.docx --watch   # 保存 / 改图即重建（Ctrl+C 退出）
docgen build  input.md -c config.toml -o out.docx --bake-fields  # 用 Word 预填页码（需 Word）
docgen check  input.md -c config.toml --refs references.toml              # 校验文献
docgen dump-ir input.md                                     # 看解析出的 IR（排查语法）
docgen dump-styles -c config.toml                           # 看展开后的样式（排查样式）
docgen bug-report --output r.txt                            # 打包环境信息
docgen -V | --version                                       # 版本号
```

`--pdf` 的配套：`--pdf-engine auto|word|libreoffice`（缺省 `auto`，优先 Word）、
`--no-pdf`（覆盖 `[pdf] enabled = true`）。

`--watch` 的配套：`--watch-interval 秒`（缺省 0.5）控制轮询间隔；监视输入 / config /
文献库 / 已解析到的 include，输出被 Word 占用时按退避自动重试。

全局开关放在子命令**前**：`-q` / `-v` / `--logfile FILE`。
退出码：`0` 成功 / `1` 内容错误 / `2` 用法或 config 错误 / `3` 环境错误（PDF 转换失败）/ `130` 中断。

## 6. 错误码

| 码 | 含义 | 码 | 含义 |
|---|---|---|---|
| `E1001` | 循环继承 | `E3002` | `\begin` 名字不一致 |
| `E1002` | 继承过深 | `E4001` | 语法错误 |
| `E1003` | 样式不存在 | `E5001` | config/母版错误 |
| `E2001` | 未知语言 | `E5002` | 公式转换失败 |
| `E2010` | keywords 非法 | `E5003` | 分节配置错误 |
| `E3001` | 标记未闭合 | `E5004` | 引用目标不存在 |
| `E5005` | PDF 转换失败 | | |

## 7. 不写 config 时的默认效果

| 元素 | 默认 |
|---|---|
| 页面 | Letter 21.59×27.94cm；边距 上下 2.54 / 左右 3.17cm |
| 正文 | 主题字体 11pt、段后 10pt、1.15 倍行距、无首行缩进、左对齐 |
| 标题 1 / 2 / 3+ | 14pt 粗 / 13pt 粗 / 11pt 粗，**黑色**（继承正文）；自动编号 |
| 行内 `**粗**` 等 | **无格式**（config 不声明就不加粗/倾斜/删除线） |
| 表格 | 三线表（顶/底 1.5pt 粗线、栏目线 0.5pt 细线）、表头加粗、跨页重复表头、列宽均分；表头与首行同页（不孤行） |
| 图片 | 按内嵌 DPI 的物理尺寸、左对齐、无段距 |
| 题注 | `Caption` 样式：跟正文同字体、**居中**、`SEQ` 自动编号 |
| 避头尾 | **开启**：`zh-CN` 禁则 + 标点压缩，标点不会出现在行首 |
| PDF | **不生成**（需 `--pdf` 或 `[pdf] enabled = true`） |
| 代码块 | Consolas、1.0 行距、无底纹/边框 |
| 行内代码 | Consolas + 底纹 `F2F2F2` |
| 分节 | 单节、无页眉页脚、无页码 |
| 公式 | OMML（缺 XSL 时降级为 LaTeX 文本） |
| 输出 | 终端 `warn`、不写日志文件 |
