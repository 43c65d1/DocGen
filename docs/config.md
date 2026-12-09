# config（TOML）参考

config 是**唯一真源**：所有字号、颜色、字体都来自这里，解析器不写死任何视觉属性。
支持单继承 `based_on`、`@引用`、`include` 合并与 `for = false` 软删除。

> **输入编码**：config / DFM / 文献库统一「UTF-8（含 BOM）优先，GB18030 兜底」
> （best effort，兼容 GBK/GB2312 旧文件）；其它编码报 `E5001`。产物始终 UTF-8。

## 最小示例

```toml
config_version = "0.1"

[document]
font_family = "sans-serif"
font_size = "16px"
line_height = "1.6"

[styles.heading1]
font_size = "2em"
font_weight = "bold"
color = "#111"

[styles.heading2]
based_on = "heading1"     # 单继承：浅合并，子覆盖父
font_size = "1.5em"

[styles.body]
font_size = "@document.font_size"   # @引用：解析成实际值
color = "#333"

[styles.keyword]
color = "#0000FF"
font_weight = "bold"

[styles.keyword_return]
based_on = "keyword"
color = "#FF0000"

[code_block]
background = "#f5f5f5"
font_family = "monospace"

[code_block.python]
based_on = "code_block"   # 语言变体自动以 code_block 为父
color = "#222"
```

`config_version` 必须存在且等于 `0.1`，否则报 `E5001`。

## 三个命名空间

| 命名空间 | 用途 | 展开后的样式名 |
|---|---|---|
| `[document]` | 全局值（供 `@ref` 引用） | 不参与样式表，只做符号 |
| `[styles.*]` | 内容样式（标题、正文、`[文字]{.样式名}`） | `styles.heading1` 等 |
| `[code_block]` / `[code_block.<lang>]` | 代码块样式 | `code_block`、`code_block.python` |

### 图/表按章编号

```toml
[document]
caption_numbering = "chapter"   # 图 2-1 / 表 2-1（默认 continuous：图 1、图 2）
```

以一级标题（Heading 1）分章；第一个一级标题之前的题注保持连续编号。
按章模式下图/表编号写成静态文本（书签仍供 `[[ref:...]]` 使用），
不再用 `SEQ` 域，避免更新域把「2-1」改回「1」。


`[code_block]` 里的**点号键**（`font.name`）会被识别为「基座属性」而不是语言变体；
语言变体只认 `[code_block.<语言>]` 这种表头写法。

## 键名：点号嵌套写法

**只有一种读取形式**：点号键（解析后是嵌套表）：

| 用途 | 例 |
|---|---|
| 字体 | `font.bold` / `font.color` / `font.name` / `font.latin` / `font.size`（支持 `12pt` 或中文字号 `小四`）/ `font.italic` |
| 段落 | `line_spacing`（数字=倍数；`"20pt"`=固定磅值）/ `first_line_chars` / `left_chars` / `alignment` / `space_before` / `space_after` |
| 代码块 | `[code_block] background` / `border` |

### 超链接：`[styles.hyperlink]`

默认是**黑色（跟随正文颜色）+ 无下划线**：学位论文与正式报告要求全文黑色文字，
Zotero 等工具插进来的蓝链、下划线在印刷稿里都算差错。电子版想要 Word 惯例的蓝链：

```toml
[styles.hyperlink]
font.color = "0563C1"   # 不写 / auto = 跟随正文（黑）
underline = "single"    # 默认无下划线；"none" / "off" 也关
```

| 键 | 默认 | 说明 |
|---|---|---|
| `font.color` | `auto`（跟随正文，黑） | 6 位十六进制；`auto` = 不写颜色 |
| `underline` | `false`（无下划线） | `true` / `"single"` 开；`"none"` / `"off"` 关 |

> 这里不要写 `underline = false`：样式层把 `false` 统一当作“删除继承键”，
> 该键会在展开时消失；要关下划线请写字符串 `"none"`。


### 段落间距：`space_before` / `space_after`

`[document]` 给默认值，`[styles.body]` / `[styles.headingN]` / `[styles.caption]`
按样式覆盖。两种单位：

| 写法 | 产出 | 说明 |
|---|---|---|
| `"6pt"` / `"12px"` / `"0.2cm"` / `6`（裸数字按磅） | `w:before` / `w:after` | 绝对长度，1pt = 20 twips |
| `"0.5 line"` / `"1 line"` / `"2行"` | `w:beforeLines` / `w:afterLines` | 行单位，百分之一行（0.5 行 = 50） |

```toml
[document]
space_before = "6pt"
space_after = "6pt"

[styles.heading1]
space_before = "1 line"     # 标题前空一行
space_after = "0.5 line"
```

