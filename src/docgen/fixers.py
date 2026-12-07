"""``check --fix``：只做「指向同一个文件」的路径修正。

允许自动改的只有三类，共同点是**修正后解析到同一个已存在文件、渲染结果不变**：

- 分隔符：``pics\a.png`` → ``pics/a.png``（Windows 写法在 Linux / CI 上找不到文件）；
- 冗余：``./pics/a.png``、``pics//a.png`` → ``pics/a.png``；
- 大小写：``Pics/Photo.PNG`` → 磁盘上的 ``pics/photo.png``（逐段按目录项做大小写不敏感匹配，
  只有确实对得上才改，对不上就不猜）。

所以这里**不碰**正文、题注、标题编号、样式名、引用标签、未知语言与未闭合标记——那些
都要人判断（清单见 docs/manual.md 的「`check --fix`」一节）。找不到文件的路径也不改：
工具不替用户猜一个不存在的位置。

只处理主输入文件；include 目标里的问题请对它单独跑 ``check --fix``。
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from pathlib import Path

from .encoding import decode_text

__all__ = ["PathFix", "apply_fixes", "normalize_path", "plan_fixes"]

#: ``[[img:路径 属性...]]`` / ``[[include:路径]]``；路径以空白或 ``]]`` 结束
_MARKER = re.compile(r"\[\[(img|include):([^\s\]]+)([^\]]*)\]\]")

#: 有协议的地址与绝对路径不动（工具只认相对项目路径）
_URL = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


@dataclass(frozen=True)
class PathFix:
    """一处待写回的修正。"""

    file: Path
    line: int
    before: str
    after: str
    reason: str


def plan_fixes(source: Path, *, base_dir: Path | None = None) -> tuple[list[PathFix], str | None]:
    """扫描源文本，返回 ``(修正项, 修正后的全文)``。

    没有修正时全文为 ``None``（调用方据此避免无谓写盘）。围栏代码与行内代码里的
    ``[[img:...]]`` 是示例，不碰。
    """
    text = decode_text(source.read_bytes(), path=str(source))
    base = base_dir if base_dir is not None else source.parent
    fixes: list[PathFix] = []
    in_fence = False
    lines: list[str] = []
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            lines.append(line)
            continue
        if in_fence:
            lines.append(line)
            continue
        masked = _mask_inline_code(line)
        pieces: list[str] = []
        last = 0
        for match in _MARKER.finditer(masked):
            raw = match.group(2)
            planned = normalize_path(raw, base)
            if planned is None:
                continue
            new_path, reason = planned
            start = match.start(2)
            pieces.append(line[last:start])
            pieces.append(new_path)
            last = start + len(raw)
            fixes.append(
                PathFix(file=source, line=number, before=raw, after=new_path, reason=reason)
            )
        if pieces:
            pieces.append(line[last:])
            lines.append("".join(pieces))
        else:
            lines.append(line)
    if not fixes:
        return [], None
    return fixes, "".join(lines)


def apply_fixes(source: Path, *, base_dir: Path | None = None) -> list[PathFix]:
    """把能证明安全的修正写回文件（保留 BOM 与换行风格）；返回实际应用的修正。"""
    fixes, text = plan_fixes(source, base_dir=base_dir)
    if not fixes or text is None:
        return []
    bom = source.read_bytes().startswith(codecs.BOM_UTF8)
    data = text.encode("utf-8")
    source.write_bytes(codecs.BOM_UTF8 + data if bom else data)
    return fixes


def normalize_path(raw: str, base: Path) -> tuple[str, str] | None:
    """规范化一个相对路径：返回 ``(新路径, 原因)``；返回 ``None`` 表示不动。

    只有「改完确实指向一个存在的文件」才返回——找不到文件时不猜。
    """
    if _URL.match(raw) or raw.startswith(("data:", "/", "\\")):
        return None
    if _DRIVE.match(raw):
        return None
    text = raw.replace("\\", "/")
    reasons: list[str] = []
    if text != raw:
        reasons.append("分隔符")
    while text.startswith("./"):
        text = text[2:]
        reasons.append("冗余前缀")
    while "//" in text:
        text = text.replace("//", "/")
        reasons.append("冗余前缀")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts:
        return None
    repaired = _repair_case(base, parts)
    if repaired is not None and repaired != parts:
        reasons.extend(["大小写"])
        parts = repaired
    text = "/".join(parts)
    if not reasons or text == raw:
        return None
    if not (base / text).is_file():
        return None
    return text, "、".join(dict.fromkeys(reasons))


def _repair_case(base: Path, parts: list[str]) -> list[str] | None:
    """逐段按目录项做大小写不敏感匹配；返回磁盘上的真实名字，对不上返回 ``None``。"""
    current = base
    result: list[str] = []
    for part in parts:
        if part == "..":
            result.append(part)
            current = current / part
            continue
        match: str | None = None
        if current.is_dir():
            try:
                entries = sorted(current.iterdir())
            except OSError:
                entries = []
            for entry in entries:
                if entry.name == part:
                    match = part
                    break
                if match is None and entry.name.lower() == part.lower():
                    match = entry.name
        if match is None:
            return None
        result.append(match)
        current = current / match
    return result


def _mask_inline_code(line: str) -> str:
    """把反引号内的字符换成空格（等长），让正则只命中正文里的标记。"""
    masked = list(line)
    inside = False
    for index, char in enumerate(line):
        if char == "`":
            inside = not inside
            continue
        if inside:
            masked[index] = " "
    return "".join(masked)
