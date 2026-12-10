# 协议与兼容性

> 状态：1.0 候选稿。当前版本 `0.1.0b2`（测试版）；本文所列承诺在 `1.0.0` 发布时生效，
> 1.0 前仍可能调整。
>
> 规范性文档：[`dfm.md`](dfm.md)（语法）、[`config.md`](config.md)（配置）、
> [`ir.md`](ir.md)（IR）、[`manual.md`](manual.md)（语义与默认值）、
> [`word.md`](word.md)（OOXML 与 Word 行为）。本文只定义**哪些算契约、如何变更**，
> 不重复字段细节。

## 1. 稳定性分级

| 级别 | 范围 | 承诺 |
|---|---|---|
| **稳定** | 已文档化的 DFM 语法、config 键、CLI 命令/参数/退出码、错误码、诊断码、`check --json` 字段、`include` 语义、表格语法、`config_version` 语义 | 同一 major 内不破坏；破坏性变更只进新 major |
| **增量** | 新 DFM 标记/属性、新 config 键、新 CLI 子命令/参数、新错误码/诊断码、新预设 | 允许新增；已有输入的默认行为与产出语义不变 |
| **内部** | Python 模块/函数/常量/类签名、`dump-ir` 文本、日志措辞、临时文件/缓存、母版 docx 的内部 XML、CLI 帮助文本排版 | 不承诺；可能随版本变化 |

「默认行为不变」指：同一输入 + 同一 config 在 1.x 内的**文档语义**不变；不承诺
docx 二进制逐字节一致，也不承诺不同 Word/LibreOffice 版本的视觉效果完全一致。

## 2. 版本与弃用

- **包版本**（`pyproject.toml`）遵循语义化版本；`1.0.0` 起承诺兼容，`0.x` 不承诺。
- **`config_version` 独立于包版本**：当前必须为 `0.1`；只有配置语义发生破坏性变化时才递增。
  旧程序读到更高的 `config_version` 报 `E5001`，不猜测、不降级。
- **弃用流程**：标记为弃用的键/参数/标记至少保留 1 个 minor；运行时输出 `[warn]`；
  `CHANGELOG` 记入「弃用」；下一个 major 移除。
- **破坏性变更**只进 major。安全或数据损坏修复可例外，但必须在 `CHANGELOG` 写明影响与迁移方式。

## 3. CLI 契约

| 命令 | 作用 |
|---|---|
| `build` | DFM + config → `.docx`；可多个输入按参数顺序拼接 |
| `check` | 校验内容、config、图片与样式引用；`--strict` 追加诊断 |
| `init` | 生成 config + 示例内容；预设 `minimal` / `report` / `paper` / `thesis` / `thesis-engineering` / `thesis-humanities` |
| `dump-ir` | 输出解析后的 IR（调试用） |
| `dump-styles` | 输出展开后的样式表；`--raw` 保留 `based_on` / `@ref` |
| `stats` | 统计字数与图表数量；`--json` 输出结构化结果 |
| `bug-report` | 打包环境、版本与 config 摘要，便于反馈 |

**公共参数**：`-c/--config`、`-o/--output`、`-q/--quiet`、`-v/--verbose`、
`--logfile`；`check` 另有 `--json`、`--strict`、`--fix`、`--refs`、`--blind`、`--var`；
`build` 另有 `--blind`、`--var`、`--refs`、`--pdf`、`--no-pdf`、`--pdf-engine`、
`--bake-fields`、`--watch`、`--watch-interval`。

**退出码**

| 码 | 含义 |
|---|---|
| `0` | 成功 |
| `1` | 内容错误（语法、样式引用、图片缺失、诊断升级等） |
| `2` | 用法 / config / 文件错误（文件不存在、编码、`config_version` 不符、继承环等） |
| `3` | 环境 / 外部工具错误（PDF 引擎、Word 自动化） |
| `130` | `build --watch` 被 Ctrl+C 中断 |

**输出分流**

- **stdout** 只放结果（`check` 的 `OK` / JSON、`stats` 报告、`dump-*` 内容）；
- **stderr** 放日志/警告/错误；`-q` / `-v` / `--logfile` 只影响终端或日志文件，**不改退出码**；
- `check --json` 的 stdout 只有 JSON，诊断不会混入。

`check --json` 结构（字段可增量增加）：

```json
{
  "ok": false,
  "strict": false,
  "errors": [
    {"file": "input.md", "line": 3, "col": 0, "code": "E1003", "message": "引用了不存在的样式: nope"}
  ]
}
```

**行为契约**

- `build --watch`：源文件、config、include 目标、正文引用的本地图片变化时重建；内容错误不退出；
  docx 被 Word 占用时按 `0.5s → 10s` 退避重试；Ctrl+C 退出码 `130`。
- `check --fix`：只修正「修正后仍指向同一个已存在文件」的路径（分隔符、`./` 前缀、大小写，
  含 include 目标）；不修正文/样式名/引用标签；写回保留 BOM 与原换行风格，编码统一为 UTF-8；
  与 `--json` 互斥；修完继续校验。
- `--pdf` / `--bake-fields` 失败不删除已生成的 docx；分别报 `E5005` / `E5006`，退出码 `3`。

## 4. DFM 语法

规范性定义见 [`dfm.md`](dfm.md)。契约要点：

- 块级：标题、段落、列表、代码围栏、`$$ … $$` 公式、表格（GFM 与 `tablegrid`）、
  `egin{名字}` 容器、独立一行的 `[[img:...]]` / `[[toc]]` / `[[pagebreak]]` /
  `[[bibliography]]` / `[[list:figures|tables]]` / `[[style:...]]`。