写错单位会**报错**（`E5001`）而不是静默丢弃——「写了不生效」曾是最难查的一类问题。

**表格**：Word 的表格没有「表格前/后间距」属性，标准做法是写到**相邻段落**上。
所以 `[table]` 的间距是这么映射的：

| 配置 | 实际写到 | 效果 |
|---|---|---|
| `[table] space_before` | 表格**前**一段的段后距 | 表格与上文隔开 |
| `[table] space_after` | 表格**后**一段的段前距 | 表格与下文隔开（解决「表格底线贴正文」） |

### 字符间距 / 缩放：`letter_spacing` / `char_scale` / `kerning`

```toml
[document]
letter_spacing = "0.5pt"    # 字符间距：正数加宽、负数紧缩（裸数字按磅）
char_scale = 95             # 字符缩放百分比（1–600）
kerning = "12pt"            # 为字体调整字间距的最小磅值；false 关闭

[styles.heading1]
letter_spacing = "1pt"      # 标题常需要更松的字距
```

- 三个键对 `[document]`、`[styles.*]`（正文 / 标题 / 题注 / 图注 / 行内样式）都生效；
  除了写进 run，也写进 Word 样式定义（Word 里新敲的字同样跟随）；
- `letter_spacing` → `w:spacing`（缇），`char_scale` → `w:w`（百分比），
  `kerning` → `w:kern`（半点值）；非法值报 `E5001`。

### 段落边框 / 底纹：`border` / `shading` / `keep_*`

```toml
[styles.rule-thin]
border.bottom = { style = "single", size = "0.5pt", color = "000000", space = 4 }

[styles.box]
border = "CCCCCC"          # 字符串 = 四边同色（默认 single / 0.5pt）
shading.fill = "F2F2F2"    # 段落底纹（# 前缀可有可无）
keep_next = true           # 与下一段同页
keep_together = true       # 段内不跨页
```

- 逐边键：`top` / `left` / `bottom` / `right`；值可写 `style` / `size` / `color` / `space`；
- 线型：`single` / `double` / `dashed` / `dotted` / `none` / `thick` / `triple` / `wave`；
- 只有格式没有文字的段落用 `[[style:名称]]`（空段落），典型用途是封面填写下划线、签名线；
- 非法边名 / 线型 / 尺寸 / 颜色报 `E5001`；未声明的样式报 `E1003`；
- 段落边框不是「容器」：Word 会合并连续同边框段落，需要框住多段内容请用表格。
- 行内样式（`[文字]{.样式名}`）的 `border` / `shading` 写进 **run**（字符级）：
  只框住文字、不整行、不与相邻段合并；字符边框四周统一（逐边配置只取第一条）。
- `page_break_before = true`：段前强制分页（每章另页起，`[styles.heading1]` 最常用）；
  节首不会多出空白页。

### 图片：`[image]`

```toml
[image]
width = "4cm"        # 默认宽度（标记 width= 优先）
dpi = 96             # 图片没有内嵌 DPI 时的兜底（不覆盖自带 DPI）
align = "center"     # 默认对齐；浮动图片时是水平位置
space_before = "6pt"
space_after = "6pt"
wrap = ""            # 非空 = 浮动图片：square / top-bottom / behind / front
dist = "0.32cm"      # 浮动图片四周留白
vpos = "0"           # 浮动图片相对段落的垂直偏移（可为负）
crop = ""            # 裁剪默认值：上右下左百分比（标记 crop= 优先）
```

`space_before` / `space_after` 直接作用于图片所在段落（表格没有段距属性，见上）。
不给 `width` 时按图片内嵌 DPI 换算物理尺寸（PNG / JPEG）；`dpi` 只在文件里没有
分辨率信息时生效（Word 插图的屏幕口径 96）。
浮动图片的语义见 [manual.md](manual.md) 的「浮动图片 / 文字环绕」；单张图片用
`[[img:... wrap= align= dist= vpos= crop=]]` 覆盖。`crop` 是百分比：一个值 = 四边相同，
四个值 = 上 / 右 / 下 / 左（见 [manual.md](manual.md) 的「图片裁剪」）。


### 表格文字：`[table.text]` / `header_bold`

```toml
[table]
header_bold = false          # 表头不加粗

[table.text]
line_spacing = 1.0           # 行距倍数
space_before = "0pt"
space_after = "0pt"
font.size = "9pt"
font.name = "黑体"
```

表格文字默认继承 `Normal`；`[table.text]` 只写显式配置的键。字段语义与 `[styles.*]` 相同（`font.*` / `line_spacing` / `space_*`），字体支持中文（`font.name`）与西文（`font.latin`）分开设置。

