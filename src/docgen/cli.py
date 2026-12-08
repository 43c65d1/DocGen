"""DocGen 命令行入口（手册 §10）。

退出码约定：

- ``0`` 成功
- ``1`` 内容错误（``DocGenError``）
- ``2`` 配置 / 文件错误（文件不存在、非法编码、未实现的子命令）
- ``130`` 被 Ctrl+C 中断（``build --watch`` 主要靠它退出）

依赖方向：``cli -> parser -> ir``，CLI 不直接碰渲染细节。

输出约定（见 :mod:`docgen.output`）：

- **结果走 stdout**（``output.results``），诊断走 stderr（``log``/``warn``/``error``）。
  ``check --json`` 时 stdout 只有 JSON，任何提示都不会混进去。
- 日志级别是**阈值**：``log`` < ``warn``(默认) < ``err``；``none`` 静默打印，
  但**退出码照常返回**。
- ``-q/--quiet`` → 终端阈值 ``err``；``-v/--verbose`` → ``log``；
  ``--logfile PATH`` → 覆盖 ``[output] logfile``。三者**只影响终端**，
  文件内的 ``logfile_level`` 不受影响。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from datetime import datetime
from pathlib import Path

from .aliases import block_aliases, use_block_aliases
from .bake import refresh_fields
from .bibliography import resolve_refs_path
from .blind import apply_blind, blind_names, blind_settings
from .config import Config, build_style_tree, load_config, render_table
from .diagnostics import with_diagnostics
from .encoding import decode_text
from .errors import E_CONFIG, E_OFFICE, E_PDF, DocGenError
from .fixers import PathFix, apply_fixes
from .include import expand_includes
from .init import PRESETS, init_project
from .ir import BlockNode, ImageBlock
from .ir import Image as ImageNode
from .ir import Table as TableBlock
from .normalize import normalize_text
from .output import DEFAULT_FILE_LEVEL, SECRET_HINTS, Output
from .parser.dfm import parse_dfm
from .render.docx import render_docx
from .stats import collect_stats, format_report, walk_nodes
from .validate import ContentError, validate_content
from .vars import apply_vars, parse_var_overrides, var_values
from .watch import DEFAULT_INTERVAL, BuildOutcome, watch

EXIT_OK = 0
EXIT_CONTENT_ERROR = 1
EXIT_CONFIG_ERROR = 2
EXIT_ENV_ERROR = 3  # 环境/外部工具错误（如 PDF 引擎缺失或转换失败）

#: 回退版本号（包未安装时用）。改版本请改 pyproject.toml——这里是兜底，
#: 两者一致性由 tests/test_release.py::test_version_matches_pyproject 守住。
VERSION = "0.1.0b2"


def version_string() -> str:
    """版本号：**以已安装包的元数据为准**（``pyproject.toml`` 是唯一真源）。

    直接跑源码时包可能没安装，此时回退到模块常量——
    两处漂移的风险由测试 ``test_version_matches_pyproject`` 兜住。
    """
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("docgen")
    except PackageNotFoundError:  # pragma: no cover - 仅未安装时走到
        return VERSION


__all__ = ["main", "version_string"]

#: 当前运行的输出对象。命令函数共用它，避免把 output 一路传参。
_OUTPUT = Output()

#: 表格默认样式提示（需求指定文案）
TABLE_DEFAULT_HINT = '表格使用默认三线表样式。如需网格：style = "grid"；无框线：style = "none"。'


def _read_source(path: Path) -> str:
    """读入 DFM 源文件并做输入规范化。"""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise DocGenError(E_CONFIG, f"文件不存在: {path}") from None
    except IsADirectoryError:
        raise DocGenError(E_CONFIG, f"不是文件: {path}") from None
    except OSError as exc:
        raise DocGenError(E_CONFIG, f"无法读取文件: {path}: {exc}") from None

    return normalize_text(decode_text(raw, path=str(path)))


def _parse_sources(
    paths: list[Path],
    *,
    base: Path,
    blind: bool = False,
    placeholder: str = "***",
    names: tuple[str, ...] = (),
    values: dict[str, str] | None = None,
) -> tuple[list[BlockNode], list[tuple[Path, list[BlockNode]]]]:
    """解析多个 DFM 文件、展开 include，再按盲审模式过滤条件内容。"""
    combined: list[BlockNode] = []
    parsed: list[tuple[Path, list[BlockNode]]] = []
    for path in paths:
        blocks, files = expand_includes(path, root=base)
        _OUTPUT.log(f"展开 include: {path}（{len(files)} 个文件）")
        blocks = apply_vars(blocks, values or {})
        files = [(source, apply_vars(file_blocks, values or {})) for source, file_blocks in files]
        blocks = apply_blind(blocks, enabled=blind, placeholder=placeholder, names=names)
        files = [
            (
                source,
                apply_blind(file_blocks, enabled=blind, placeholder=placeholder, names=names),
            )
            for source, file_blocks in files
        ]
        parsed.extend(files)
        combined.extend(blocks)
    return combined, parsed


def _dump_ir(path: Path) -> list[BlockNode]:
    blocks = parse_dfm(_read_source(path))
    for block in blocks:
        _OUTPUT.results(str(block))
    return blocks


def _has_table(blocks: list[BlockNode]) -> bool:
    """块级里是否含表格（只看顶层与引用块内部，够用）。"""
    for block in blocks:
        if isinstance(block, TableBlock):
            return True
        nested = getattr(block, "content", None)
        if isinstance(nested, list) and _has_table(nested):
            return True
    return False


def _image_sources(blocks: list[BlockNode], base: Path) -> list[Path]:
    """正文引用的本地图片（行内图、表格与嵌套块里的图都算）。

    include 展开时图片路径已改写成相对主输入目录，所以统一按 ``base`` 解析。
    路径暂时不存在的也收进监视集：图片后来被创建时同样要触发重建。
    """
    found: list[Path] = []
    for node in walk_nodes(blocks):
        if not isinstance(node, (ImageNode, ImageBlock)):
            continue
        src = node.src.strip()
        if not src or "://" in src or src.startswith("data:"):
            continue
        path = Path(src)
        if path.is_absolute():
            continue
        found.append(base / path)
    return found


def _warn_table_default(config: Config, blocks: list[BlockNode]) -> None:
    """config 未声明 ``[table] style`` 且内容含表格 → 每次构建提示一次（warn 级）。

    显式声明过（哪怕声明成 ``three_line``）就不再提示——用户已经知道有这个开关。
    """
    if config.declares("table", "style"):
        return
    if not _has_table(blocks):
        return
    _OUTPUT.warn(TABLE_DEFAULT_HINT)


def _build(
    paths: list[Path],
    output: Path,
    config_path: Path | None = None,
    fmt: str | None = None,
    *,
    blind: bool = False,
    var_overrides: tuple[str, ...] = (),
    pdf: bool = False,
    no_pdf: bool = False,
    pdf_engine: str | None = None,
    refs: Path | None = None,
    bake_fields: bool = False,
) -> BuildOutcome:
    """DFM + config -> docx，可选再转 PDF。

    ``--pdf`` / ``[pdf] enabled = true`` 会在 docx 生成后调用
    :func:`docgen.pdf.convert`；``--no-pdf`` 优先级最高。
    PDF 失败时 docx **保留**，错误码 ``E5005``（退出码 3）。

    ``--bake-fields`` 在渲染后用 Word 刷新域缓存值（目录 / 页码 / 清单），
    需要 Windows + Microsoft Word；失败错误码 ``E5006``（退出码 3），docx 保留。

    ``--refs`` 指定文献库（``[[cite:...]]`` 用），也可在 config 里写
    ``[bibliography] file``。

    返回 :class:`docgen.watch.BuildOutcome`：除退出码外还带**本次构建读到的
    文件**（config、文献库、include），``--watch`` 用它决定监视哪些文件。
    输出文件被占用（Word 打开）时返回 ``retryable=True`` 而不抛错——单次构建
    下调用方照样按退出码 2 处理，轮询时则可以自动重试。
    """
    base = paths[0].parent
    config_file = config_path or (base / "config.toml")
    config = load_config(config_file)
    _OUTPUT.log(f"加载 config: {config_file}")
    _apply_output_config(config)
    blind_enabled, placeholder = blind_settings(config)
    names = blind_names(config)
    values = var_values(config, parse_var_overrides(var_overrides))
    if blind:
        blind_enabled = True
    with use_block_aliases(block_aliases(config)):
        blocks, parsed_files = _parse_sources(
            paths,
            base=base,
            blind=blind_enabled,
            placeholder=placeholder,
            names=names,
            values=values,
        )
    sources: list[Path] = [config_file]
    sources.extend(source for source, _ in parsed_files)
    sources.extend(_image_sources(blocks, base))
    refs_file = resolve_refs_path(config, base, refs)
    if refs_file is not None:
        sources.append(refs_file)
    _OUTPUT.log(f"解析完成: {len(blocks)} 个块级节点（{len(paths)} 个文件）")
    target = _resolve_format(fmt)
    _warn_table_default(config, blocks)

    # 逐文件校验（行号/文件归属正确），渲染时用同一 base_dir 合并
    errors: list[ContentError] = []
    for source_path, file_blocks in parsed_files:
        errors.extend(
            validate_content(file_blocks, config, source=source_path, base_dir=base, refs=refs)
        )
    if errors:
        for err in errors:
            _OUTPUT.error(str(err))
        return BuildOutcome(EXIT_CONTENT_ERROR, tuple(sources))
    _OUTPUT.log("内容校验通过")

    try:
        render_docx(blocks, config, output, base_dir=base, refs=refs)
    except PermissionError as exc:
        # 输出文件被占用（Word 打开）：交给调用方决定是重试还是报错退出
        return BuildOutcome(
            EXIT_CONFIG_ERROR,
            tuple(sources),
            retryable=True,
            message=(
                f"输出文件被占用，无法写入: {output}（{exc}）；"
                "关闭占用它的程序（如 Word）后会自动重试"
            ),
        )
    except OSError as exc:
        raise DocGenError(E_CONFIG, f"无法写入输出文件: {output}: {exc}") from None
    _OUTPUT.log(f"渲染完成: {output}")
    _OUTPUT.results(f"已生成 {output}（{target}，{len(blocks)} 个块级节点）")

    if bake_fields:
        refresh_fields(output)
        _OUTPUT.results(f"已刷新域缓存值: {output}（目录 / 页码 / 清单）")

    if _pdf_wanted(config, pdf=pdf, no_pdf=no_pdf):
        _write_pdf(output, config, engine=pdf_engine)
    return BuildOutcome(EXIT_OK, tuple(sources))


def _pdf_wanted(config: Config, *, pdf: bool, no_pdf: bool) -> bool:
    """PDF 开关优先级：``--no-pdf`` > ``--pdf`` > ``[pdf] enabled``。"""
    if no_pdf:
        return False
    if pdf:
        return True
    from .pdf import pdf_settings

    enabled, _, _ = pdf_settings(config)
    return enabled


def _write_pdf(output: Path, config: Config, *, engine: str | None) -> None:
    from .pdf import check_font_embedding, convert, pdf_font_check, pdf_settings

    _, configured_engine, timeout = pdf_settings(config)
    chosen = engine or configured_engine
    pdf_path = output.with_suffix(".pdf")
    result = convert(output, pdf_path, engine=chosen, timeout=timeout)
    _OUTPUT.results(f"已生成 {result.path}（PDF，引擎 {result.engine}）")
    mode = pdf_font_check(config)
    if mode == "off":
        return
    missing = check_font_embedding(result.path, mode=mode)
    if missing:
        _OUTPUT.warn(
            "PDF 有未嵌入字体（换机器/打印机可能显示异常）："
            + "、".join(sorted(set(missing)))
            + '（可用 [pdf] font_check = "off" 关闭检查）'
        )


def _watch_event(message: str) -> None:
    """``--watch`` 的事件（变化 / 失败 / 恢复）带墙钟时间，便于判断哪次输出最新。"""
    _OUTPUT.log(f"{datetime.now().astimezone():%H:%M:%S}  {message}")


def _build_watched(
    paths: list[Path],
    output: Path,
    config_path: Path | None,
    fmt: str | None,
    *,
    interval: float,
    blind: bool = False,
    var_overrides: tuple[str, ...] = (),
    pdf: bool = False,
    no_pdf: bool = False,
    pdf_engine: str | None = None,
    refs: Path | None = None,
    bake_fields: bool = False,
) -> int:
    """``--watch``：先构建一次，之后按 mtime 轮询重建，直到 Ctrl+C（退出码 130）。

    监视集 = 输入文件 + config + 文献库 + 本次构建读到的 include。构建失败
    **不退出**（内容错误等用户改、输出被占用按退避重试）——一次拼写错误就
    把监视器关掉，等于没有监视。
    """
    if interval <= 0:
        raise DocGenError(E_CONFIG, f"--watch-interval 必须大于 0，收到 {interval}")
    config_file = config_path or (paths[0].parent / "config.toml")

    def build() -> BuildOutcome:
        try:
            return _build(
                paths,
                output,
                config_path,
                fmt,
                blind=blind,
                var_overrides=var_overrides,
                pdf=pdf,
                no_pdf=no_pdf,
                pdf_engine=pdf_engine,
                refs=refs,
                bake_fields=bake_fields,
            )
        except DocGenError as exc:
            # 监视期间不退出：config 缺失、PDF 引擎报错都等用户改完文件再试
            _OUTPUT.error(str(exc))
            if exc.code == E_CONFIG:
                code = EXIT_CONFIG_ERROR
            elif exc.code in (E_PDF, E_OFFICE):
                code = EXIT_ENV_ERROR
            else:
                code = EXIT_CONTENT_ERROR
            return BuildOutcome(code)

    _OUTPUT.results(f"监视中：{len(paths)} 个输入文件（间隔 {interval:g}s，Ctrl+C 退出）")
    try:
        return watch([*paths, config_file], build, interval=interval, on_event=_watch_event)
    except KeyboardInterrupt:
        _OUTPUT.results("监视已停止")
        return 130


def _resolve_format(fmt: str | None) -> str:
    """输出格式：目前只有 docx。

    保留这个函数是为了让 ``--format`` 的**校验与报错**有唯一入口——
    传错值时给出明确信息，而不是静默产出别的东西。
    """
    if fmt:
        normalized = fmt.strip().lower()
        if normalized != "docx":
            raise DocGenError(E_CONFIG, f"不支持的输出格式: {fmt}（目前只支持 docx）")
        return normalized
    return "docx"


def _init(directory: Path, preset: str, force: bool = False) -> int:
    """生成预设脚手架；已有文件默认拒绝覆盖。"""
    written = init_project(directory, preset, force=force)
    for path in written:
        _OUTPUT.results(f"已生成 {path}")
    _OUTPUT.results(
        f"下一步: docgen build {directory / 'content.md'} -c {directory / 'config.toml'} -o output.docx"
    )
    return EXIT_OK


def _dump_styles(config_path: Path, raw: bool = False) -> None:
    config = load_config(config_path)
    table = config.raw if raw else build_style_tree(config)
    _OUTPUT.results(render_table(table).rstrip("\n"))


def _stats(
    path: Path,
    config_path: Path | None,
    as_json: bool = False,
    blind: bool = False,
    var_overrides: tuple[str, ...] = (),
) -> int:
    """统计字数与图表数量；口径见 :mod:`docgen.stats`。"""
    _OUTPUT.log(f"读取源文件: {path}")
    config = load_config(config_path or (path.parent / "config.toml"))
    _apply_output_config(config)
    blind_enabled, placeholder = blind_settings(config)
    names = blind_names(config)
    values = var_values(config, parse_var_overrides(var_overrides))
    if blind:
        blind_enabled = True
    with use_block_aliases(block_aliases(config)):
        blocks, _files = expand_includes(path)
    blocks = apply_vars(blocks, values)
    blocks = apply_blind(blocks, enabled=blind_enabled, placeholder=placeholder, names=names)
    stats = collect_stats(blocks)
    if as_json:
        _OUTPUT.results(json.dumps(stats.as_dict(), ensure_ascii=False, indent=2))
    else:
        _OUTPUT.results(format_report(stats))
    return EXIT_OK


def _fix_all(path: Path) -> list[PathFix]:
    """``check --fix`` 的两步：先修主文件，再修 include 目标（各自相对自己的目录）。

    先修主文件是为了让 include 路径本身先合法（反斜杠分隔符在 Linux 上会展开失败）；
    展开失败时只跳过 include，不阻止主文件的修正——正常校验随后会把错误报出来。
    """
    applied = apply_fixes(path)
    try:
        _blocks, files = expand_includes(path)
    except DocGenError as exc:
        _OUTPUT.log(f"跳过 include 目标修正: {exc}")
        return applied
    for source, _file_blocks in files:
        if source.resolve() == path.resolve():
            continue
        applied.extend(apply_fixes(source))
    return applied


def _check(
    path: Path,
    config_path: Path | None,
    as_json: bool = False,
    strict: bool = False,
    refs: Path | None = None,
    blind: bool = False,
    var_overrides: tuple[str, ...] = (),
    fix: bool = False,
) -> int:
    _OUTPUT.log(f"读取源文件: {path}")
    if fix and as_json:
        raise DocGenError(E_CONFIG, "--fix 与 --json 不能同时使用（--json 的 stdout 只允许 JSON）")
    if fix:
        applied = _fix_all(path)
        for item in applied:
            _OUTPUT.results(
                f"已修正 {item.file}:{item.line}: {item.reason}: {item.before} -> {item.after}"
            )
        if not applied:
            _OUTPUT.log("没有可自动修正的路径")
    config = load_config(config_path or (path.parent / "config.toml"))
    _OUTPUT.log(f"加载 config: {config_path or (path.parent / 'config.toml')}")
    _apply_output_config(config)
    blind_enabled, placeholder = blind_settings(config)
    names = blind_names(config)
    values = var_values(config, parse_var_overrides(var_overrides))
    if blind:
        blind_enabled = True
    with use_block_aliases(block_aliases(config)):
        blocks, files = expand_includes(path)
    blocks = apply_vars(blocks, values)
    files = [(source, apply_vars(file_blocks, values)) for source, file_blocks in files]
    blocks = apply_blind(blocks, enabled=blind_enabled, placeholder=placeholder, names=names)
    files = [
        (
            source,
            apply_blind(file_blocks, enabled=blind_enabled, placeholder=placeholder, names=names),
        )
        for source, file_blocks in files
    ]
    _OUTPUT.log(f"解析完成: {len(blocks)} 个块级节点（含 include 共 {len(files)} 个文件）")

    errors: list[ContentError] = []
    for source_path, file_blocks in files:
        if strict:
            file_text = _read_source(source_path)
            errors.extend(
                with_diagnostics(
                    file_text,
                    file_blocks,
                    config,
                    source=str(source_path),
                    base_dir=path.parent,
                    refs=refs,
                )
            )
        else:
            errors.extend(
                validate_content(
                    file_blocks, config, source=source_path, base_dir=path.parent, refs=refs
                )
            )

    _OUTPUT.log(f"校验完成: {len(errors)} 个问题")
    if as_json:
        # stdout 只允许 JSON：诊断走 stderr（_OUTPUT.error 已保证）
        _OUTPUT.results(
            json.dumps(
                {
                    "ok": not errors,
                    "strict": strict,
                    "errors": [err.as_dict() for err in errors],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    elif errors:
        for err in errors:
            _OUTPUT.error(str(err))
    else:
        _OUTPUT.results(f"OK: {path}")

    return EXIT_CONTENT_ERROR if errors else EXIT_OK


def _bug_report(output_path: Path, config_path: Path | None = None) -> int:
    """``docgen bug-report``：把环境 + 诊断 + 退出码打包成一个文本文件。

    作为用户的**出口**：出问题时不要求他们手工收集版本/平台/config 摘要。
    """
    lines = [
        "=== docgen bug report ===",
        f"docgen     : {version_string()}",
        f"python     : {sys.version.split()[0]} ({platform.python_implementation()})",
        f"platform   : {platform.system()} {platform.release()} ({platform.machine()})",
        f"executable : {sys.executable}",
        f"cwd        : {Path.cwd()}",
        f"argv       : {sys.argv[1:]}",
        f"config     : {config_path or '(none)'}",
        "",
        "--- 环境变量（已过滤疑似口令的键）---",
    ]
    for key, value in sorted(os.environ.items()):
        if any(hint in key.upper() for hint in SECRET_HINTS):
            continue
        lines.append(f"{key}={value}")

    lines.append("")
    lines.append("--- config 摘要 ---")
    if config_path is not None:
        try:
            config = load_config(config_path)
            table = build_style_tree(config)
            lines.append(render_table(table).rstrip("\n"))
        except DocGenError as err:
            lines.append(f"config 读取失败: {err}")
    else:
        lines.append("(未提供 -c/--config)")

    lines.append("")
    lines.append(f"--- 诊断 ---\n退出码: {EXIT_OK}（本次仅收集环境，未执行构建）")
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise DocGenError(E_CONFIG, f"无法写入报告文件: {output_path}: {exc}") from None
    _OUTPUT.results(f"已生成 {output_path}")
    return EXIT_OK


def _declared_global(args: argparse.Namespace, name: str) -> bool:
    """命令行是否**显式**给了这个全局开关（用于「CLI 覆盖 config」的判断）。"""
    return bool(getattr(args, name, False))


def _apply_output_config(config: Config) -> None:
    """用 ``[output]`` 段更新**尚未被命令行覆盖**的部分。

    命令行只影响终端：``-q/-v`` 一旦给出，config 的 ``level`` 不再改终端阈值；
    但 ``logfile``/``logfile_level`` 仍可来自 config。
    """
    settings = config.namespace("output")
    if not settings:
        return
    if not _OUTPUT.level_from_cli and "level" in settings:
        _OUTPUT.level = _parse_level_or_default(settings["level"], _OUTPUT.level)
    if "logfile_level" in settings:
        _OUTPUT.logfile_level = _parse_level_or_default(
            settings["logfile_level"], DEFAULT_FILE_LEVEL
        )
    if not _OUTPUT.logfile_from_cli and "logfile" in settings:
        value = str(settings["logfile"] or "")
        _OUTPUT.path = Path(value) if value else None


def _parse_level_or_default(value: object, fallback: str) -> str:
    from .output import parse_level

    return parse_level(value, default=fallback)


def _build_parser() -> argparse.ArgumentParser:
    # RawDescriptionHelpFormatter：epilog 里的示例要保留手动换行，不能被重排
    parser = argparse.ArgumentParser(
        prog="docgen",
        description=(
            "DFM + TOML -> Word 文档生成器\n"
            "样式全部来自 config，正文是纯文本；产出 .docx（Word 可继续编辑）。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  docgen check  examples/minimal/content.md -c examples/minimal/config.toml --strict\n"
            "  docgen build  examples/minimal/content.md -c examples/minimal/config.toml -o out.docx\n"
            "  docgen build  in.md -c config.toml -o out.docx --watch   # 保存即重建\n"
            "  docgen init thesis --preset thesis\n"
            "  docgen dump-styles -c examples/minimal/config.toml\n"
            "  docgen bug-report -c examples/minimal/config.toml\n"
            "\n"
            "退出码：0 成功 / 1 内容错误 / 2 用法或 config 错误 / 130 被中断。\n"
            "输出级别与 logfile 由 [output] 控制，也可用 -q/-v/--logfile 覆盖。"
        ),
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"docgen {version_string()}",
        help="显示版本号并退出",
    )
    # 全局输出开关：放在子命令前，如 `docgen -v build ...`
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="终端只显示 err 级（诊断走 stderr）"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="终端显示 log 级及以上")
    parser.add_argument(
        "--logfile", type=Path, default=None, help="覆盖 [output] logfile（只影响文件）"
    )
    sub = parser.add_subparsers(dest="cmd", required=True, title="子命令")

    init = sub.add_parser("init", help="生成 config + 示例内容")
    init.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=Path("."),
        help="目标目录（默认当前目录）",
    )
    init.add_argument(
        "--preset",
        choices=tuple(PRESETS),
        default="minimal",
        help=f"预设: {', '.join(sorted(PRESETS))}（默认 minimal）",
    )
    init.add_argument("--force", action="store_true", help="覆盖已存在的 config.toml / content.md")

    dump_ir = sub.add_parser(
        "dump-ir", help="解析 DFM 并输出 IR", description="解析 DFM 并输出 IR（JSON）"
    )
    dump_ir.add_argument("input", type=Path, help="DFM 源文件（Markdown 子集）")

    build = sub.add_parser("build", help="生成 docx（Word）")
    build.add_argument(
        "input",
        type=Path,
        nargs="+",
        help="DFM 源文件（可多个，按参数顺序拼接）",
    )
    build.add_argument(
        "-c", "--config", type=Path, default=None, help="config.toml（缺省用内置默认样式）"
    )
    build.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output.docx"),
        help="输出文件（缺省 output.docx）",
    )
    build.add_argument(
        "--format",
        dest="fmt",
        choices=("docx",),
        default=None,
        help="输出格式（目前只支持 docx）",
    )
    build.add_argument(
        "--blind",
        action="store_true",
        help="盲审模式：[[anon:...]] 换占位符、删除 if-public 块",
    )
    build.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="构建期变量，可重复：--var date=2026年6月（覆盖 [vars]）",
    )
    build.add_argument(
        "--pdf",
        action="store_true",
        help="生成 docx 后自动转 PDF（与 docx 同目录同名）",
    )
    build.add_argument(
        "--no-pdf",
        action="store_true",
        help="不转 PDF（覆盖 config 的 [pdf] enabled = true）",
    )
    build.add_argument(
        "--pdf-engine",
        choices=("auto", "word", "libreoffice"),
        default=None,
        help="PDF 引擎：auto（默认，优先 Word）/ word / libreoffice",
    )
    build.add_argument(
        "--refs",
        type=Path,
        default=None,
        help="文献库 TOML（[[cite:...]] 用；也可在 config 写 [bibliography] file）",
    )
    build.add_argument(
        "--bake-fields",
        action="store_true",
        help="构建后用 Word 刷新域缓存值（目录 / 页码 / 清单），供不更新域的查看器显示；"
        "需 Windows + Microsoft Word",
    )
    build.add_argument(
        "--watch",
        action="store_true",
        help="构建后继续监视，输入文件 / config / include 变化时自动重建（Ctrl+C 退出）",
    )
    build.add_argument(
        "--watch-interval",
        type=float,
        default=DEFAULT_INTERVAL,
        metavar="SECONDS",
        help=f"监视轮询间隔（秒，缺省 {DEFAULT_INTERVAL:g}）",
    )

    dump_styles = sub.add_parser("dump-styles", help="输出展开后的样式表")
    dump_styles.add_argument("-c", "--config", type=Path, required=True, help="config.toml（必需）")
    dump_styles.add_argument(
        "--raw", action="store_true", help="输出未经展开的原始样式表（含继承来源）"
    )

    check = sub.add_parser("check", help="校验内容与 config")
    check.add_argument("input", type=Path, help="DFM 源文件（Markdown 子集）")
    check.add_argument(
        "-c", "--config", type=Path, default=None, help="config.toml（缺省用内置默认样式）"
    )
    check.add_argument("--blind", action="store_true", help="盲审模式：按条件内容过滤后再校验")
    check.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="构建期变量，可重复：--var date=2026年6月",
    )
    check.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 输出结果")
    check.add_argument(
        "--fix",
        action="store_true",
        help="自动修正可证明安全的路径问题（分隔符、./ 前缀、大小写；含 include 目标），"
        "再校验；与 --json 互斥",
    )
    check.add_argument(
        "--strict",
        action="store_true",
        help="同时报告诊断问题（未闭合标记 E3001、未知语言 E2001、围栏未配对 E4001）",
    )
    check.add_argument(
        "--refs",
        type=Path,
        default=None,
        help="文献库 TOML（校验 [[cite:...]] 用；也可在 config 写 [bibliography] file）",
    )

    stats = sub.add_parser("stats", help="统计字数与图表数量")
    stats.add_argument("input", type=Path, help="DFM 源文件（Markdown 子集）")
    stats.add_argument(
        "-c", "--config", type=Path, default=None, help="config.toml（缺省用内置默认样式）"
    )
    stats.add_argument("--blind", action="store_true", help="盲审模式：先按条件内容过滤再统计")
    stats.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="构建期变量，可重复：--var date=2026年6月",
    )
    stats.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 输出结果")

    bug = sub.add_parser("bug-report", help="打包环境与 config 摘要，便于报错反馈")
    bug.add_argument(
        "--output",
        type=Path,
        default=Path("docgen-bug-report.txt"),
        help="报告写到哪个文件（缺省 docgen-bug-report.txt）",
    )
    bug.add_argument("-c", "--config", type=Path, default=None, help="一并写进报告的 config.toml")

    return parser


def _configure_output(args: argparse.Namespace) -> None:
    """按命令行开关设置终端阈值与 logfile 来源。"""
    if _declared_global(args, "quiet"):
        _OUTPUT.level = "err"
        _OUTPUT.level_from_cli = True
    elif _declared_global(args, "verbose"):
        _OUTPUT.level = "log"
        _OUTPUT.level_from_cli = True
    if args.logfile is not None:
        _OUTPUT.path = args.logfile
        _OUTPUT.logfile_from_cli = True


def _input_path(args: argparse.Namespace) -> str | None:
    value = getattr(args, "input", None)
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value) if isinstance(value, Path) else None


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    config_path = getattr(args, "config", None)
    # 每次调用都清空上一次的级别/文件/CLI 标记，避免同一进程内多次调用互相污染
    _OUTPUT.reset()
    _configure_output(args)

    exit_code = EXIT_OK
    try:
        if _OUTPUT.path is not None:
            _OUTPUT.open_logfile(
                config_path=str(config_path) if config_path else None,
                input_path=_input_path(args),
                version=version_string(),
            )
        if args.cmd == "init":
            exit_code = _init(args.directory, args.preset, args.force)
        elif args.cmd == "dump-ir":
            _dump_ir(args.input)
        elif args.cmd == "build":
            if args.watch:
                exit_code = _build_watched(
                    args.input,
                    args.output,
                    args.config,
                    args.fmt,
                    interval=args.watch_interval,
                    blind=args.blind,
                    var_overrides=tuple(args.var),
                    pdf=args.pdf,
                    no_pdf=args.no_pdf,
                    pdf_engine=args.pdf_engine,
                    refs=args.refs,
                    bake_fields=args.bake_fields,
                )
            else:
                result = _build(
                    args.input,
                    args.output,
                    args.config,
                    args.fmt,
                    blind=args.blind,
                    var_overrides=tuple(args.var),
                    pdf=args.pdf,
                    no_pdf=args.no_pdf,
                    pdf_engine=args.pdf_engine,
                    refs=args.refs,
                    bake_fields=args.bake_fields,
                )
                if result.message:
                    _OUTPUT.error(result.message)
                exit_code = result.exit_code
        elif args.cmd == "dump-styles":
            _dump_styles(args.config, args.raw)
        elif args.cmd == "check":
            exit_code = _check(
                args.input,
                args.config,
                args.as_json,
                args.strict,
                refs=args.refs,
                blind=args.blind,
                var_overrides=tuple(args.var),
                fix=args.fix,
            )
        elif args.cmd == "stats":
            exit_code = _stats(
                args.input,
                args.config,
                args.as_json,
                blind=args.blind,
                var_overrides=tuple(args.var),
            )
        elif args.cmd == "bug-report":
            exit_code = _bug_report(args.output, config_path)
    except DocGenError as err:
        _OUTPUT.error(str(err))
        if err.code == E_CONFIG:
            exit_code = EXIT_CONFIG_ERROR
        elif err.code in (E_PDF, E_OFFICE):
            exit_code = EXIT_ENV_ERROR
        else:
            exit_code = EXIT_CONTENT_ERROR
    except KeyboardInterrupt:  # pragma: no cover - 人工中断
        _OUTPUT.error("已中断")
        exit_code = 130
    finally:
        # 退出码写进日志尾部：级别设成 none 也不会把退出码静默掉
        _OUTPUT.close(exit_code=exit_code, notes={"command": args.cmd})

    return exit_code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
