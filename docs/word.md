# Word（docx）后端

**唯一的渲染后端**。DFM + config → IR → OOXML（`.docx`），Word 里可继续编辑。

> 早期另有一个 HTML 后端，用作 IR 设计的参照实现（「HTML 对了 Word 不对 →
> 问题在渲染层」）。它已移除：维护成本高于收益、需求很少。现在只有这一条渲染路径。

## 用法

```bash
# 默认产出 .docx
docgen build input.md -c config.toml -o output.docx

# 显式指定格式（目前只接受 docx）
docgen build input.md -c config.toml -o output.docx --format docx
```

退出码：`0` 成功、`1` 内容错误、`2` 配置/文件错误。

## config 口径

config 用**点号键**；下划线扁平键（`font_weight` 等）是已移除的旧写法：

```toml
config_version = "0.1"

[document]
font.name = "宋体"
font.size = "12pt"
line_spacing = 1.5

[styles.heading1]
font.name = "黑体"
font.size = "18pt"
font.bold = true
font.color = "1F3864"

[styles.body]
first_line_chars = 200     # 首行缩进 2 字符
left_chars = 0            # 段落左缩进（200 = 2 字符）
```

展开后 `font.name` 变成嵌套结构（`{"font": {"name": "宋体"}}`），渲染层按此读取。
`color` 写 `RRGGBB` 或 `#RRGGBB` 都接受（OOXML 里不带 `#`）。

### 样式值写到哪：run / 样式定义 / 载体样式

| config | 写到 | 为什么 |
|---|---|---|
| `[styles.body]` 字体类 | `Normal` 样式 | 正文段落默认继承它，不必每个 run 重复 |
| `[styles.caption]` 字体类 | `Caption` 样式 | 题注段落挂的是内置 `Caption` |
| `[styles.caption_note]` 字体类 | `Caption Note` 样式 | `\begin{note}` 段落挂它，字体类属性只能写在样式上 |
| `[styles.headingN]` 字体类 | **run** 与 `Heading N` 样式定义 | run 决定当前文字；样式定义决定 Word 样式面板与「新敲一个标题」 |
| `[styles.<任意>]` 字体类 | run | `[文字]{.样式}` 这类行内用法 |

两个容易踩的 Word 细节：

- **中文取 `w:eastAsia`**：`font.name` 会同时写 ascii/hAnsi/eastAsia/cs。
  代码块与行内代码是例外——等宽字体没有中文字形，`eastAsia` 留给样式链。
- **主题属性优先于显式值**：母版的 Heading 带 `w:asciiTheme` / `w:color w:themeColor`，
  不清掉的话「config 设了颜色/字体」实际不生效。写 config 时会一并清除。

## 模块划分

| 模块 | 职责 |
|---|---|
| [render/docx.py](../src/docgen/render/docx.py) | IR → docx：块级节点 → Word 段落/表格，行内样式 → run 属性 |
| [render/ooxml.py](../src/docgen/render/ooxml.py) | **所有** `OxmlElement` 构造集中于此（命名空间、属性拼写、陷阱） |
| [render/template.py](../src/docgen/render/template.py) | 母版加载与版本；把 `[document]` 的排版值写进样式 |
| [units.py](../src/docgen/units.py) | 单位换算：`12pt` / `16px` / `1.5em` / 纯数字 → 磅 |

## 已处理的 OOXML 陷阱（手册 §17.1）

| 陷阱 | 处理 |
|---|---|
| 中英混排字体回退 | `apply_font` 一次写全四个 `w:rFonts`（ascii/hAnsi/eastAsia/cs） |
| 首行缩进单位 | 用 `w:firstLineChars`（字符单位），不用 `w:firstLine` |
| 段前段后单位 | 行单位用 `w:beforeLines` / `w:afterLines`（属性，百分之一行）；磅用 `w:before` / `w:after` |
| 表格没有段距属性 | 表格的间距写到**相邻段落**：`[table] space_before` → 前一段的段后距、`space_after` → 后一段的段前距 |
| 标题不进导航窗格 | 每个 `HeadingN` 样式写 `w:outlineLvl` |
| 域不自动更新 | `settings.xml` 写 `<w:updateFields w:val="true"/>` |
| 样式 id 查找 | 用样式**名**（`styles["Heading1"]`）而不是 style_id |
| 标点跑到行首（避头尾失效） | 写 `docDefaults/w:lang/@w:eastAsia`（`zh-CN`）+ `w:kinsoku` / `w:overflowPunct` + `characterSpacingControl=compressPunctuation`，见下文「避头尾」 |
| 表头单独留在页底 | 表头行段落写 `w:keepNext`，表头行写 `w:trPr/w:cantSplit`，见下文「表头不能孤行」 |

