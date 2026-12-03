"""PDF 字体嵌入检查（pdffonts）。"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from docgen import pdf
from docgen.config import load_config
from docgen.errors import DocGenError
from docgen.pdf import check_font_embedding, pdf_font_check, unembedded_fonts

BASE = 'config_version = "0.1"\n'


def _config(tmp_path: Path, extra: str = "") -> object:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    return load_config(path)


def test_font_check_default_is_warn(tmp_path: Path) -> None:
    assert pdf_font_check(_config(tmp_path)) == "warn"


def test_font_check_modes(tmp_path: Path) -> None:
    assert pdf_font_check(_config(tmp_path, '\n[pdf]\nfont_check = "off"\n')) == "off"
    assert pdf_font_check(_config(tmp_path, '\n[pdf]\nfont_check = "error"\n')) == "error"


def test_invalid_font_check_reports_error(tmp_path: Path) -> None:
    with pytest.raises(DocGenError) as caught:
        pdf_font_check(_config(tmp_path, '\n[pdf]\nfont_check = "strict"\n'))
    assert caught.value.code == "E5001"


def test_unavailable_pdffonts_returns_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "pdffonts_path", lambda: None)
    assert unembedded_fonts(tmp_path / "x.pdf") is None


def test_off_mode_skips_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "unembedded_fonts", lambda _path, **_kw: ["SimSun"])
    assert check_font_embedding(tmp_path / "x.pdf", mode="off") == []


def test_warn_mode_returns_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "unembedded_fonts", lambda _path, **_kw: ["SimSun", "SimSun", "Arial"])
    assert check_font_embedding(tmp_path / "x.pdf", mode="warn") == ["SimSun", "SimSun", "Arial"]


def test_error_mode_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "unembedded_fonts", lambda _path, **_kw: ["SimSun"])
    with pytest.raises(DocGenError) as caught:
        check_font_embedding(tmp_path / "x.pdf", mode="error")
    assert caught.value.code == "E5005"
    assert "SimSun" in caught.value.message


def test_parses_pdffonts_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    output = (
        "name                                 type              encoding         emb sub uni object ID\n"
        "------------------------------------ ----------------- ---------------- --- --- --- ---------\n"
        "ABCDEF+SimSun                        TrueType          WinAnsi          yes yes yes      4  0\n"
        "Arial                                TrueType          WinAnsi          no  no  no      5  0\n"
    )

    class _Result:
        returncode = 0
        stdout = output.encode("utf-8")

    monkeypatch.setattr(pdf, "pdffonts_path", lambda: "pdffonts")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: _Result())
    assert unembedded_fonts(tmp_path / "x.pdf") == ["Arial"]