### 表格线：`[table] style` / `line_*` / `edges` / `row_lines`

```toml
[table]
style = "three_line"            # three_line / grid / none / custom
line_style = "single"           # single / double / dashed / dotted / none
line_size = "1pt"               # 统一线宽（三线表下为旧行为：三条线都用它）
outer_line_size = "1.5pt"       # 顶线/底线（粗，默认 1.5pt）
header_line_size = "0.5pt"      # 栏目线（细，默认 0.5pt）
aux_line_size = "0.5pt"         # 辅助线（默认同栏目线）
header_line = true              # false = 二线表（无栏目线）
line_color = "000000"           # 000000 / 999999 / auto
row_lines = false               # true 或线型：每行底部一条横线
edges = { ... }                 # 仅 style = "custom"：逐边线型
header_repeat = true            # 跨页重复表头（默认）
header_keep_with_body = true    # 表头与首行同页，防止「表头孤行」（默认）
rows_keep_together = true        # 所有表格行不跨页（默认；false = 允许行内断行）
cell_margin = "0.1cm"            # 单元格内边距（四边统一；可加 cell_margin_left 等逐边覆盖）
col_widths = "auto"             # 相对比例 / 绝对宽度 / auto（按内容估算；可混 ["3cm","auto"]）
autofit = false                # true = 交给 Word autofit；与 col_widths 互斥
decimal_align = [2]             # 数值列（1 起）：小数点/个位对齐，可多列
```

- **数值对齐**：`decimal_align = [2, 4]` 让这些列的数据行按小数点对齐，
  整数行按个位对齐（只处理纯数字；表头与非数字单元格保持原样）。
  实现细节与 Word 实测见 [word.md](word.md) 的「数值列」。有效位数一致属于内容，工具不检查。

- **三线表粗细**：顶/底粗、栏目线细，三者必须**有区分**（默认 1.5pt / 0.5pt）；
  各期刊磅值不同，用 `outer_line_size` / `header_line_size` 覆盖。
  `line_size` 是统一线宽（旧行为），优先级：具体键 > `line_size` > 默认。
- **二线表**：`header_line = false`，只保留顶线与底线（横向阅读逻辑更适用）。
- **辅助线**：竖线/横线之外，`[[aux]]` 写在某行任一单元格里，给该行**上方**加一条
  辅助线（合计 / 小计 / 统计处理结果行），线宽由 `aux_line_size` 控制。
- `edges` 可用的边：`top` `left` `bottom` `right` `insideH` `insideV`；
  未写的边默认 `none`。写错边名报 `E5001`。
- `line_size` / `line_color` 对预设（`grid` / `three_line`）与 `custom` 都生效。
- **斜线表头**：单元格里写 `[[diag:右上;左下]]`（分隔符 `;`），
  渲染成 `w:tcBorders/tl2br` + 两段文字（右上右对齐、左下左对齐）。
- `header_keep_with_body`：表头行段落写 `w:keepNext`，强制表头与首行数据同页；
  表头行另写 `cantSplit`（行内不分页）。**默认开启，不建议关**——关掉会出现
  「表头单独留在页底」的排版缺陷（实测数据见 [word.md](word.md) 的「表头不能孤行」）。
- `rows_keep_together`：所有行写 `cantSplit`，要求行内不跨页（默认开启）。
  长表格里关闭它 Word 会把一行拆到两页；表头行无论如何都不拆。
- **逐表覆盖**：表格任意单元格里写 `[[table-width:80%]]`（或 `12cm`）设该表总宽，
  `[[col-widths:3,2,5]]`（或 `[[col-widths:3cm,auto]]`）设该表列宽；标记不渲染文字、
  同名取第一个。写了宽度标记的表按固定宽度渲染，`autofit` 对它不生效。
- `autofit = true`：Word 自己按内容调列宽（`tblLayout autofit` + `tblW auto`），
  结果依赖查看器；与 `col_widths` 互斥。默认 `false` 用构建期宽度，确定性更好。
- `cell_margin` 写 `w:tblCellMar`：四边统一；`cell_margin_top/bottom/left/right`
  可逐边覆盖。不写则保留 Word 默认（左右 0.19cm、上下 0），单位必须带 `cm`/`pt`。
- **表题同页**：表题写在表格**上方**且 `kind=table` 时，题注段自动 `keepNext`，
  和表格绑在同一页；题注写在表格下方则不绑定（顺序错误应显式改）。
- 表格与正文的间距仍用 `[table] space_before` / `space_after`（写到相邻段落）。

> 完整字段表见 [cheatsheet.md](cheatsheet.md)，默认效果与边界见 [manual.md](manual.md)。