## 避头尾（行首行尾禁则）

中文排版里「句号、逗号、右引号、右括号在行首」是明确差错（GB/T 15834 的禁则）。
Word **不会**自动替你做好——它看的是**文档默认语言**和 East Asian 排版开关：

| 开关 | 写入位置 | 作用 |
|---|---|---|
| `w:lang/@w:eastAsia` | `styles.xml` → `docDefaults` | **决定用哪套禁则表**（关键） |
| `w:kinsoku` | `settings.xml` | 按中文习惯控制行首/行尾字符 |
| `w:overflowPunct` | `settings.xml` | 行尾标点允许溢出边界 |
| `w:characterSpacingControl` | `settings.xml` | `compressPunctuation` = 标点压缩 |

`python-docx` 自带模板里是 `eastAsia="en-US"` + `doNotCompress`——这正是问题根源：
语言是 en-US 时，即使 `w:kinsoku` 开着，`）」` 仍会出现在行首。

**实测**（Word 2016+，225 字标点密集段落，宋体 11pt / 1.5 倍行距）：

| 设置 | 行首标点 |
|---|---|
| 母版原样（`en-US` + `doNotCompress`） | **2 处**（`）」`、`）`） |
| 只加 `kinsoku` / `overflowPunct` | 2 处 |
| 再加 `compressPunctuation` | 1 处 |
| 再把 `eastAsia` 改成 `zh-CN` | **0 处** |

所以引擎默认写 `eastAsia="zh-CN"` + 全开这几项。可用 config 覆盖：

```toml
[document]
east_asia_lang = "zh-CN"        # zh-TW / ja-JP / ko-KR
kinsoku = true                  # 关掉 = 写 w:kinsoku val=false
overflow_punct = true
compress_punctuation = true     # 关掉 = doNotCompress
auto_space = true               # 中西文/中文与数字自动留白（autoSpaceDE/DN）
```

注意：断行最终由**查看器**实现。Word 按上述设置正确处理；LibreOffice / WPS /
网页预览各有自己的断行规则，验证时以 Word 为准（导出 PDF 后逐行看首个字符）。

## 母版（手册 §14.1）

母版**由代码确定性生成**：[`render/template_build.py`](../src/docgen/render/template_build.py)
在 python-docx 默认模板上补齐 §14.1 里默认模板缺失的槽位，`build_template()` 每次构建都会补齐（幂等）：

| 槽位 | 处理 |
|---|---|
| `Heading 1`~`Heading 9` | 确保带 `w:outlineLvl`（导航窗格与目录依赖） |
| 多级标题编号 | `numbering.xml` 追加 `numId=100`：`Heading1`→`1`、`Heading2`→`1.1`…… |
| `TOC 1`~`TOC 9` | 默认模板没有 → 创建（目录域按级别套用） |
| `settings.xml` | `<w:updateFields w:val="true"/>` |
| 字体 | 引擎写 `[document]` 时统一处理四个 `rFonts` 属性 |

细节见 [src/docgen/templates/default/README.md](../src/docgen/templates/default/README.md)，
校准断言见 [tests/render/test_template.py](../tests/render/test_template.py)。

## 数学（W2）

链路：**LaTeX → MathML（`latex2mathml`）→ OMML（Office 的 `MML2OMML.XSL`）**，
插进段落的是 `m:oMath`，所以公式在 Word 里**可编辑**（不是图片、不是文本）。

```toml
[math]
engine = "auto"        # auto | xsl | plain
on_fail = "plain"      # plain（降级成 LaTeX 文本）| error（报 E5002）
xsl = 'C:\...\MML2OMML.XSL'   # 可选；也可用环境变量 DOCGEN_MML2OMML
```

