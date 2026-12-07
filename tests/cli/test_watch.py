"""``docgen build --watch``：快照轮询、重建、占用重试与 CLI 接线。

轮询循环用假时钟驱动（``sleep`` 只推进时间、``now`` 读它），不真的等待，
也不依赖文件系统 mtime 的精度。
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from docgen import cli
from docgen.watch import BuildOutcome, changed_paths, snapshot, watch

CONFIG = 'config_version = "0.1"\n'
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class FakeClock:
    """可推进的时钟：``sleep`` 只加时间，并可在指定轮次触发副作用。"""

    def __init__(self, on_sleep: Callable[[int], None] | None = None) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []
        self._on_sleep = on_sleep

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds
        if self._on_sleep is not None:
            self._on_sleep(len(self.sleeps))

    def now(self) -> float:
        return self.t


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _project(tmp_path: Path) -> tuple[Path, Path]:
    config = _write(tmp_path / "config.toml", CONFIG)
    source = _write(tmp_path / "content.md", "# 引言\n\n正文。\n")
    return source, config


# --------------------------------------------------------------------------
# 快照
# --------------------------------------------------------------------------
def test_snapshot_marks_missing_modify_and_delete(tmp_path: Path) -> None:
    present = _write(tmp_path / "a.md", "x")
    missing = tmp_path / "b.md"
    first = snapshot([present, missing])
    assert first[str(present.resolve())] is not None
    assert first[str(missing.resolve())] is None
    assert changed_paths(first, snapshot([present, missing])) == []

    _write(present, "xx")  # 大小变化 → 快照必变（不依赖 mtime 精度）
    missing.write_text("y", encoding="utf-8")
    second = snapshot([present, missing])
    changed = changed_paths(first, second)
    assert str(present.resolve()) in changed
    assert str(missing.resolve()) in changed

    missing.unlink()
    assert changed_paths(second, snapshot([present, missing])) == [str(missing.resolve())]


# --------------------------------------------------------------------------
# 轮询循环
# --------------------------------------------------------------------------
def test_watch_builds_once_without_changes(tmp_path: Path) -> None:
    source = _write(tmp_path / "a.md", "x")
    builds: list[int] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return BuildOutcome(0)

    clock = FakeClock()
    code = watch([source], build, interval=0.5, max_ticks=4, sleep=clock.sleep, now=clock.now)
    assert code == 0
    assert len(builds) == 1
    assert clock.sleeps == [0.5, 0.5, 0.5, 0.5]


def test_watch_rebuilds_after_change(tmp_path: Path) -> None:
    source = _write(tmp_path / "a.md", "x")
    builds: list[int] = []
    events: list[str] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return BuildOutcome(0)

    def on_sleep(call: int) -> None:
        if call == 1:
            _write(source, "改过的内容")

    clock = FakeClock(on_sleep)
    code = watch(
        [source],
        build,
        interval=0.5,
        max_builds=2,
        sleep=clock.sleep,
        now=clock.now,
        on_event=events.append,
    )
    assert code == 0
    assert len(builds) == 2
    assert any("检测到变化" in event for event in events)


def test_watch_detects_file_created_later(tmp_path: Path) -> None:
    """首次构建时还不存在的 include 目标，创建后也要触发重建。"""
    source = _write(tmp_path / "a.md", "x")
    later = tmp_path / "later.md"
    builds: list[int] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return BuildOutcome(0)

    def on_sleep(call: int) -> None:
        if call == 2:
            later.write_text("new", encoding="utf-8")

    clock = FakeClock(on_sleep)
    watch(
        [source, later],
        build,
        interval=0.5,
        max_builds=2,
        sleep=clock.sleep,
        now=clock.now,
    )
    assert len(builds) == 2


def test_watch_tracks_sources_reported_by_build(tmp_path: Path) -> None:
    source = _write(tmp_path / "a.md", "x")
    include = _write(tmp_path / "inc.md", "i")
    builds: list[int] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return BuildOutcome(0, sources=(source, include))

    def on_sleep(call: int) -> None:
        if call == 2:
            _write(include, "改过的片段")

    clock = FakeClock(on_sleep)
    watch(
        [source],
        build,
        interval=0.5,
        max_builds=2,
        sleep=clock.sleep,
        now=clock.now,
    )
    assert len(builds) == 2


def test_watch_retries_while_output_locked(tmp_path: Path) -> None:
    """输出被占用：不用等文件变化，按退避重试，恢复后提示一次。"""
    source = _write(tmp_path / "a.md", "x")
    outcomes = [
        BuildOutcome(2, retryable=True, message="输出文件被占用"),
        BuildOutcome(2, retryable=True, message="输出文件被占用"),
        BuildOutcome(0),
    ]
    builds: list[int] = []
    events: list[str] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return outcomes[min(len(builds) - 1, len(outcomes) - 1)]

    clock = FakeClock()
    code = watch(
        [source],
        build,
        interval=0.5,
        max_builds=3,
        sleep=clock.sleep,
        now=clock.now,
        on_event=events.append,
    )
    assert code == 0
    assert len(builds) == 3
    assert events.count("输出文件被占用") == 1  # 只提示一次，重试不刷屏
    assert "构建恢复正常" in events


def test_watch_propagates_keyboard_interrupt(tmp_path: Path) -> None:
    source = _write(tmp_path / "a.md", "x")

    def sleep(_seconds: float) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        watch([source], lambda: BuildOutcome(0), interval=0.5, sleep=sleep)


def test_watch_describe_lists_first_three_files(tmp_path: Path) -> None:
    files = [_write(tmp_path / f"{index}.md", "x") for index in range(4)]
    builds: list[int] = []
    events: list[str] = []

    def build() -> BuildOutcome:
        builds.append(1)
        return BuildOutcome(0)

    def on_sleep(call: int) -> None:
        if call == 1:
            for path in files:
                _write(path, "改过的内容")

    clock = FakeClock(on_sleep)
    watch(
        files,
        build,
        interval=0.5,
        max_builds=2,
        sleep=clock.sleep,
        now=clock.now,
        on_event=events.append,
    )
    assert len(builds) == 2
    assert any("等 4 个文件" in event for event in events)


# --------------------------------------------------------------------------
# CLI 接线
# --------------------------------------------------------------------------
def test_cli_watch_plumbs_paths_interval_and_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, config = _project(tmp_path)
    output = tmp_path / "out.docx"
    captured: dict[str, object] = {}

    def fake_watch(
        paths: Sequence[Path],
        build: Callable[[], BuildOutcome],
        *,
        interval: float,
        on_event: Callable[[str], None] | None = None,
    ) -> int:
        captured["paths"] = [Path(path) for path in paths]
        captured["interval"] = interval
        captured["on_event"] = on_event
        outcome = build()
        captured["outcome"] = outcome
        return outcome.exit_code

    monkeypatch.setattr(cli, "watch", fake_watch)
    code = cli.main(
        [
            "build",
            str(source),
            "-c",
            str(config),
            "-o",
            str(output),
            "--watch",
            "--watch-interval",
            "0.25",
        ]
    )
    assert code == 0
    assert output.is_file()
    assert captured["paths"] == [source, config]
    assert captured["interval"] == 0.25
    event = captured["on_event"]
    assert callable(event)
    event("检测到变化: content.md")  # 事件回调写日志而不是抛错


def test_cli_watch_rejects_non_positive_interval(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, config = _project(tmp_path)
    code = cli.main(
        [
            "build",
            str(source),
            "-c",
            str(config),
            "-o",
            str(tmp_path / "out.docx"),
            "--watch",
            "--watch-interval",
            "0",
        ]
    )
    assert code == 2
    assert "watch-interval" in capsys.readouterr().err


def test_cli_watch_ctrl_c_exits_130(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, config = _project(tmp_path)

    def fake_watch(
        paths: Sequence[Path],
        build: Callable[[], BuildOutcome],
        *,
        interval: float,
        on_event: Callable[[str], None] | None = None,
    ) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "watch", fake_watch)
    code = cli.main(
        ["build", str(source), "-c", str(config), "-o", str(tmp_path / "out.docx"), "--watch"]
    )
    assert code == 130
    assert "监视已停止" in capsys.readouterr().out


def test_build_reports_locked_output_as_retryable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, config = _project(tmp_path)

    def boom(*_args: object, **_kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli, "render_docx", boom)
    code = cli.main(["build", str(source), "-c", str(config), "-o", str(tmp_path / "out.docx")])
    assert code == 2
    assert "被占用" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 构建结果里带出的监视集
# --------------------------------------------------------------------------
def test_build_reports_config_and_include_sources(tmp_path: Path) -> None:
    config = _write(tmp_path / "config.toml", CONFIG)
    include = _write(tmp_path / "part.md", "片段。\n")
    source = _write(tmp_path / "content.md", "# 标题\n\n[[include:part.md]]\n")
    outcome = cli._build([source], tmp_path / "out.docx", config, None)
    keys = {str(path.resolve()) for path in outcome.sources}
    assert outcome.exit_code == 0
    assert not outcome.retryable
    assert {str(source.resolve()), str(config.resolve()), str(include.resolve())} <= keys


def test_build_reports_refs_override_as_source(tmp_path: Path) -> None:
    config = _write(tmp_path / "config.toml", CONFIG)
    source = _write(tmp_path / "content.md", "# 标题\n\n正文。\n")
    refs = _write(tmp_path / "refs.toml", "")
    outcome = cli._build([source], tmp_path / "out.docx", config, None, refs=refs)
    assert str(refs.resolve()) in {str(path.resolve()) for path in outcome.sources}


def test_build_reports_image_sources(tmp_path: Path) -> None:
    """块级图与行内图都要进监视集：改图后不重新保存正文也能重建。"""
    config = _write(tmp_path / "config.toml", CONFIG)
    (tmp_path / "pics").mkdir()
    image = tmp_path / "pics" / "photo.png"
    shutil.copy(FIXTURES / "pics" / "photo.png", image)
    source = _write(
        tmp_path / "content.md",
        "[[img:pics/photo.png]]\n\n前文 [[img:pics/photo.png]] 后文。\n",
    )
    outcome = cli._build([source], tmp_path / "out.docx", config, None)
    assert str(image.resolve()) in {str(path.resolve()) for path in outcome.sources}


def test_build_reports_missing_image_for_watch(tmp_path: Path) -> None:
    """图片还不存在也要监视：创建它就该触发重建（而不是等用户再保存正文）。"""
    config = _write(tmp_path / "config.toml", CONFIG)
    source = _write(tmp_path / "content.md", "[[img:pics/later.png]]\n")
    outcome = cli._build([source], tmp_path / "out.docx", config, None)
    expected = str((tmp_path / "pics" / "later.png").resolve())
    assert expected in {str(path.resolve()) for path in outcome.sources}
    assert outcome.exit_code == 1  # 缺图仍是内容错误


def test_build_reports_image_inside_include(tmp_path: Path) -> None:
    """include 里的图片路径会改写成相对主输入目录，监视集要点到真实文件。"""
    config = _write(tmp_path / "config.toml", CONFIG)
    (tmp_path / "parts" / "pics").mkdir(parents=True)
    image = tmp_path / "parts" / "pics" / "photo.png"
    shutil.copy(FIXTURES / "pics" / "photo.png", image)
    (tmp_path / "parts" / "intro.md").write_text("[[img:pics/photo.png]]\n", encoding="utf-8")
    source = _write(tmp_path / "content.md", "# 标题\n\n[[include:parts/intro.md]]\n")
    outcome = cli._build([source], tmp_path / "out.docx", config, None)
    assert str(image.resolve()) in {str(path.resolve()) for path in outcome.sources}