行内样式（`[文字]{.样式名}`）的样式里也能写这四个段落级键
（`alignment` / `first_line_chars` / `space_before` / `space_after`），作用于所在段落。

### 中文排版：避头尾 / 标点压缩

默认全开——正式中文文档里「标点出现在行首」是排版差错：

```toml
[document]
east_asia_lang = "zh-CN"        # 决定 Word 用哪套禁则表（zh-TW / ja-JP / ko-KR）
kinsoku = true                  # 按中文习惯控制首尾字符（避头尾）
overflow_punct = true           # 行尾标点允许溢出边界
compress_punctuation = true     # 标点压缩：优先把标点挤回上一行
auto_space = true               # 中西文、中文与数字之间自动留白
```

为什么需要这些：`python-docx` 自带模板的 `docDefaults` 是 `eastAsia="en-US"`，
此时 Word 即使「避头尾」开着，仍会把 `）」` 放到行首；改成 `zh-CN` 后同一段文本
从 2 处降为 0 处（实测数据见 [word.md](word.md) 的「避头尾」一节）。

值写错会报 `E5001`（`kinsoku = "maybe"`、`east_asia_lang = "chinese"` 都报错）。

### `alignment`：段落对齐

`[document] alignment` 是**默认值**，`[styles.body] alignment` / `[styles.headingN] alignment`
覆盖它。注意它是默认值：只设 `[document]` 时**标题也会跟着对齐**。

| 写法 | 产出 |
|---|---|
| `left` / `start` | `w:jc w:val="left"` |
| `right` / `end` | `w:jc w:val="right"` |
| `center` / `centre` | `w:jc w:val="center"` |
| `justify` / `both` | `w:jc w:val="both"` |
| 其它任何值 | 退回左对齐（不报错——对齐是纯外观，写错不该让整篇构建失败） |

**逐段对齐 / 缩进**：DFM 没有块级样式语法，但 `[文字]{.样式名}` 的样式里若写了
`alignment` / `first_line_chars` / `left_chars`，会作用到**它所在的段落**。封面署名行这类需求：

```toml
[styles.body]
first_line_chars = 200      # 正文首行缩进 2 字符

[styles.signature]
first_line_chars = 0        # 署名行不缩进
alignment = "center"
```

```markdown
[学号：5120242907　姓名：官畅宇　班级：软件2406]{.signature}
```

只认这些段落级键（`alignment` / `first_line_chars` / `left_chars` / `space_*`）；其余段落属性仍由正文段落统一管理。

### 题注分隔符：`[caption]`

```toml
[caption]
label_separator = " "      # 标签与编号之间（图 1）
title_separator = "  "     # 编号与题名之间（图 1  题名；空半角 2 格写两个空格）
subfigure_separator = ""   # 子图标记与说明之间（（a）说明）
```

- 三处共用：题注段落、插图清单/附表清单条目、子题注；
- 值必须是字符串：空串、一个/多个空格、全角空格 `"　"` 都可以；数字等报 `E5001`；
- 按章编号（图 2-1）的静态编号同样使用这两个分隔符；
- 默认值保持既有输出不变。

### 题注：`[styles.caption]`

题注段落用的是 Word 内置 `Caption` 样式，所以 `[styles.caption]` 的**字体类**
属性（`font.name` / `font.size` / `font.color` / `font.bold` …）会写进该样式，
题注文字与编号一起生效。同理 `[styles.body]` 的字体类属性写进 `Normal`。

段落级键同样生效（与正文共用一套读取）：`alignment`、`first_line_chars`、`left_chars`。

- **默认居中**：学术排版规范要求图题在图片正下方居中，模板里的 `Caption` 样式
  预置了 `w:jc=center`；想左对齐就写 `[styles.caption] alignment = "left"`。
- **与图片同页**：图片段落自动带 `keepNext`（仅当后面紧跟图题时），图题带
  `keepLines`，所以两者不会被分页拆开（详见 [docs/word.md](word.md)）。

### 图注 / 表注：`[styles.caption_note]`

`\begin{note}` 段落挂 Word 的自定义段落样式 **`Caption Note`**：基于 `Caption`，
字体/字号默认跟题注一致；对齐固定为左对齐、无首行缩进（多行注释居中读起来很别扭）。
字体类属性写进该样式，字段与 `[styles.caption]` 同一套：

```toml
[styles.caption_note]
font.size = "9pt"        # 图注通常比题注小一号
font.color = "595959"
space_before = "0pt"
```

段落级键同样生效（与题注共用读取逻辑）：`alignment` / `first_line_chars` / `left_chars` /
`space_*` / `line_spacing`。不写这一段时，图注与题注同字号、左对齐。

