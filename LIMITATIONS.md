# 已知限制清单（测试版 0.1.0b1）

> **先读这份再用。** 下面很多条目**不是 bug，是设计边界**——看着像缺陷但改不了或暂不改。
> 每条都标了「为什么」和「怎么办」，省得你花时间排查或提重复反馈。
>
> 反馈前请先搜这份清单；如果确实是新问题，按 [FEEDBACK.md](FEEDBACK.md) 提交。

图例：**设计如此** = 有意为之，不会改；**暂不支持** = 以后可能加；**渲染器限制** = 不是本项目的锅。

---

## A. 看起来像 bug，其实是设计如此

### A1. `three_line` 三线表没有竖线

默认表格样式只有顶线、表头下线、表底线，**没有竖线**——三线表就是这么定义的。

- **怎么办**：要竖线就显式设 `[table] style = "grid"`；完全不要框线用 `"none"`；
  要自定义逐边线型/粗细/颜色用 `style = "custom"` + `edges` / `line_size` / `line_color`
  （见 [docs/config.md](docs/config.md)）。行间横线用 `row_lines`；斜线表头用
  `[[diag:右上;左下]]`（仅单元格内）。
- config 没写 `[table] style` 时，构建会向 stderr 打一次提醒（warn 级），告诉你默认用了三线表。

### A2. 标题会自动编号，手写序号会重复

`#` / `##` **默认自动编号**（H1 → `1`、H2 → `1.1`）。所以 `# 1 概述` 会显示成 `1 1 概述`。

- **怎么办**：要么去掉手写序号，要么 `[document] heading_numbering = false`。
- 关掉编号**不影响**目录域与导航窗格（`outlineLvl` 保留）。

### A3. 标题有缩进，一级标题不贴左

多级编号**自带缩进**（`left=720 twips` + `hanging=360`），这是 Word 多级列表的默认行为。

- **怎么办**：`[document] heading_indent = false` 取消缩进；
  `heading_indent.left = "1cm"` 自定义；`leftChars = 200` 按字符；
  `[styles.heading1] indent = false` 只改某一级。

### A4. `---` 是一段带下边框的空段落

不是插入一串破折号字符，而是「空段落 + 下边框」。所以：

- 在 Word 里选中它、想删掉时，删的是**一个空段落**；
- 复制到别的软件里可能变成空白而不是横线。
- 样式可配：`[document] hr.style` / `hr.color` / `hr.size`。

### A5. 扁平键不会被读取（早期 HTML 后端的写法）

本项目只产出 Word，键名用**点号嵌套键**（`font.bold` / `font.color` / `font.name`）。

- 写扁平键（`font_weight` / `color` / `font_family` / `font_size`）**不会报错，
  但也不会生效**——没有后端再去读它。移除 HTML 后端后，这是最容易误用的一处。
- **怎么办**：统一用点号键；`docgen dump-styles -c config.toml` 能看到实际读到的值。

### A6. `level = "none"` 会连正常输出一起吞掉

`[output] level = "none"` 是**完全静默**（结果也不打印），只保留退出码。
日常安静模式请用 `-q`（只收诊断、结果照常）。

### A7. 代码块语言变体要写全名

`[code_block.python]` 生效，但语言名来自围栏标记；写错语言名会**静默不生效**。

- **怎么办**：`docgen dump-styles -c config.toml` 看注册了哪些变体。

### A8. `cover = true` 不会自己产生封面内容

`cover` 只表示「这一节页面垂直居中」，不会把正文挪进封面节。

- 配了 `[[sections]]` 但正文里**没写 `[[sectionbreak]]`** 时，所有内容落进最后一节，
  前面的节只有空页——看起来像「一页空白封面」。
- **怎么办**：封面内容 → 一行 `[[sectionbreak]]` → 正文。见
  [docs/word.md](docs/word.md) 的「分节 / 页码 / 页眉页脚」。

### A9. `[document] alignment` 会连标题一起对齐

`alignment` 是**默认值**，`[styles.body]` / `[styles.headingN]` 可覆盖。
想「标题居中、正文左对齐」就显式写正文那一条，不要只设 `[document]`。

---

## B. 暂不支持

