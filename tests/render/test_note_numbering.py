"""脚注/尾注编号：settings.xml 的 footnotePr / endnotePr。"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest

from docgen.config import load_config
from docgen.errors import DocGenError
from docgen.parser.dfm import parse_dfm
from docgen.render.docx import render_docx_bytes
from docgen.render.notes import note_settings

BASE = 'config_version = "0.1"\n'


def _settings_xml(tmp_path: Path, extra: str) -> str:
    path = tmp_path / "c.toml"
    path.write_text(BASE + extra, encoding="utf-8")
    data = render_docx_bytes(parse_dfm("正文[[fn:脚注]]\n"), load_config(path))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("word/settings.xml").decode("utf-8")


def test_footnote_num_format_and_restart(tmp_path: Path) -> None:
    xml = _settings_xml(
        tmp_path,
        '\n[footnote]\nnum_format = "lowerRoman"\nstart = 1\nrestart = "eachPage"\n',
    )
    assert "<w:footnotePr>" in xml
    assert '<w:numFmt w:val="lowerRoman"/>' in xml
    assert '<w:numStart w:val="1"/>' in xml
    assert '<w:numRestart w:val="eachPage"/>' in xml


def test_endnote_restart_each_section(tmp_path: Path) -> None:
    xml = _settings_xml(
        tmp_path,
        '\n[endnote]\nnum_format = "decimal"\nrestart = "eachSection"\n',
    )
    assert "<w:endnotePr>" in xml
    assert '<w:numRestart w:val="eachSection"/>' in xml


def test_no_config_no_properties(tmp_path: Path) -> None:
    xml = _settings_xml(tmp_path, "")
    assert "<w:footnotePr" not in xml
    assert "<w:endnotePr" not in xml


def test_invalid_num_format_reports_error(tmp_path: Path) -> None:
    path = tmp_path / "c.toml"
    path.write_text(BASE + '\n[footnote]\nnum_format = "roman"\n', encoding="utf-8")
    with pytest.raises(DocGenError) as caught:
        note_settings(load_config(path))
    assert caught.value.code == "E5001"


def test_invalid_restart_reports_error(tmp_path: Path) -> None:
    path = tmp_path / "c.toml"
    path.write_text(BASE + '\n[footnote]\nrestart = "eachChapter"\n', encoding="utf-8")
    with pytest.raises(DocGenError) as caught:
        note_settings(load_config(path))
    assert caught.value.code == "E5001"


def test_footnote_properties_order(tmp_path: Path) -> None:
    """footnotePr 必须排在 compat 之前，子元素按 numFmt/numStart/numRestart 顺序。"""
    xml = _settings_xml(
        tmp_path,
        '\n[footnote]\nnum_format = "upperRoman"\nstart = 2\nrestart = "eachSection"\n',
    )
    assert xml.index("<w:footnotePr>") < xml.index("<w:compat>")
    block = re.search(r"<w:footnotePr>.*?</w:footnotePr>", xml)
    assert block is not None
    body = block.group(0)
    assert body.index("numFmt") < body.index("numStart") < body.index("numRestart")