- 图注段落自带 `keepLines`（整段不跨页）；图题后紧跟图注时题注自动 `keepNext`，
  所以「图片 + 图题 + 图注」不会被分页拆开；
- 图注**不进**插图清单：清单只取题注第一段。

### 有序列表编号

每个有序列表是**独立列表**，各自从 1 开始（Markdown 里两个列表就是两个列表，
Word 里也这样）。嵌套的有序列表同样独立计数。
实现上每个列表分配一个 `w:num` 实例，复用 `List Number` 样式的 `abstractNum`
（外观不变，只换计数器）。

> ⚠️ **扁平键不会被读取**：`font_weight` / `font_style` / `font_size` /
> `font_family` / `text_decoration` 这些是早期 HTML 后端的写法。
> HTML 后端已移除，写它们**不会报错，但也不会生效**——没有后端去读。
> 排查方式：`docgen dump-styles -c config.toml` 看实际展开值。
> （`tests/config/test_config_source_of_truth.py` 守着「config 声明了就要到产出」。）

## `[output]`：输出与日志

```toml
[output]
level = "warn"          # 终端阈值：log | warn(默认) | err | none
logfile = ""            # 空 = 关闭；相对路径按当前工作目录解析
logfile_level = "log"   # 文件阈值，**独立于终端**（通常更详细）
```

| 级别 | 含义 |
|---|---|
| `log` | 全部输出（`-v/--verbose` 等价于此） |
| `warn` | **默认**：只出警告与错误 |
| `err` | 只出错误诊断；命令**结果照常打印**（`-q/--quiet` 等价于此） |
| `none` | **完全静默**（连结果也不打印），只留退出码 |

> `none` 与 `-q` 不一样：`-q` 只是「别刷日志」，脚本仍能拿到结果；
> `none` 是「什么都别打印」，**但退出码照常返回**（0/1/2），不会被静默掉。
> 静默只针对**终端**：``logfile`` 仍按 ``logfile_level`` 照常记录。

- **分流**：命令的**结果**走 stdout（`build` 的「已生成 …」、`check` 的 `OK:`、
  `check --json` 的 JSON），**诊断**走 stderr。`--json` 时 stdout 只有 JSON。
- **logfile**：默认关闭、**覆盖写**、单文件、无滚动。头部含
  docgen / python / 平台 / config / input，尾部含退出码；
  环境变量里的 `*_TOKEN`、`*_PASSWORD` 等敏感键会被过滤。
- CLI 的 `-q` / `-v` / `--logfile` **只影响终端**，不改文件内的级别。

## `[pdf]`：生成后自动转 PDF

docx 是唯一真源；PDF 是后处理（先出 docx，再交外部引擎转）。默认关闭。

```toml
[pdf]
enabled = false         # true = build 时自动转（也可用 --pdf）
engine = "auto"         # auto / word / libreoffice
timeout = 120           # 秒
font_check = "warn"     # off / warn / error：生成后用 pdffonts 检查未嵌入字体
```

| 引擎 | 依赖 | 说明 |
|---|---|---|
| `word` | Windows + Microsoft Word | 保真最高（分页/字体/域按 Word 算）；不需要 pywin32 |
| `libreoffice` | `soffice`（PATH 或 `DOCGEN_SOFFICE`） | 跨平台；会忽略右页边距，不适合当分页依据 |
| `auto`（默认） | — | 优先 Word，其次 LibreOffice；都没有报 `E5005` |

- PDF 输出路径 = docx 同目录同名（`out.docx` → `out.pdf`）。
- 优先级：`--no-pdf` > `--pdf` > `[pdf] enabled`；`--pdf-engine` 覆盖 `engine`。
- 转换失败**不会删已生成的 docx**，报 `E5005`、退出码 3；非法配置报 `E5001`。
- 版式验收以 Word 为准，LibreOffice 的 PDF 只适合看内容。

## `[bibliography]`：文献库与参考文献表

配合 `[[cite:key]]` / `[[bibliography]]` 使用（顺序编码制或著者-出版年制）。

```toml
[bibliography]
file = "references.toml"   # 文献库；相对输入文件所在目录（也可用 --refs 覆盖）
title = "参考文献"          # 文献表标题（借 Heading 1 样式但取消编号）
entry_number = true        # 条目带 [n] 前缀（默认 true）
hanging_chars = 2          # 悬挂缩进（字符数，默认 0）
citation_style = "numeric" # numeric（[1]）/ author-year（(张三, 2024)）
citation_superscript = false  # 正文引用上标（默认 false；author-year 下强制关闭）
citation_bracket = "square"   # 正文编号括号：square [1] / round (1) / none 1
author_truncate = 3        # 作者超过 N 名截断（默认 0 = 不截断）
et_al = ""                 # 截断后缀；空 = 中文「等」/ 西文「et al.」
western_initials = false   # true = 西文作者转「姓大写 + 名缩写」
```