| # | 限制 | 说明 |
|---|---|---|
| B1 | **公式图片回退需可选依赖** | 默认仍走 OMML（需 Word 的 `MML2OMML.XSL`）；`[math] fallback = "image"` 时用 matplotlib mathtext 渲染 PNG（需安装 matplotlib，公式不可编辑） |
| B2 | **不生成修订/批注** | 只输出最终排版 |
| B3 | **预设库有限** | 已支持 `minimal|report|paper|thesis`，以及 `thesis-engineering`（分类号/UDC/装订线/奇偶页页码外侧）与 `thesis-humanities`（单一页眉、居中页码）；具体学校模板仍需在其上微调 |
| B4 | **无 `docgen format`** | 不提供源码格式化 |
| B5 | **视觉回归仅 Windows 本地** | `tests/visual/` 用 Word→PDF→PNG 对比基线，需要 Word + pdftoppm + ImageMagick；非 Windows 平台自动 skip，视觉验收仍以 Word 人工看为准 |
| B6 | **脚注不支持嵌套** | `[[fn:...]]` 支持行内样式、代码、公式、`[[ref:]]`、超链接、图片（关系项复制到 footnotes rels）；嵌套脚注/尾注报 `E5001` |
| B7 | **GFM 表格单元格只能行内** | 普通 Markdown 表格单元格只支持行内内容；需要块级内容（段落/标题/列表/公式/代码/图片/嵌套表格/`[[style:...]]`）时用 `tablegrid`，嵌套表格按单元格宽度缩放。单元格内不支持分隔线（裸 `______` / `---`）、分页、分节、目录、题注，报 `E4001`。 |
| B8 | **上标/下标字号靠 Word** | `w:vertAlign` 自带缩放；`[styles.sup]` 的字号只在显式 `[文字]{.sup}` 写法上完全可控 |
| B9 | **图片只读本地文件** | 支持 png/jpg/jpeg/gif/svg/webp/bmp；不支持远程 URL 下载 |
| B10 | **无文本框、无艺术字** | 分栏由 `[[sections]] page.columns` 支持；文本框/艺术字明确不做 |
| B11 | **PDF 依赖外部引擎，且不保证与 docx 逐像素一致** | 现在支持 `docgen build --pdf`（或 `[pdf] enabled = true`）：优先 Word（Windows），其次 `soffice`；都没有报 `E5005`。但 PDF 由该引擎自己排版，LibreOffice 实测会忽略右页边距，**版式验收仍以 Word 为准**。`[pdf] font_check` 可用 `pdffonts` 检查未嵌入字体（无该工具时跳过） |
| B12 | **无 HTML 输出** | 早期有一个 HTML 参照后端，已移除（维护成本高、需求少）。现在只产出 Word |
| B13 | **`PAGE` / `TOC` / `PAGEREF` 域默认仍需查看器更新** | 题注（`SEQ`）与交叉引用（`REF`）的缓存值已烘焙成真实编号；页码与目录条目取决于分页，渲染期算不出来。Word 会按 `updateFields` 自己更新；WPS 预览 / 网页版等不更新，显示占位值（页码 1、目录占位文字、清单页码 1）。需要预制时用 `docgen build --bake-fields`（Windows + Word，会启动 Word 并保存 docx，较慢） |
| B14 | **图注/表注按位置生效，不自动纠正顺序** | 图注用 `\begin{note}`（紧跟图题=整图注、子图内=图元注、表后=表注）；表题写在表格**上方**且 `kind=table` 时自动 `keepNext` 与表同页。写在表格下方或顺序写错时不会自动绑定。`docgen check --strict` 会提示位置可疑的 `\begin{note}`（`E4002`），但仍不自动纠正。 |
| B16 | **插入外部文件内容（内容 include）** | 已按「DFM 片段」方向实现：正文独立一行 `[[include:相对路径]]`，递归展开、循环检测、逐文件错误定位；相对路径按被包含文件解析（图片相对路径改写为主输入目录）。<br>整块 `w:altChunk` 方向不做（LibreOffice/预览不认）。`tablegrid` 单元格内已支持（受限块类型）。 |
| B17 | **文献引用只做两种制式的常见子集** | 顺序编码制（GB/T 7714，数字）与著者-出版年制（`citation_style = "author-year"`，APA 子集：正文 `(作者, 年)`、条目按作者+年排序）。同作者同年自动加 `a`/`b`。**不做** BibTeX 完整语法、CSL 全风格引擎、Word 原生 `CITATION`/`BIBLIOGRAPHY` 域；作者缩写/有效位数等细节由作者保证 |
| B18 | **输入编码只兜底 UTF-8 / GB18030** | DFM / config / 文献库按「UTF-8（含 BOM）→ GB18030」解码（best effort，兼容 GBK/GB2312）。其它编码（Big5、Shift-JIS、无 BOM 的 UTF-16 等）会报 `E5001` 并提示另存为 UTF-8；产物 `.docx` 始终 UTF-8 |
| B19 | **目录条目样式（TOC 1..9）不可由 config 预置** | Word 更新目录时会把内置 `TOC 1..9` 样式重置为默认值（实测：预置的字体/段距更新后丢失）。目录**级别**可用 `[toc] levels` 控制；条目样式需在 Word 里更新目录后手动调整 |
| B20 | **多行公式是近似对齐** | `aligned` / `align` / `gathered` 会转成 `array` 矩阵（`m:m`），避免 `&` 进入公式文本；列边界对齐，但不是 TeX 的等号严格对齐 |
| B21 | **`--watch` 只监视文件，不按目录监视** | 监视集 = 输入文件 + config + 文献库 + 已解析到的 include + 正文引用的本地图片（不存在也算，创建即触发）；不按目录 mtime 监视（输出 docx 常与源文件同目录，目录变化会自激重建）。首次构建因 include 缺失而失败时，该路径还没被解析到，补上文件后需保存一次输入文件 |