- 行内：`**strong**` / `*em*` / `~~strike~~` / 代码 / 链接 / `[文字]{.样式}` /
  `[[img:...]]` / `[[ref:...]]` / `[[cite:...]]` / `[[fn:...]]` / `[[var:...]]` /
  `$…$` / 上下标 / 硬换行。
- 硬规则：`egin` 必须独占一行；`egin`/`\end` 名字一致（否则 `E3002`）；
  未闭合报 `E3001`；代码块与公式内部不解析 DFM 标记。
- `tablegrid` 单元格可放段落/标题/列表/公式/代码/图片/嵌套表格/`[[style:...]]`；
  分隔线、分页、分节、目录、题注等块在单元格内报 `E4001`。
- `[[...]]` 是保留命名空间：新增标记不得与既有语义冲突；未文档化的标记不承诺行为。

## 5. config 协议

规范性定义见 [`config.md`](config.md)。

- `config_version` 必须存在且等于 `0.1`；否则 `E5001`。
- 命名空间：`[document]`（全局符号）、`[styles.*]`（内容样式）、
  `[code_block]` / `[code_block.<lang>]`（代码块）；其余章节见 config.md。
- 点号键映射为嵌套表（`font.name`）；单位与默认值以文档为准。
- 单继承 `based_on`；`@ref` 取实际值；`for = false` 软删除；`include` 合并配置。
- **只有文档列出的键属于契约**；未列出的键当前不保证报错，其行为不承诺。
  1.0 前会评估是否对未知键收紧为 `E5001`（见 §10）。

## 6. IR 契约

规范性定义见 [`ir.md`](ir.md)。

- 块级节点：`Heading`、`Paragraph`、`ListBlock`、`CodeBlock`、`Formula`、
  `ImageBlock`、`ThematicBreak`、`StyleRule`、`PageBreak`、`NamedBlock`、`Toc`、
  `SectionBreak`、`BlockQuote`、`Table`、`Bibliography`、`CaptionList`。
- 行内节点：`Text`、`Styled`、`Code`、`Math`、`Link`、`Image`、`Break`、
  `Ref`、`Footnote`、`Endnote` 等（见 ir.md）。
- 不变量：全部 `frozen` dataclass；块级节点带 `source_line`；IR 只表达语义，
  不写颜色/字号/字体；视觉属性只来自 config。
- **Python API 是内部接口**：模块路径、函数签名、类属性不承诺；`dump-ir` 文本
  是调试输出，不承诺机器可解析。IR 节点与字段的**语义**属于稳定契约。

## 7. 错误码与诊断

错误码表以 [`manual.md` §13](manual.md) 为准；当前集合：

`E1001` 继承环 · `E1002` 继承深度 · `E1003` 样式/映射缺失 · `E2001` 未知语言 ·
`E2010` keywords 非法 · `E3001` 标记未闭合 · `E3002` begin/end 名字不一致 ·
`E4001` 语法错误 · `E4002` 图注/表注位置可疑 · `E5001` config/母版/版本 ·
`E5002` 数学转换 · `E5003` 分节配置 · `E5004` 编号/引用目标 ·
`E5005` PDF · `E5006` Word 自动化。

- 错误码**不复用**；新增错误码属于增量变更，不改变既有码的含义。
- `ContentError` 字段：`file` / `line` / `col` / `code` / `message`。
- `check --strict` 追加诊断：`E2001`、`E3001`、`E4001`（围栏未配对）；
  `E4002` 为图注/表注位置诊断。
- 退出码映射见 §3；`E5005` / `E5006` 属于环境错误（退出码 3），其余 `E5xxx` 配置错误（2）。

## 8. 扩展点

- `[aliases]`：块名别名；`egin{别名}` 与原名等价。
- `[inline]`：语义名（strong/em/…）→ 实际样式名；缺失目标报 `E1003`。
- `[styles.*]`：任意自定义样式，供 `[文字]{.样式}`、`[[style:样式]]` 使用。
- `init --preset`：内置脚手架；预设内容可随版本演进，不属于输出契约。
- 不提供插件、脚本执行或第三方后端注册；新增扩展点需按 §2 的版本流程引入。

## 9. 1.0 冻结清单

发布 `1.0.0` 前逐项确认：

- [ ] 全部文档化的 DFM 标记、config 键、CLI 参数有测试或示例覆盖；
- [ ] 错误码表与退出码映射完整，且与实现一致；
- [ ] `config_version = "0.1"` 的语义冻结；若需变更，先升 `config_version`；
- [ ] `check --json` 字段冻结（允许增量字段）；
- [ ] 弃用流程写入文档，且当前无未处理的弃用项；
- [ ] `CHANGELOG` 的 `[1.0.0]` 条目列出全部破坏性变更与迁移方式；
- [ ] 产品名 / 发行名 / 发布渠道已确定（见 §10）；
- [ ] 打 tag 前全量测试、WSL/CI 与构建通过。

## 10. 待定事项

以下不阻塞本契约，但需在 1.0 前定稿：

- **产品名与发行名**：CLI/包更名与 PyPI 发行名（`wordgen` 已被占用）；
- **发布渠道**：GitHub Release 与/或 PyPI；
- **未知 config 键**：是否在 1.0 收紧为 `E5001`（当前不报错）；
- **tag / release 流程**：版本号单一来源、tag 保护、release notes 模板。