- **同作者同年**：自动加 `a` / `b` 后缀（`张三, 2024a`、`张三, 2024b`），文献表同步；
- **著者-出版年制**：`citation_style = "author-year"` 时正文引用变
  `(张三, 2024)` / `(张三 & 李四, 2024)` / `(张三等, 2024)`；文献表去 `[n]` 前缀、按作者+年份排序，条目用 APA 子集格式（作者. (年). 标题. 出处.）。
  `author_truncate` / `et_al` / `western_initials` 仍作用于条目作者。
- **外文作者姓名**：`western_initials = true` 把西文作者转成 GB/T 7714 的
  「姓前名后、姓大写、名缩写」：`John A. Hewitt` / `Hewitt, John A.` / `Hewitt J A`
  都输出 `HEWITT J A`，可与 `author_truncate` 叠加（先缩写再截断）。中文姓名不动。
  拼音姓名请写成 `Li, Ming`——`Li Ming` 按西文规则会被当成「名 Li、姓 Ming」。

文献库是独立 TOML，每个条目一个 `[key]` 表：

```toml
[zhang2024]
type = "article"           # article/book/conference/thesis/standard/online
author = ["张三", "李四"]   # 或字符串
title = "中文排版中的行首禁则研究"
journal = "排版学报"
year = "2024"
volume = "12"
issue = "3"
pages = "45-52"
```

- 编号按**首次引用顺序**分配，构建期烘焙；`[[cite:a,b]]` → `[1,2]`。
- **中文条目名**：TOML 非 ASCII key 必须加引号（`["张三2024"]`），正文写
  `[[cite:张三2024]]`；作者/标题字段直接写中文即可。
- 不写 `[[bibliography]]` 时参考文献表自动追加到文末。
- 引用不存在的 key 报 `E5004`；有 `[[cite:]]` 但没配文献库报 `E5001`。
- 不支持 BibTeX 完整语法与 CSL 多风格（APA/IEEE）引擎；不做 Word 原生引文域。

## `[toc]`：目录级别与模式

```toml
[toc]
levels = 3          # 只收录 1–3 级标题（默认 1-9；也可写 "2-4"）
mode = "field"      # field（默认）= Word TOC 域；static = 构建期生成条目
tab_leader = "dot"  # static 的点线引导：dot / hyphen / underscore / none
```

- `mode = "field"`：`[[toc]]` 写 TOC 域，Word 打开时生成条目；条目由 Word 生成，
  自带右对齐点线页码，但 `TOC 1..9` 样式在更新目录时会被 Word 重置；
- `mode = "static"`：构建期生成条目（标题文字 + 制表位引导线 + `PAGEREF` 页码域），
  目录立刻可见、点线/缩进稳定；页码在 Word/WPS 更新域后正确；
- 静态目录需要构建期能算出标题编号：`heading_numbering = "decimal"` 会自动改为
  构建期烘焙编号（正文与目录一致），`chapter` / `chinese` / `false` 行为不变；
- 非法 `mode` / `tab_leader` 报 `E5001`。

目录条目样式（Word 内置 `TOC 1..9`）由 Word 管理：Word 更新目录时会重置这些样式，
DocGen 不预置字体/段距；需要改样式请在 Word 更新目录后手动调整。

## `[subfigure]`：子图

```toml
[subfigure]
width = "45%"      # 子图图片宽度；空 = n 张平分正文宽的 90%
```

配合 `\\begin{subfigures}` / `\\begin{subfigure #fig:a}` 使用。单个子图的
`[[img:... width=...]]` 优先于这里的默认值。

## `[math]`：公式

```toml
[math]
engine = "auto"       # auto / xsl / plain
on_fail = "plain"          # error（报 E5002）/ plain（降级为 LaTeX 文本）
fallback = "plain"         # plain / image（matplotlib 渲染 PNG，公式不可编辑）
xsl = ""              # MML2OMML.XSL 路径；也可用 DOCGEN_MML2OMML
numbering = "none"    # none / auto / chapter（公式自动编号）
number_display_math = false  # true = 独立 $$…$$ 也编号（需 numbering=auto/chapter）
```

`numbering = "auto"` 给 `\begin{equation}` 按出现顺序编号（1、2、3…）；
`"chapter"` 按一级标题分章（2-1）。手动 `number=` 优先，并同步自动计数。
带 `#id` 的公式可用 `[[ref:eq:id]]` 引用。

## `[list]`：插图清单 / 附表清单

