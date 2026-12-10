# DocGen 快速上手（测试版）

> 面向**拿到源码包试用的同学**。目标：15 分钟内从零到打出第一份 `.docx`。
> 本项目是「纯文本 + 样式表 → Word 文档」的排版编译器，**不要求安装到系统**，
> 也不需要 PyPI / wheel。

---

## 0. 一句话说明它能干什么

写两个纯文本文件：

- `content.md` —— 正文（DFM 子集，类似 Markdown）
- `config.toml` —— 样式表（字体、字号、颜色、标题编号、表格样式……）

最省事是先生成脚手架：

```bash
docgen init demo              # 生成 demo/config.toml + demo/content.md
cd demo && docgen build content.md -c config.toml -o out.docx
docgen init report --preset report   # 课程报告骨架
docgen init paper  --preset paper    # 期刊/会议短文骨架
docgen init thesis --preset thesis                # 学位论文骨架：封面 + 摘要 + 目录 + 绪论
docgen init eng    --preset thesis-engineering    # 理工科：分类号/UDC/装订线/页码外侧
docgen init hum    --preset thesis-humanities     # 文科：单页眉/居中页码
```

然后：

```bash
docgen build content.md -c config.toml -o out.docx
```

得到一份**样式全部来自 config** 的 Word 文档。

---

## 1. 准备环境（二选一）

**要求**：Python ≥ 3.11（推荐 3.12）。

### 方式 A：一键装（推荐，会自动挑可用软件源）

**按你的终端挑一行**（三个入口做同一件事）：

```bash
cd docgen-*-src

bash scripts/setup.sh --dev           # Git Bash / macOS / Linux
# 或（PowerShell 7）
pwsh scripts/setup.ps1 --dev
# 或（Windows PowerShell 5.1，Win10/11 自带，参数一样）
powershell -File scripts\setup.ps1 --dev
# 或（Windows cmd）
scripts\setup.cmd --dev
```

只跑不开发的话去掉 `--dev`（它只是多装 pytest / ruff / mypy）。

公式图片兜底是可选依赖：`pip install "docgen[math-image]"`（安装 matplotlib）。

脚本内置清华/阿里云镜像与官方 PyPI 候选，逐个 `uv sync --frozen` 尝试，成功即停；
无需自行查找镜像源。网络受限时也可显式指定（`setup` 换成你那个入口）：

> ```bash
> bash scripts/setup.sh --dev --index <索引URL>
> bash scripts/setup.sh --dev --index <索引URL> --proxy <代理URL>
> ```

> 脚本用 `--frozen`，**不会改动 `uv.lock`**——否则换源同步会把锁文件里所有 URL
> 换成该源。手动跑 `uv sync` 时也建议加 `--frozen`。

> 三个入口参数一致（`--dev` / `--index` / `--proxy`）；PowerShell 版也接受
> `-Dev` / `-Index` / `-Proxy`。

### 方式 B：用标准 venv + pip

```bash
cd docgen-*-src
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows
# source .venv/bin/activate          # macOS/Linux
pip install -e ".[dev]"
# 网络受限时换源： pip install -e ".[dev]" -i <索引URL>
```

> 方式 A 需要先有 `uv`：
> `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`（Windows）或
> `curl -LsSf https://astral.sh/uv/install.sh | sh`（macOS/Linux）。
> 不想装 uv 就直接用方式 B。

### 验证装好了

```bash
uv run docgen --help          # 用方式 A
# 或（已激活 venv）
docgen --help
```

应该看到 5 个子命令：`dump-ir`、`build`、`dump-styles`、`check`、`bug-report`。

---

## 2. 第一份文档（3 分钟）

用仓库自带的示例，先看效果：

```bash
uv run docgen build examples/features/content.md \
  -c examples/features/config.toml \
  -o my-first.docx
```

打开 `my-first.docx`。这个示例把**大多数特性**都塞进去了，可以当参照物。

再自己写一份最小文档：

`content.md`

```markdown
# 我的第一份文档

这是一段正文，样式由 config 决定。可以**加粗**、*斜体*、`行内代码`。

## 小节

- 列表项一
- 列表项二

| 表头 A | 表头 B |
| --- | --- |
| 1 | 2 |

公式：$E = mc^2$

脚注示例[[fn:这是一条脚注]]。
```

`config.toml`

```toml
config_version = "0.1"

[document]
font.name = "宋体"
font.size = "11pt"
line_spacing = 1.5

[styles.strong]
font.bold = true

[table]
style = "three_line"     # three_line（默认）/ grid / none
```

