"""``docgen build --watch``：按 mtime 轮询，源文件变化后自动重建。

本模块只管「什么时候重建」，不管怎么构建——构建动作由调用方以回调注入：

- :func:`snapshot` / :func:`changed_paths`：路径快照（mtime + 大小）与差异；
- :func:`watch`：先构建一次，之后按 ``interval`` 轮询；文件变化即重建，
  上一次构建标记为 ``retryable``（输出 docx 被 Word 占用）时按退避重试。

监视集只收**文件**，不收目录：源文件常与 ``output.docx`` 同目录，写输出会改目录
mtime，按目录变化重建会自激成死循环。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "DEFAULT_INTERVAL",
    "RETRY_CAP_SECONDS",
    "BuildOutcome",
    "changed_paths",
    "snapshot",
    "watch",
]

#: 缺省轮询间隔（秒）：比手写保存的节奏快，又不至于空转
DEFAULT_INTERVAL = 0.5

#: 输出被占用时的重试间隔上限（秒）：Word 开着也不该被无休止地狂刷构建
RETRY_CAP_SECONDS = 10.0

#: 路径不存在 / 不可读时记录的快照值
_MISSING: tuple[int, int] | None = None


@dataclass(frozen=True)
class BuildOutcome:
    """一次构建的结果（:func:`watch` 只读这几个字段）。

    ``retryable`` 表示「不用等文件变化就可以重试」——目前只有输出文件被其他
    程序占用这一种；``message`` 是这种情况下的说明文字，由调用方决定怎么打印，
    这样轮询期间只提示一次，而不是每次重试都刷屏。
    """

    exit_code: int
    sources: tuple[Path, ...] = ()
    retryable: bool = False
    message: str = ""


def snapshot(paths: Sequence[Path]) -> dict[str, tuple[int, int] | None]:
    """路径 -> ``(mtime_ns, size)``；不存在/不可读记 ``None``。

    记大小而不只记 mtime：部分文件系统的时间戳精度只到秒，同一秒内改写
    等长的内容无法靠 mtime 区分；两元组把这种情况的漏检概率压到最低。
    文件后来被创建（``None`` -> 时间戳）同样算一次变化。
    """
    stamps: dict[str, tuple[int, int] | None] = {}
    for path in paths:
        stamps[str(path.resolve())] = _stamp(path)
    return stamps


def changed_paths(
    before: dict[str, tuple[int, int] | None],
    after: dict[str, tuple[int, int] | None],
) -> list[str]:
    """两次快照之间新增 / 修改 / 删除的路径（排序后返回，便于日志与测试）。"""
    return sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))


def watch(
    paths: Sequence[Path],
    build: Callable[[], BuildOutcome],
    *,
    interval: float = DEFAULT_INTERVAL,
    max_builds: int | None = None,
    max_ticks: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], float] = time.monotonic,
    on_event: Callable[[str], None] | None = None,
) -> int:
    """先构建一次，然后轮询，直到被 Ctrl+C 打断。

    返回**最后一次构建**的退出码；``KeyboardInterrupt`` 不吞，交给调用方
    映射成 130。构建失败（内容错误、config 错误）不退出：用户改完文件后
    下一次变化会自动重建。``retryable`` 的构建按 ``interval`` 起步做指数
    退避（上限 :data:`RETRY_CAP_SECONDS`），期间不再等文件变化。

    ``max_builds`` / ``max_ticks`` / ``sleep`` / ``now`` 是测试注入点，
    生产上不设上限、用真实的 ``time.sleep`` 与单调时钟。
    """
    notify: Callable[[str], None] = on_event if on_event is not None else _silent

    watched = _unique(paths)
    state = snapshot(watched)

    last_code = 0
    builds = 0
    ticks = 0
    backoff = interval
    retry_at: float | None = None
    retry_warned = False
    failing = False

    def absorb(outcome: BuildOutcome) -> None:
        nonlocal last_code, backoff, retry_at, retry_warned, failing
        last_code = outcome.exit_code
        failed_now = outcome.exit_code != 0
        for extra in _unique(outcome.sources):
            key = str(extra.resolve())
            if key in state:
                continue
            watched.append(extra)
            state.update(snapshot([extra]))
        if outcome.retryable:
            if not retry_warned:
                notify(outcome.message or "输出文件暂时不可写，稍后自动重试")
                retry_warned = True
            retry_at = now() + backoff
            backoff = min(backoff * 2, RETRY_CAP_SECONDS)
            failing = failed_now
            return
        retry_warned = False
        retry_at = None
        backoff = interval
        if failed_now and not failing:
            notify("构建失败，修改源文件后自动重建")
        elif failing and not failed_now:
            notify("构建恢复正常")
        failing = failed_now

    def run_build() -> None:
        nonlocal builds
        builds += 1
        absorb(build())

    run_build()
    while True:
        if max_builds is not None and builds >= max_builds:
            return last_code
        if max_ticks is not None and ticks >= max_ticks:
            return last_code
        sleep(interval)
        ticks += 1
        current = snapshot(watched)
        changed = changed_paths(state, current)
        state = current
        if changed:
            notify("检测到变化: " + _describe(changed))
        due = retry_at is not None and now() >= retry_at
        if not changed and not due:
            continue
        run_build()


def _stamp(path: Path) -> tuple[int, int] | None:
    """单个文件的快照值；拿不到 stat 时返回 ``None``（删除、无权限、悬空链接）。"""
    try:
        info = path.stat()
    except OSError:
        return _MISSING
    return (info.st_mtime_ns, info.st_size)


def _unique(paths: Sequence[Path]) -> list[Path]:
    """按解析后的绝对路径去重，保留首次出现的顺序。"""
    seen: set[str] = set()
    result: list[Path] = []
    for path in paths:
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def _describe(names: list[str]) -> str:
    """日志用：最多列三个文件（相对当前目录），其余只报个数。"""
    shown = ", ".join(_relative(name) for name in names[:3])
    if len(names) <= 3:
        return shown
    return f"{shown} 等 {len(names)} 个文件"


def _relative(name: str) -> str:
    path = Path(name)
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def _silent(message: str) -> None:
    """未提供 ``on_event`` 时的空实现。"""