配合 `[[list:figures]]` / `[[list:tables]]` 使用：

```toml
[list]
figures = "插图清单"
tables = "附表清单"
heading_level = 1      # 1–9；用 Heading N 样式但取消编号
entry_style = "list_entry"  # 条目段落/字体套用 [styles.list_entry]（可选）
```

- `entry_style` 指向 `[styles.*]`：条目段落与其中的 run 都套用该样式
  （字体/字号/对齐/缩进/段距），未定义时报 `E5001`；不写则沿用正文样式。

条目由题注自动生成（编号 + 题注文字 + `PAGEREF` 页码域）；页码依赖查看器更新。

## `[cover]`：封面

配合 `\begin{cover}` 使用：

```toml
[cover]
valign = "center"              # 全局默认：center（垂直居中）/ top
page.size = "A4"               # 封面节纸张（默认沿用正文末节）
page.margin = "2.5cm"          # 四周页边距；也可 page.margin_top 等单独写
page.orientation = "portrait"  # portrait / landscape
```

块级属性覆盖全局：`\begin{cover page=B5 margin=3cm valign=top}`。
每个封面块独立成节，封面与声明页可各自设纸张 / 边距 / 对齐；
只继承页面几何（纸张 / 页边距 / 分栏），不复制正文页眉页脚。

## `[footnote]` / `[endnote]`：脚注与尾注编号

```toml
[footnote]
num_format = "decimal"   # decimal / lowerRoman / upperRoman / lowerLetter / upperLetter
restart = "continuous"   # continuous / eachSection / eachPage
start = 1                # 起始编号（默认沿用 Word 默认 1）

[endnote]
num_format = "decimal"
restart = "continuous"
```

- 写到 `settings.xml` 的 `w:footnotePr` / `w:endnotePr`；
- 学位论文常要求「每页重新编号」：`restart = "eachPage"`；「每章重新编号」：`restart = "eachSection"`；
- 不写这些表时保持 Word 默认（全篇连续）；非法值报 `E5001`。

## `[vars]`：构建期变量

把封面日期、学校名、版本号这类每次构建可能变化的信息集中到 config：

```toml
[vars]
date = "2026 年 6 月"
school = "XX 大学"
version = "1.0"
```

正文任意位置写 `[[var:date]]`，构建时替换成对应值；标题、封面、表格单元格内都可用。
命令行可临时覆盖（可重复），不动 config：

```bash
docgen build thesis.md --var date=2026年12月 --var version=1.1
```

- 取值为字符串；值里允许出现 `=`；
- 变量也能嵌在样式行里：`[日期：[[var:date]]]{.cover_line}`（不是直接输出标记文本）；
- 未定义变量报 `E5001`（不会静默变空），`check` 同样校验；
- 变量在 include 展开之后、盲审过滤之前替换；
- 默认只来自 config，`--var` 显式覆盖，构建结果可复现。

## `[blind]`：盲审模式

```toml
[blind]
enabled = false        # true = 默认按盲审版构建（也可命令行 --blind）
placeholder = "***"    # [[anon:...]] 与 names 替换后的占位符
names = ["张三", "李四"]  # 构建期全文替换（覆盖漏标 `[[anon:]]` 的地方）
```

配合内容标记使用：

```markdown
姓名：[[anon:张三]]

\begin{if-public}
# 致谢

感谢导师……
\end{if-public}

\begin{if-blind}
（盲审版说明）
\end{if-blind}
```

- `[[anon:文本]]`：盲审版 → `placeholder`；正常版 → 原文；
- `names`：盲审版把正文里出现的这些人名全部替换为 `placeholder`（按长度从长到短，
  覆盖致谢、成果列表、页眉等漏标处）；正常版不替换；
- **只替换名单里列出的姓名**：名单不全时，其余人名会原样保留（如致谢里的老师、
  同学、合作者）。盲审前务必把相关人员都列进来，或用 `[[anon:姓名]]` 逐处标注；
  构建成功不代表已匿名干净，交稿前仍应检查致谢/成果列表/页眉。
- `\begin{if-public}`：仅正常版（如致谢）；`\begin{if-blind}`：仅盲审版；
- 条件块在**校验/编号之前**处理：被删掉的标题不占编号、目录/题注计数不受影响；
- `docgen build --blind` / `check --blind` 优先于 `[blind] enabled`。

## `[aliases]`：块名别名

```toml
[aliases]
box = "cover"          # \begin{box} … \end{box} 等同 \begin{cover}
grid2 = "tablegrid"    # 自定义结构化表格短名
tg = "tablegrid"
```

