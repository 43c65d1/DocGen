# 第三方软件与许可

本项目以 **MIT** 许可发布（见 [LICENSE](LICENSE)）。运行、构建与开发依赖的
第三方软件不随本项目源码分发，由 `uv sync` / pip 按需安装，各自保留原有许可。
下表以 `pyproject.toml` 与 `uv.lock` 为准；升级依赖时同步更新本文件。

## 运行时依赖

| 包 | 版本约束 | 许可 | 用途 |
|---|---|---|---|
| [markdown-it-py](https://github.com/executablebooks/markdown-it-py) | `>=3.0` | MIT | Markdown / DFM 解析 |
| [python-docx](https://github.com/python-openxml/python-docx) | `>=1.1` | MIT | `.docx` 读写 |
| [lxml](https://lxml.de/) | `>=5.0` | BSD-3-Clause | OOXML / XML 处理 |
| [latex2mathml](https://github.com/roniemartinez/latex2mathml) | `>=3.0` | MIT | LaTeX → MathML |
| [matplotlib](https://matplotlib.org/) | `>=3.8` | PSF-based（Matplotlib License） | 可选 extra `math-image`：公式图片兜底 |

## 开发 / 构建依赖

| 包 | 版本约束 | 许可 | 用途 |
|---|---|---|---|
| [setuptools](https://github.com/pypa/setuptools) | `>=77` | MIT | 构建后端 |
| [pytest](https://pytest.org/) | `>=8` | MIT | 测试 |
| [pytest-cov](https://github.com/pytest-dev/pytest-cov) | `>=5` | MIT | 覆盖率 |
| [ruff](https://github.com/astral-sh/ruff) | `>=0.5` | MIT | lint / 格式化 |
| [mypy](https://github.com/python/mypy) | `>=1.10` | MIT | 类型检查 |

## 不随本项目分发的系统组件

- **MML2OMML.XSL**：由 Microsoft Office / LibreOffice 自带。本项目只从系统路径
  （或 `DOCGEN_MML2OMML` / `[math] xsl`）读取，不复制、不分发；其使用受随附许可约束。
- **Microsoft Word / LibreOffice**：`--pdf`、`--bake-fields` 等可选功能通过 COM /
  命令行调用本机安装的软件，不随本项目分发。

## 兼容性说明

- 上述运行时与开发依赖均为 MIT / BSD-3-Clause / PSF 系宽松许可，与本项目 MIT 兼容。
- 若后续引入 GPL / AGPL 等 copyleft 依赖，需要单独评估并在本文件记录。