- **XSL 从哪来**：Windows 版 Office 随装（`C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL`）；
  本机已检测到。Linux CI 通常没有 → `auto` 自动降级 `plain`，构建不会因为公式失败。
  需要公式的场景可在 CI 里装 LibreOffice 并设置 `DOCGEN_MML2OMML`。
- **失败可观测**：`on_fail="error"` 时报 `E5002`；`plain` 时降级并记录原因
  （`latex2mathml` 对非法输入的异常 `str()` 为空，代码里用类型名兜底）。
- **通率**：[tests/render/test_math.py](../tests/render/test_math.py) 的 40 条公式测试集当前 **40/40 = 100%**
  （手册验收要求 > 90%）。

## 编号 / 题注 / 交叉引用（W3）

| 能力 | 实现 |
|---|---|
| 标题多级编号 | 母版 `numId=100`；映射显式化在 [`numbering.heading_numbering()`](../src/docgen/numbering.py)：`level → (ilvl, HeadingN)` |
| 题注 | `\begin{caption #fig:1}` / `\begin{table #tab:1}` / `\begin{equation #eq:1}` → 书签 + `SEQ 图 \* ARABIC` 域 + **Caption** 样式 |
| 交叉引用 | `[[ref:fig:1]]` → `REF fig:1 \h` 域（域结果即题注编号，`\h` 带超链接） |
| 目录占位 | `[[toc]]` → `TOC \o "1-9" \h \z \u` 域；`settings.xml` 已带 `updateFields`，打开自动填充 |
| 题注编号 | 按类型独立计数（图 1、图 2、表 1…），由 `SEQ` 域在 Word 里递增 |
| 校验 | 引用目标不存在 → `E5004`；标签重复 → `E4001`（`check --strict` 一并报告） |

### 域缓存值**烘焙**（打开即正确，不依赖查看器更新）

域是「指令 + 缓存结果」两段：Word 打开时会按 `updateFields` 重算，但
**WPS / Office 预览 / 网页版 / 解包 XML 的脚本只读缓存结果**。
早先所有域的缓存值都写死 `"1"`，于是那些链路里整篇图号都是「图 1」。

现在渲染期就把真实编号算好写进缓存：

| 域 | 缓存值 |
|---|---|
| `SEQ 图` / `SEQ 表` / `SEQ 公式` | 该类型内的真实序号（按文档顺序，含前向引用） |
| `REF 目标` | 目标题注的序号；引用编号公式时是 `(N)`（书签包住的正是括号形式） |
| `PAGE` / `TOC` | **仍是占位**：页码与目录条目取决于分页，渲染期算不出来，交给查看器更新 |

`w:updateFields` 也按 `CT_Settings` 的 schema 顺序插入（之前 append 到末尾，
严格实现会忽略它）——它现在只是兜底，不是正确性的前提。

```markdown
\begin{caption #fig:1}
系统架构
\end{caption}

见图 [[ref:fig:1]]。     <!-- Word 里显示「图 1」，随编号自动更新 -->

\begin{equation #eq:main number=1}
$$
E = mc^2
$$
\end{equation}
```

### 图片与图题：不可分割的整体

学术排版要求图题紧贴图片下方、且**不能跨页**（图在上一页、题注在下一页是硬伤）。
渲染器为此做了三件事：

| 做法 | OOXML | 效果 |
|---|---|---|
| 图片段落 `keepNext`（**仅当下一块是图题**） | `w:keepNext` | 图片与图题同页；图放不下时两者**一起**移到下一页 |
| 图题段落 `keepLines` | `w:keepLines` | 图题自身不被拆成两半 |
| 图题样式默认居中 | `Caption` 样式的 `w:jc=center` | 图题在图片正下方居中；`[styles.caption] alignment` 可覆盖 |

> 只在**后面确实是图题**时才加 `keepNext`。图片后面跟的是正文时不加，
> 否则会把正文段落一起拖到下一页。
>
> 实测对照（Word 读真实页码）：去掉 `keepNext` 时图片在第 1 页、题注在第 2 页；
> 加上之后两者一起落到第 2 页。

**表格题注**写在表格**上方**且 `kind=table` 时，题注段自动 `keepNext`，与表格首行同页；
写在表格下方时没有等价机制，仍可能被分页拆开（见 [LIMITATIONS.md](../LIMITATIONS.md) B14）。