```bash
uv run docgen check content.md -c config.toml   # 先校验，再构建
uv run docgen build content.md -c config.toml -o out.docx
```

---

## 3. 五个命令

| 命令 | 用途 |
|---|---|
| `docgen check <in.md> -c <cfg>` | 校验内容与 config（样式引用、图片路径）。`--strict` 追加诊断；`--json` 输出结构化错误；`--fix` 自动修可证明安全的路径问题 |
| `docgen build <in.md> -c <cfg> -o <out>` | 生成 `.docx`（Word 文档，可继续编辑）；`--bake-fields` 用 Word 预填目录/页码（需 Word） |
| `docgen dump-ir <in.md>` | 打印解析出的 IR（带源行号），**排查解析问题第一步** |
| `docgen dump-styles -c <cfg>` | 打印展开后的样式表（继承/`@ref` 都解析完），**排查样式没生效第一步** |
| `docgen bug-report --output r.txt` | 打包环境 + config 摘要，反馈问题时附上这个文件 |

写作时不想反复手敲命令：在 `build` 后加 `--watch`，保存源文件（或 config / include / 文献库 /
图片）即自动重建；输出被 Word 占用时关闭后自动重试，`Ctrl+C` 退出（退出码 `130`）。
轮询间隔用 `--watch-interval 1` 调大。

**退出码**：`0` 成功 / `1` 内容错误 / `2` 配置或文件错误。

---

## 4. 排查问题的固定顺序

样式「改了没反应」是最高频的问题，按这个顺序查：

1. **`dump-ir`** —— 语法有没有被正确识别？（比如 `**粗体**` 是否解析成了 `Styled`)
2. **`dump-styles`** —— 值有没有正确展开？（`based_on` 继承、`@ref` 引用都在这步解析）
3. **键名要用 Word 那一套**：点号嵌套键（`font.bold` / `font.color` / `font.name`）。
   扁平键（`font_weight` / `color`）是早期 HTML 后端的写法，**已移除**——
   写了不会报错，但也不会生效（目前也没有对应后端去读它）。
4. **内置样式名**：`**粗体**` 用的是 `strong`，不是你自己起的名字。
   可引用名：`strong` / `em` / `strike` / `sup` / `sub`（想改名用 `[inline]` 映射）。

---

## 5. 输出与日志（可选）

```toml
[output]
level = "warn"          # 终端：log | warn(默认) | err | none
logfile = ""            # 空 = 关闭；填路径则覆盖写，尾部含退出码
logfile_level = "log"   # 文件级别，独立于终端（通常更详细）
```

```bash
uv run docgen -v build content.md -c config.toml -o out.docx     # 终端详细
uv run docgen -q build content.md -c config.toml -o out.docx     # 终端只出错误
uv run docgen -v --logfile run.log build content.md -c config.toml
```

- **结果走 stdout，诊断走 stderr**（`--json` 时 stdout 只有 JSON）。
- `-q` 只收诊断、结果照常；`level = "none"` 则**完全静默**（只留退出码）。

---

## 6. 跑测试（想改代码的话）

```bash
uv run pytest                       # 全部测试，含 70% 覆盖率门槛
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

> 依赖同步建议始终带 `--frozen`：不带它的话，换个软件源会把 `uv.lock` 里
> 所有 URL 改写成那个源。`--frozen` 仍会按 `--index` 去镜像下载，只是不动锁文件。

---

## 7. 下一步看什么

| 想了解 | 看 |
|---|---|
| DFM 语法子集与冲突规则 | [docs/dfm.md](docs/dfm.md) |
| config 全部键与继承规则 | [docs/config.md](docs/config.md) |
| IR 节点与不变量 | [docs/ir.md](docs/ir.md) |
| Word/OOXML 的坑与实现细节 | [docs/word.md](docs/word.md) |
| **已知限制（务必先看）** | [LIMITATIONS.md](LIMITATIONS.md) |
| **反馈模板** | [FEEDBACK.md](FEEDBACK.md) |
| 可运行示例 | [examples/](examples/README.md) |

---

## 8. 遇到问题怎么办

1. 先看 [LIMITATIONS.md](LIMITATIONS.md) —— 很多「像 bug」的行为是**已知限制**或**设计如此**。
2. 按 [FEEDBACK.md](FEEDBACK.md) 的模板提反馈，**附上 `docgen bug-report` 的产物**。
3. 临时绕过：`docgen -v`（看详细日志）、`docgen dump-ir` / `dump-styles`（定位在解析还是样式）。
