"""盲审模式：``--blind`` / ``[blind]`` + ``[[anon:]]`` / ``if-public`` / ``if-blind``。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from docgen.blind import apply_blind
from docgen.cli import main
from docgen.ir import Heading, Paragraph, Text
from docgen.parser.dfm import parse_dfm

CONFIG = 'config_version = "0.1"\n'
DOC = (
    "姓名：[[anon:张三]]\n\n"
    "\\begin{if-public}\n# 致谢\n\n感谢导师。\n\\end{if-public}\n\n"
    "\\begin{if-blind}\n盲审说明。\n\\end{if-blind}\n"
)


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _text(block: object) -> str:
    content = getattr(block, "content", [])
    return "".join(node.content for node in content if isinstance(node, Text))


def test_apply_blind_normal() -> None:
    blocks = apply_blind(parse_dfm(DOC), enabled=False)
    texts = [_text(block) for block in blocks]
    assert any("张三" in text for text in texts)
    assert any(isinstance(block, Heading) for block in blocks)
    assert any("感谢导师" in text for text in texts)
    assert not any("盲审说明" in text for text in texts)


def test_apply_blind_enabled() -> None:
    blocks = apply_blind(parse_dfm(DOC), enabled=True, placeholder="***")
    texts = [_text(block) for block in blocks]
    assert any("***" in text for text in texts)
    assert not any("张三" in text for text in texts)
    assert not any(isinstance(block, Heading) for block in blocks)
    assert not any("感谢导师" in text for text in texts)
    assert any("盲审说明" in text for text in texts)
    assert all(isinstance(block, Paragraph) for block in blocks)


def _build(tmp_path: Path, extra: str, *flags: str) -> str:
    config = _write(tmp_path, "config.toml", CONFIG + extra)
    source = _write(tmp_path, "main.md", DOC)
    output = tmp_path / "out.docx"
    assert main(["build", str(source), "-c", str(config), "-o", str(output), *flags]) == 0
    with zipfile.ZipFile(io.BytesIO(output.read_bytes())) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_cli_blind_replaces_and_drops(tmp_path: Path) -> None:
    xml = _build(tmp_path, '\n[blind]\nplaceholder = "ＸＸ"\n', "--blind")
    assert "ＸＸ" in xml
    assert "张三" not in xml
    assert "感谢导师" not in xml
    assert "致谢" not in xml
    assert "盲审说明" in xml


def test_cli_normal_keeps_public_content(tmp_path: Path) -> None:
    xml = _build(tmp_path, "")
    assert "张三" in xml
    assert "感谢导师" in xml
    assert "盲审说明" not in xml


def test_config_enabled_without_flag(tmp_path: Path) -> None:
    xml = _build(tmp_path, "\n[blind]\nenabled = true\n")
    assert "张三" not in xml and "***" in xml
    assert "感谢导师" not in xml


def test_check_blind_skips_hidden_errors(tmp_path: Path) -> None:
    config = _write(tmp_path, "config.toml", CONFIG)
    source = _write(
        tmp_path,
        "main.md",
        "\\begin{if-public}\n[文字]{.missing}\n\\end{if-public}\n\n正常。\n",
    )
    assert main(["check", str(source), "-c", str(config)]) == 1
    assert main(["check", str(source), "-c", str(config), "--blind"]) == 0