**公式编号**渲染成**无边框三列表格**（左空 / 中公式 / 右编号），编号带书签，
所以 `[[ref:eq:main]]` 也能引用它。用表格而不是制表位，是因为制表位在不同 Word 版本里表现不一致。



**W0 已实现**：标题（`Heading 1`…`Heading 6` + `outlineLvl`）、段落（行距 + 首行缩进）、
行内样式（`Styled` → run 字体/加粗/斜体/删除线/颜色，值全部来自 config）、
代码块（等宽字体，支持 `[code_block.<lang>]` 变体）、有序/无序列表、
引用（`Quote`）、分隔线、分页（`w:br type="page"`）、表格（表头加粗 + 边框）、图片（写入 `word/media/`）。

**W1 已实现**：上下标（`H~2~O`、`E=mc^2^`、`[上标]{.sup}` → `w:vertAlign`）、
母版槽位（`TOC 1..9` + 多级标题编号 + `outlineLvl` + `updateFields`）、
代码块背景与边框（config 的 `background`/`border` → `w:shd` / `w:pBdr`）、
`\begin{code:lang}` 与 `\begin{caption}`（→ **Caption** 样式）。

**W2 已实现**：数学引擎（LaTeX → MathML → OMML，`engine`/`on_fail`/`xsl` 可配，
行内与块级公式都走同一引擎，块级公式居中且不带首行缩进）。

**W3 已实现**：题注（书签 + `SEQ` 域 + Caption 样式）、交叉引用（`REF` 域）、
`[[toc]]`（TOC 域）、公式编号（无边框三列表格）、编号映射显式化、`E5004`/`E4001` 校验。

**W4 已实现**：表格（三线表/网格/无框、重复表头、固定列宽、GFM 列对齐、合并）、
图片尺寸与对齐（`[[img:path width=2cm align=center]]` + `[image]` 默认值）、
脚注（`[[fn:...]]` → 注入 `word/footnotes.xml`，内容按行内节点渲染，正文 `w:footnoteReference` +
页脚 `w:footnoteRef`，**编号由 Word 自动生成**）。

**W5 已实现**：分节（`[[sections]]` → 纸张/页边距/分节符）、页码体系
（`w:pgNumType` 格式 + 重启 + 页脚 `PAGE` 域）、页眉页脚（每节独立、`is_linked_to_previous=False`）、
页面垂直对齐（每节**显式** `w:vAlign`：封面 `center`、正文 `top`）。

**段落间距**：`space_before` / `space_after` 可配（`[document]` / `[styles.*]` /
`[table]` / `[image]`），支持磅与行两种单位；表格的间距映射到相邻段落
（Word 表格没有段距属性）。写错单位报 `E5001`，不再静默丢弃。

**W6 部分的实现**：`[output]` 输出与日志系统、`docgen bug-report`、
`scripts/setup.sh`（自动选可用软件源）与 `scripts/package.sh`（打源码测试版）、
三份面向使用者的文档（QUICKSTART / LIMITATIONS / FEEDBACK）。

**仍未实现**：`docgen format`、公式图片降级（matplotlib）。
视觉回归：Windows 本地 Word→PDF→PNG 对比基线（`tests/visual/`），WSL/CI 自动 skip。

**已实现**：`docgen init --preset minimal|report|paper|thesis|thesis-engineering|thesis-humanities` 脚手架；内容 include（CLI 多输入 +
`[[include:]]`，`tablegrid` 单元格内也支持）。
完整清单见 [LIMITATIONS.md](../LIMITATIONS.md)。

## 三个容易被误判为缺陷的行为

### 表格边框：三线表**本来就没有竖线**

`[table] style` 的取值与外观：

| 取值 | 框线 |
|---|---|
| `three_line`（**默认**） | 顶线 + 栏目线 + 底线，**无竖线、无内部横线**（学术三线表） |
| `grid` | 四周框线 + 全部内部横竖线 |
| `none` | 完全无框线 |
| `custom` | 逐边指定（`[table.edges]`），默认全无 |

看到「只有表头上下和整表上下有框线」时，那是 `three_line` 的**设计如此**；
要竖线请显式设 `style = "grid"`，或 `custom` 逐边打开。

### 三线表的标准线宽：顶/底粗、栏目线细