- 只在 **DFM 解析期**生效：`\begin{alias}` / `\end{alias}` 映射到 canonical 块名；
- include 的嵌套文件继承同一别名表；`check` / `build` 都会应用；
- 只对**块名**生效；行内样式别名请用 `[inline]`，样式继承用 `based_on`；
- 建议不要用别名覆盖内置块名（如 `cover` / `tablegrid`），以免阅读歧义。

## `[inline]`：语义名 -> 样式名映射

Markdown/DFM 语法产出的是**语义名**（`**粗体**` → `strong` 等），默认**同名**，
所以不写 `[inline]` 时行为完全不变；写了就能重定向到任意样式：

```toml
[inline]
sup = "sup_caret"          # ^x^ 改用 [styles.sup_caret]

[styles.sup_caret]
font.size = "7pt"
font.color = "C00000"
```

| 语义名 | 触发语法 |
|---|---|
| `strong` | `**粗体**` |
| `em` | `*斜体*` |
| `strike` | `~~删除~~` |
| `sup` | `^上标^` / `[文字]{.sup}` |
| `sub` | `~下标~` / `[文字]{.sub}` |

> 重定向后**必须**声明目标样式，否则报 `E1003`，且错误信息会**暴露映射链**：
>
> ```
> E1003:^上标^ 或 [文字]{.sup} 映射到 sup_caret（来自 [inline].sup），
>       但 config 缺少 [styles.sup_caret]
> ```

内置样式名（**无需声明即可引用，但只有声明了才会有格式**）：
`strong`、`em`、`strike`、`sup`、`sub`
—— 分别对应 `**粗体**`、`*斜体*`、`~~删除~~`、`E=mc^2^`、`H~2~O`。

> ⚠️ **最常见的坑**：`**粗体**` 用的是**内置样式名 `strong`**，不是自定义名。
> config 若不声明 `[styles.strong]`，产物里**不会加粗**（内容照常输出，只是没有格式）——
> 因为「config 是唯一真源」，引擎不写死任何视觉属性。
>
> ```toml
> [styles.strong]        # ← 必须写这一段，**粗体** 才会真的粗
> font.bold = true
> ```
>
> 对照表见 [examples/features/README.md](../examples/features/README.md)。

## `include`：多文件合并

```toml
# config.toml
config_version = "0.1"
include = ["base.toml", "overrides.toml"]

[document]
font_size = "16px"
```

合并规则：

1. 按 `include` 顺序依次合并，**后者覆盖前者**；
2. 自身文件最后合并，**覆盖所有 include**；
3. 每个文件自己也可以有 `include`（递归），出现循环报 `E5001`；
4. 合并是**逐表浅合并**：`[styles.body]` 只覆盖同名的键，其它键保留。

## `based_on`：单继承

- 浅合并：父属性先铺开，子属性覆盖同名键，未提到的键保留。
- 深度上限 **8 层**，超过报 `E1002`；出现环（含自引用）报 `E1001`。
- `based_on` 指向不存在的样式报 `E5001`。
- `[code_block.<lang>]` 不写 `based_on` 时默认继承 `code_block`。

## `@ref`：引用实际值

```toml
[document]
font_size = "16px"

[styles.body]
font_size = "@document.font_size"   # -> "16px"

[styles.base]
color = "#abc"

[styles.use]
color = "@styles.base.color"        # -> "#abc"
```

- 可指向 `[document]`、`[styles.*]`、`[code_block*]` 命名空间；
- 支持链式引用（`a` 引用 `b`，`b` 引用 `document`），解析到最终值；
- 指向不存在的键报 `E1003`；循环引用报 `E1001`。

## `for = false`：软删除

```toml
[styles.base]
color = "red"
font_weight = "bold"

[styles.child]
based_on = "base"
color = false        # 删除从父继承来的 color，结果只剩 font_weight
```

## CLI

```bash
# 展开后的最终值（继承 + @ref 都已解析）
docgen dump-styles -c config.toml

# 合并后的原始表（保留 based_on 与 @ref，便于排查）
docgen dump-styles -c config.toml --raw

# 校验内容里的样式引用与图片路径
docgen check input.md -c config.toml          # 文本错误 + 退出码
docgen check input.md -c config.toml --json   # {"ok": false, "errors": [...]}
```

`check --json` 输出：

```json
{
  "ok": false,
  "errors": [
    {"file": "input.md", "line": 3, "col": 0, "code": "E1003", "message": "引用了不存在的样式: nope"}
  ]
}
```

退出码：`0` 通过；`1` 内容错误（样式引用/图片缺失）；`2` 配置错误（文件缺失、版本不符、
继承环、深度超限、`@ref` 不存在）。

## 不支持

多继承、深合并、跨命名空间继承、`include` 指向 URL、config 变量插值（除 `@ref` 外）。
