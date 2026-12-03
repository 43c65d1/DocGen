"""脚注/尾注编号设置：[footnote] / [endnote] -> settings.xml。

Word 把「编号格式 / 起始编号 / 重新编号」存在 w:footnotePr / w:endnotePr
（文档级设置）。学位论文常要求「每页重新编号」或「每章重新编号」。
"""

from __future__ import annotations

from typing import Any

from ..config import Config
from ..errors import E_CONFIG, DocGenError
from .ooxml import insert_child

__all__ = ["apply_note_settings", "note_settings"]

#: OOXML ST_NumberFormat 的常用子集
NUM_FORMATS = frozenset(
    {
        "decimal",
        "lowerRoman",
        "upperRoman",
        "lowerLetter",
        "upperLetter",
        "chineseCounting",
        "chineseCountingThousand",
        "ideographDigital",
    }
)

#: ST_RestartNumber：continuous（默认）/ eachSection / eachPage
RESTARTS = frozenset({"continuous", "eachSection", "eachPage"})


def _read(settings: dict[str, Any], namespace: str) -> dict[str, str]:
    result: dict[str, str] = {}
    num_format = settings.get("num_format")
    if num_format is not None:
        value = str(num_format).strip()
        if value not in NUM_FORMATS:
            raise DocGenError(
                E_CONFIG,
                f"[{namespace}] num_format 不支持: {value!r}"
                f"（可用: {', '.join(sorted(NUM_FORMATS))}）",
            )
        result["numFmt"] = value
    start = settings.get("start")
    if start is not None:
        try:
            number = int(start)
        except (TypeError, ValueError):
            raise DocGenError(E_CONFIG, f"[{namespace}] start 需要整数: {start!r}") from None
        if number < 0:
            raise DocGenError(E_CONFIG, f"[{namespace}] start 不能为负数: {start!r}")
        result["numStart"] = str(number)
    restart = settings.get("restart")
    if restart is not None:
        value = str(restart).strip()
        if value not in RESTARTS:
            raise DocGenError(
                E_CONFIG,
                f"[{namespace}] restart 不支持: {value!r}（可用: {', '.join(sorted(RESTARTS))}）",
            )
        result["numRestart"] = value
    return result


def note_settings(config: Config) -> dict[str, dict[str, str]]:
    """读取 [footnote] / [endnote]；没有配置时返回空表。"""
    result: dict[str, dict[str, str]] = {}
    for namespace, key in (("footnote", "footnotePr"), ("endnote", "endnotePr")):
        raw = config.namespace(namespace)
        if not isinstance(raw, dict) or not raw:
            continue
        parsed = _read(raw, namespace)
        if parsed:
            result[key] = parsed
    return result


def apply_note_settings(document: Any, config: Config) -> None:
    """把脚注/尾注编号设置写进 settings.xml（按 schema 顺序插入）。"""
    parsed = note_settings(config)
    if not parsed:
        return
    settings = document.settings.element
    for element_name, values in parsed.items():
        wrapper = insert_child(settings, f"w:{element_name}")
        for child_name in ("numFmt", "numStart", "numRestart"):
            value = values.get(child_name)
            if value is not None:
                insert_child(wrapper, f"w:{child_name}", **{"w:val": value})