三线表不是「三条一样粗的线」：**顶线与底线是粗线，栏目线是细线**，三者粗细必须有区分。
引擎默认按常见学术规范写：

| 线 | 默认 | `w:sz`（1/8 磅） | 配置 |
|---|---|---|---|
| 顶线 / 底线 | **1.5pt**（粗） | 12 | `outer_line_size` |
| 栏目线（表头下） | **0.5pt**（细） | 4 | `header_line_size` |
| 辅助线（合计行上方） | 同栏目线 | 4 | `aux_line_size` |

不同期刊磅值可能不同（有的 1pt / 0.5pt），按目标期刊覆盖即可：

```toml
[table]
outer_line_size = "1pt"        # 顶/底
header_line_size = "0.75pt"    # 栏目线
aux_line_size = "0.5pt"        # 辅助线（默认跟栏目线）
header_line = true             # false = 二线表（只有顶线 + 底线）
line_size = "1pt"              # 统一线宽（旧行为：三条线都用它，优先于上面各键）
```

- **辅助线**：在「合计 / 小计 / 统计处理结果」行行首（任意单元格）写 `[[aux]]`，
  该行上方会加一条辅助线；标记本身不渲染文字：

  ```markdown
  | 项目 | 金额 |
  | --- | --- |
  | A | 10 |
  | [[aux]] 合计 | 10 |
  ```

- **二线表**：横向阅读逻辑的表格（不是同向栏内属性相同）更适合二线表，
  设 `header_line = false` 即可（顶线 + 底线，无栏目线）。
- 实测（Word）：默认 `顶/底 LineWidth=12`、`栏目线=4`、`辅助线=4`；
  设 `header_line = false` 后栏目线 `LineStyle=0`（无）。

### 表格线的粗细、颜色、行间横线

```toml
[table]
style = "grid"
line_size = "1pt"          # 1pt = sz 8（1/8 磅单位）
line_color = "000000"

# 或者逐边（style = "custom"）
[table]
style = "custom"
line_size = "1pt"
edges = { top = "single", bottom = "single", left = "none", right = "none", insideH = "single", insideV = "none" }

# 每行底部一条横线（模拟行分隔线）
[table]
style = "none"
row_lines = true           # 或 row_lines = "dashed"
```

- 表格级 `CT_TblBorders` 的每条边都支持 `val` / `sz` / `color`，只是之前只写了 `val`。
- **行横线**只能写成单元格底边（`w:tcBorders/w:bottom`）——Word 没有「行分隔线」概念。
- **斜线**只有单元格级元素（`w:tcBorders/tl2br`）：DFM 里写
  `| [[diag:年份;项目]] | … |`（分隔符 `;`，不能用 `|`），渲染成「斜线 + 右上/左下两段文字」。
  `CT_TcBorders` 是 sequence，`tl2br` 必须排在 `bottom` 之后——顺序错了 Word 静默丢线。

### 表头不能孤行（表头单独留在页底）

Word 允许表格在**任意两行之间**分页，所以表头可能单独占上一页的页底
（表头在第 1 页、首行数据在第 2 页）——这是学位论文/学术出版明确要求
避免的「表头孤行」（表头在功能上等同于标题类元素，不能只留自己）。

**实测**（Word 2016+，宋体 11pt / 1.5 倍行距，A4，填充 17 段把表格推到页底）：

| 版本 | 表头页 | 首行数据页 | 结果 |
|---|---|---|---|
| 修复前 | 1 | 2 | ❌ 表头孤行 |
| 修复后 | 2 | 2 | ✅ 表头与首行同页 |

实现（表头行）：

- **`w:keepNext`**：表头单元格里每个段落都写「与下段同页」——表头必须和
  下一行一起，这是「表头不孤行」的核心（等价于 Word 里勾选「与下段同页」）。
- **`w:trPr/w:cantSplit`**：表头行本身不允许被分页切成两半。
- **`w:trPr/w:tblHeader`**：跨页后重复表头（原有能力）。
- `CT_TrPr` 是 sequence，`cantSplit` 必须排在 `tblHeader` 之前。

配置：

```toml
[table]
header_keep_with_body = true   # 默认 true：表头与首行同页
header_repeat = true           # 默认 true：跨页重复表头
```

