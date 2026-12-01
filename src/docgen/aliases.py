"""config [aliases]：块名别名（如 tg = "tablegrid"）。

别名只在 **DFM 解析**阶段生效：begin{alias} / end{alias} 会被映射到 canonical 块名。
CLI 在解析期间用 use_block_aliases 设置上下文，include 的嵌套文件也会继承；
样式别名请用 [inline] 或 based_on。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .config import Config
from .errors import E_CONFIG, DocGenError

__all__ = ["block_aliases", "current_block_aliases", "use_block_aliases"]

_BLOCK_ALIASES: ContextVar[dict[str, str] | None] = ContextVar("docgen_block_aliases", default=None)


def block_aliases(config: Config) -> dict[str, str]:
    """读取 [aliases]：别名 -> 块名；非法值报 E5001。"""
    raw = config.namespace("aliases")
    aliases: dict[str, str] = {}
    for alias, canonical in raw.items():
        if not isinstance(alias, str) or not isinstance(canonical, str):
            raise DocGenError(E_CONFIG, "[aliases] 的键和值都必须是字符串")
        key = alias.strip()
        value = canonical.strip()
        if not key or not value or " " in key or " " in value:
            raise DocGenError(
                E_CONFIG, f"[aliases] 需要「别名 = 块名」的非空字符串: {alias!r} = {canonical!r}"
            )
        aliases[key] = value
    return aliases


def current_block_aliases() -> dict[str, str]:
    return _BLOCK_ALIASES.get() or {}


@contextmanager
def use_block_aliases(aliases: dict[str, str]) -> Iterator[None]:
    token = _BLOCK_ALIASES.set(aliases)
    try:
        yield
    finally:
        _BLOCK_ALIASES.reset(token)
