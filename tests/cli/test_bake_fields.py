"""``build --bake-fields``：用 Word 刷新域缓存值（脚本内容 / 错误码 / CLI 接线）。

Word 打开时会按 ``updateFields`` 自己更新域；这个开关是给**不更新域**的查看器
（WPS、Office 预览、网页版）预填缓存值的，因此失败必须是显式错误，不能静默跳过。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from docgen import bake, cli
from docgen.errors import E_OFFICE, DocGenError

CONFIG = 'config_version = "0.1"\n'


class _Result:
    """``subprocess.run`` 的最小替身。"""

    def __init__(self, returncode: int, stdout: bytes, stderr: bytes) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _project(tmp_path: Path) -> tuple[Path, Path, Path]:
    config = tmp_path / "config.toml"
    config.write_text(CONFIG, encoding="utf-8")
    source = tmp_path / "content.md"
    source.write_text("# 引言\n\n正文。\n", encoding="utf-8")
    return source, config, tmp_path / "out.docx"


# --------------------------------------------------------------------------
# 脚本内容
# --------------------------------------------------------------------------
def test_script_refreshes_body_toc_and_headers() -> None:
    target = Path("C:/tmp/a.docx")
    script = bake.build_refresh_script(target)
    assert f"'{target}'" in script
    assert "$doc.Repaginate()" in script
    assert "$doc.Fields.Update()" in script
    assert "TablesOfContents.Item($i).Update()" in script
    assert "Headers.Item($index)" in script
    assert "Footers.Item($index)" in script
    assert "$doc.Save()" in script
    assert "Quit()" in script


def test_script_escapes_single_quote() -> None:
    script = bake.build_refresh_script(Path("C:/tmp/a'b.docx"))
    assert "a''b.docx" in script


# --------------------------------------------------------------------------
# 错误码
# --------------------------------------------------------------------------
def test_missing_word_raises_office_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bake, "word_available", lambda: False)
    with pytest.raises(DocGenError) as caught:
        bake.refresh_fields(Path("x.docx"))
    assert caught.value.code == E_OFFICE
    assert "Word" in str(caught.value)


def test_timeout_is_office_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(bake, "word_available", lambda: True)
    monkeypatch.setattr(bake, "powershell_path", lambda: "pwsh")

    def boom(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired("pwsh", 1)

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(DocGenError) as caught:
        bake.refresh_fields(tmp_path / "x.docx", timeout=1)
    assert caught.value.code == E_OFFICE
    assert "超时" in str(caught.value)


def test_failure_reports_stderr_tail(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(bake, "word_available", lambda: True)
    monkeypatch.setattr(bake, "powershell_path", lambda: "pwsh")
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: _Result(1, b"", b"boom"))
    with pytest.raises(DocGenError) as caught:
        bake.refresh_fields(tmp_path / "x.docx")
    assert caught.value.code == E_OFFICE
    assert "boom" in str(caught.value)


# --------------------------------------------------------------------------
# CLI 接线
# --------------------------------------------------------------------------
def test_cli_refreshes_after_render(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, config, output = _project(tmp_path)
    calls: list[Path] = []

    def fake_refresh(path: Path, **_kwargs: object) -> None:
        assert path.is_file(), "刷新前 docx 必须已经写盘"
        calls.append(Path(path))

    monkeypatch.setattr(cli, "refresh_fields", fake_refresh)
    code = cli.main(["build", str(source), "-c", str(config), "-o", str(output), "--bake-fields"])
    assert code == 0
    assert calls == [output]


def test_cli_without_word_exits_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, config, output = _project(tmp_path)
    monkeypatch.setattr(bake, "word_available", lambda: False)
    code = cli.main(["build", str(source), "-c", str(config), "-o", str(output), "--bake-fields"])
    assert code == 3
    assert "Word" in capsys.readouterr().err
    assert output.is_file()


def test_cli_without_flag_does_not_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, config, output = _project(tmp_path)

    def unexpected(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("没有 --bake-fields 时不应调用 Word")

    monkeypatch.setattr(cli, "refresh_fields", unexpected)
    assert cli.main(["build", str(source), "-c", str(config), "-o", str(output)]) == 0