> 只有一行的表格不做 keepNext（纯表头表不该和表后正文绑在一起）。
> `header_keep_with_body = false` 时表头可能孤行——只用于特殊版式。

### 数值列：小数点 / 个位对齐

规范要求「同一栏数值以小数点或个位对齐、有效位数一致」。DocGen 支持按列声明：

```toml
[table]
decimal_align = [2]        # 1 起的列号；可多列，如 [2, 4]
```

效果：整数部分右对齐到制表位、小数部分左对齐到同一点——**小数行小数点对齐，
整数行按个位对齐**。表头、非数字单元格不参与，保持原样。

**Word 实测**（宋体 11pt，A4，列宽 4320 twips）：

| 内容 | 小数点 x | 个位数字 x |
|---|---|---|
| `12.34` | 486 | 477（`2`） |
| `1.2` | 486 | 477（`1`） |
| `123.4` | 486 | 477（`3`） |
| `5`（整数） | — | 477 |

两个实测踩到的坑：

1. **Word 的 `w:tab w:val="decimal"` 在表格单元格里不生效**（同样的段落放在
   正文里却正常），所以改用「right tab + left tab 同一位置」拆分整数/小数。
2. 制表位若恰好落在 Word **默认制表位**（每 720 twips 一个）整数倍上，会被
   当成默认左制表位而失效（实测 `3600` 失败、`3540` 正常）——实现里会错开 60。

限制：只处理**纯数字**单元格（`12` / `12.34` / `-0.5`）；`N/A`、带单位
（`12.3 kg`）、科学计数法保持原样。有效位数一致属于内容层面，工具不检查。

### 标题自动编号（可关）

标题的 `1` / `1.1` 由 `[document] heading_numbering` 控制，**默认开启**：

```toml
[document]
heading_numbering = true       # 默认：H1 → "1"、H2 → "1.1"（Word 多级编号）
heading_numbering = false      # 关闭：标题不再自动编号
heading_numbering = "chapter"  # 烘焙文本：第一章 / 1.1 / 1.1.1
heading_numbering = "chinese"  # 烘焙文本：一、 / （一） / 1.
```

`chapter` / `chinese` 不再使用母版的 `numId`，编号在构建期写成标题文本
（与题注/文献编号同一思路），因此 TOC 与预览都能直接看到；代价是
在 Word 里手工改标题顺序不会自动重排，需重新构建。

> ⚠️ **标题文字里不要自己写序号**。`# 1 概述` 叠加自动编号会变成
> `1 1 概述` 的观感（H2 则是 `1.1 1. 概述`）。要么去掉手写序号，要么关掉自动编号。
>
> 关闭编号**不影响** `outlineLvl`：目录域与导航窗格照常工作。

### 标题缩进（可配）

自动编号**自带缩进**（Word 多级列表默认行为）：编号定义与 `HeadingN` 样式里都写了
`w:ind left=720 hanging=360`，所以一级标题并不贴左。要改由 `[document] heading_indent` 控制：

```toml
[document]
# 不写        → 默认 left=720 twips + hanging=360（每级递增）
heading_indent = false                       # 取消缩进，标题齐头
heading_indent.left = "1cm"                  # 自定义距离（支持 cm/mm/in/pt/px/twips）
heading_indent.leftChars = 200               # 按“字符”缩进（中文排版更直观）
heading_indent.firstLineChars = 200          # 首行缩进（与 hanging 互斥）

[styles.heading1]                            # 只改某一级
indent = false
```

| 写法 | 结果 |
|---|---|
| 不写 | `left=720 twips` + `hanging=360`（原行为，向后兼容） |
| `heading_indent = false` | 无 `w:ind`，标题贴左 |
| `heading_indent.left = 0` | 同上（等价写法） |
| `left = "1cm"` / `leftChars = 200` | 按给定值缩进 |
| `[styles.headingN] indent = ...` | 覆盖该级的 `[document]` 设置 |

> 缩进**同时**写在编号定义与样式上：样式级 `w:ind` 优先于编号的 `w:pPr`，
> 这样「取消缩进」不依赖 Word 是否采纳编号定义。
> `firstLine` 与 `hanging` 在 schema 里互斥，同时给出时自动丢弃 `hanging`。

### 脚注（自动编号）