---

## C. 渲染器 / 环境限制（不是本项目的锅）

### C1. 用 LibreOffice 预览时右边距看起来没了

bundled LibreOffice 渲染 `.docx` 时会**忽略右页边距**，正文/表格看起来排到页面右边界外。
已用纯 python-docx 最小对照文档证实是渲染器局限。

- **怎么办**：以 **Word** 打开为准。权威视觉核对：Word 导出 PDF 后再看。

### C2. 缺字体会提示

Word 打开时可能提示缺少某个字体（例如 `Courier`）。

- 项目已尽量裁掉不用的宏样式并登记字体表；若仍提示，装对应字体即可，**不影响排版结果**。

### C3. 公式需要 Word 参与

公式走 `LaTeX → MathML → (MML2OMML.XSL) → OMML`。非 Word 环境（如纯 LibreOffice、
某些预览器）可能显示不出公式。**Word 里正常**。

---

## D. 质量与工程现状

| 项 | 现状 |
|---|---|
| 测试 | 全绿，覆盖率 **≈89%**（门槛 70%）；具体条数会随开发变化，跑 `pytest` 看当前值 |
| 静态检查 | `ruff check` / `ruff format --check` / `mypy --strict` 全绿 |
| OOXML 合法性 | 用**官方 ECMA-376 XSD** 校验产出（`tests/schemas/`），能抓出「Word 静默忽略」的错误 | |
| 平台 | 主要在 **Windows** 上开发验证；Linux/macOS 未实测 |
| 网络 | 装依赖用 `uv sync --frozen`，或 `scripts/` 下的 setup 入口；脚本内置清华/阿里云镜像与 PyPI 候选，也可传 `--index` / `--proxy` 指定源。 |
| 版本 | 测试版，**接口与 config 键可能变**；不保证向后兼容 |

---

## E. 提交反馈前请先排除这几种

1. **样式改了没反应** → 先看 A5（两个后端键名不同），再 `dump-styles`。
2. **某个语法没被识别** → `dump-ir` 看 IR，再查 [docs/dfm.md](docs/dfm.md) 是否在支持子集内。
3. **Word 提示修复/字体** → 看 C2；先用 Word（不是 LibreOffice）复核。
4. **公式不显示** → 看 C3 / B2，确认环境里有 Word。
5. **表格没竖线** → 看 A1，这是三线表的定义。
6. **标题编号重复/有缩进** → 看 A2 / A3。

排除了以上仍不对，那大概率是真问题——请按 [FEEDBACK.md](FEEDBACK.md) 提交。