`[[fn:文字]]` 生成 **Word 原生脚注**（不是上标文字）：正文处是
`w:footnoteReference`，页脚处是 `w:footnoteRef` —— 两者都由 **Word 自动编号**，
插入/删除/重排脚注时编号会自己更新。

> ⚠️ 两个容易踩的坑（都已修，有回归测试）：
> 1. 条目里缺 `w:footnoteRef` → 页脚**不编号**，只显示文本；
> 2. `vertAlign=superscript` 加在**整条脚注文本**上 → 脚注正文整体变上标。
>    正确做法是只加在**编号 run** 上（`FootnoteReference` 字符样式）。

脚注行距**默认单倍**（`w:line=240`），不跟随正文的 `line_spacing`——
否则正文设 1.4 倍时脚注区会显得很松。要改：

```toml
[styles.footnote]
line_spacing = 1.5    # 倍数；不写则 1.0
```

分隔符条目用 `w:separator` / `w:continuationSeparator` **元素**
（不是 `w:br w:type="separator"`——那个取值非法，会被 schema 判错）。

### `---` 分隔线是段落底边框

渲染成「空段落 + `w:pBdr/w:bottom`」，线段样式可配：

```toml
[document]
hr.style = "single"     # single / double / dashed / dotted / wave …
hr.color = "808080"
hr.size = "6"           # 八分之一磅为单位
```

**不会**再输出 `————————` 这种破折号串（那样复制、检索、改字号都会出问题）。

## 分节 / 页码 / 页眉页脚（W5）

```toml
[[sections]]
page.size = "A4"                  # A4 / A3 / A5 / Letter / Legal
page.margin.top = 2.5             # 单位 cm
numbering.format = "upperRoman"   # decimal / upperRoman / lowerRoman / upperLetter
cover = true                      # 页面垂直居中（封面）

[[sections]]
numbering.format = "decimal"
numbering.start = 1               # 正文页码重启
header.text = "DocGen 报告"
footer.text = "第 PAGE 页"         # PAGE 会变成页码域
```

**内容怎么分到各节**：正文里写 `[[sectionbreak]]` 切到下一节。

```markdown
# 实验报告

学号：…　姓名：…　班级：…

[[sectionbreak]]

# 一、实验目的
```

上面这份内容 + 上面的 config = 封面节（标题/署名，垂直居中、罗马页码、无页脚）
+ 正文节（Decimal 页码从 1、有页眉页脚）。

> ⚠️ **不写 `[[sectionbreak]]` 时**沿用旧行为：一次性建好所有节，
> 内容全部落在最后一节，前面是空页。这时 `cover = true` 只表示「这一节页面垂直居中」，
> 不会凭空产生封面内容——早期就是这里让人以为「空白封面」是 bug。

| 能力 | 实现 |
|---|---|
| 分节 | 第 1 条配置作用于已有节；有 `[[sectionbreak]]` 时按需建后续节 |
| 页码 | `w:pgNumType` 的 `w:fmt` / `w:start`；页脚里的 `PAGE` 域 |
| 页眉页脚 | 每节独立设置（`is_linked_to_previous = False`），避免继承错乱 |
| 封面 | `sectPr` 的 `w:vAlign val="center"`（不是段落 spacing） |

**Word 实测**（`examples/minimal/output.docx`）：节 2、页眉「DocGen 演示文档」、
页脚「第 1 页」、标题自动编号 `1 / 1.1`、`SEQ 图 => 1`、`REF fig:1 => 1`、`REF eq:main => (1)`。

## 测试

- [tests/render/test_ooxml_probe.py](../tests/render/test_ooxml_probe.py)：OOXML 语义探针
  （样式槽位、`outlineLvl`、四个字体属性、`firstLineChars`、`updateFields`、
  分页符、表格边框、`config 值 == 输出属性` 不变量、确定性输出、图片嵌入）。
- [tests/render/test_ooxml_validity.py](../tests/render/test_ooxml_validity.py)：**结构校验**（见下节）。
- [tests/render/test_ooxml_schema.py](../tests/render/test_ooxml_schema.py)：**官方 schema 硬校验**（见下节）。
- **不做全文 `document.xml` 快照**（手册 §10.1：属性顺序与库版本差异会让它脆弱）。

## 两层校验

| 层 | 工具 | 能抓什么 |
|---|---|---|
| 结构 | [render/ooxml_check.py](../src/docgen/render/ooxml_check.py) 的手写规则 | `w:p` 下挂了 `w:fldChar`、空 run、表格层级 |
| **schema** | 同上 `validate_with_schema()` + 官方 `wml.xsd` | 子元素**顺序**、属性拼写、必需属性缺漏 |

**为什么需要 schema 这一层**：OOXML 的属性容器是 `xsd:sequence`，
顺序错了 Word **静默忽略**——不报错、也看不出来。手写规则只覆盖了少数几条，
schema 是完整判据。随附的 schema 与用法见
[tests/schemas/README.md](../tests/schemas/README.md)。

| schema 抓到的真实缺陷 | 后果 |
|---|---|
| `w:firstLineChars` / `w:beforeLines` 写成了子元素 | 它们其实是 `w:ind` / `w:spacing` 的**属性** → 首行缩进与段前段后**从未生效** |
| `w:pgNumType` / `w:vAlign` 在 `w:sectPr` 里位置错 | 页码格式与封面垂直居中可能被忽略 |
| `w:tblLayout` / `w:tblBorders` 在 `w:tblPr` 里位置错 | 固定列宽失效 → 表格被内容撑开 |
| `w:left` 排在 `w:tblBorders` 的 `w:bottom` 之后 | 左边框被丢弃 |
| 根元素残留 12 个无用命名空间 + `mc:Ignorable` | 严格消费者报错 |

因此渲染层的所有「加一条属性」都走
[`ooxml.insert_child()`](../src/docgen/render/ooxml.py)：它按 `CHILD_ORDER`
（由 schema 反推）找到正确插入位置，而不是 `append`。

## 结构校验器（防「Word 打不开」）

「XML 合法」不等于「Word 能打开」。实测踩到的坑：`w:fldChar` / `w:instrText` / `w:t`
直接挂在 `<w:p>` 下时 XML 解析完全正常，但 **Word 会直接拒收整份文档**。
[render/ooxml_check.py](../src/docgen/render/ooxml_check.py) 用「允许的子元素」表检查这类问题：

| 检查 | 说明 |
|---|---|
| `w:p` 的子元素 | 只允许 `w:r` / `w:hyperlink` / `w:bookmarkStart` … |
| 域元素位置 | `w:fldChar` / `w:instrText` / `w:t` 必须在 `w:r` 里 |
| `w:pPr` / `w:rPr` 顺序 | 必须是父元素的第一个子元素 |
| 表格结构 | `w:tbl` → `w:tr` → `w:tc` |
| 空 `w:r` | 报出来（清空单元格时的残留） |

**验收方式**：`tests/test_ooxml_validity.py` + 用 Word COM 实际打开。本机已实测示例可被
Word 打开（49 段落 / 19 域 / 3 书签），域更新后结果正确：
`SEQ 图 => 1`、`REF fig:1 => 1`、`REF eq:main => (1)`、标题自动编号 `1 / 1.1 / 1.2`、目录已填充 7 条。

## 渲染核对（视觉验收）

**用 Word 导出 PDF 再渲染**，不要只看 bundled LibreOffice 的排版：

```powershell
# Word COM：导出 PDF（权威排版）
$doc.ExportAsFixedFormat("out.pdf", 17)
# 再用 bundled pdfium 渲染成图
node <libreoffice-kit>/lib/cli.js render --input out.pdf --output-dir preview --pages 2,3 --dpi 110
```

**踩过的坑**：bundled LibreOffice 渲染 docx 时**忽略右页边距**，正文与表格看起来会「排到
页面右边界之外」。用**纯 python-docx 手写的最小对照文档**（显式 `Cm(2.5)` 页边距）渲染，
现象完全相同 → 这是渲染器的局限，不是产出缺陷。同一份 docx 经 Word 导出 PDF 后测得
左右页边距都是 2.5cm（910px 页宽下各约 110px），排版正确。

**结论**：`w:tblW` / `w:tblLayout` / `w:gridCol` 的宽度口径就是「页面宽 − 左右页边距」，
不要为了迁就 LibreOffice 额外扣 `w:tblCellMar`——那会让表格明显偏窄。
