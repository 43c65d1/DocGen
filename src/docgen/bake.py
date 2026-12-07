"""用 Word 刷新域缓存值（``docgen build --bake-fields``）。

``settings.xml`` 里的 ``updateFields`` 只对 **Word** 有效：Word 打开时会重算目录、
页码与插图/附表清单；WPS、Office 预览、网页版以及解析 OOXML 的脚本都不更新，
只看 ``w:fldChar`` 的 ``separate`` 与 ``end`` 之间的缓存值——于是整篇显示占位值
（页码 1、目录占位文字、清单页码 1）。

这里用 Word COM 打开一次：重排 → 更新正文域 → 更新目录 → 更新页眉页脚里的域，
然后保存。保存后的缓存值就是真实页码，任何查看器打开都正确；Word 之后仍会按
``updateFields`` 重算，结果一致。

依赖 Windows + Microsoft Word；没有 Word 时报 ``E5006``，不做静默降级——显式要求
烘焙却悄悄跳过，会让人以为数字已经写进去了。
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .errors import E_OFFICE, DocGenError
from .pdf import powershell_path, ps_quote, tail_text, word_available

__all__ = ["DEFAULT_TIMEOUT", "build_refresh_script", "refresh_fields"]

#: 默认超时（秒）：大文档更新目录 + 重新分页可能偏慢
DEFAULT_TIMEOUT = 120.0


def build_refresh_script(source: Path) -> str:
    """生成 Word COM 刷新脚本（独立函数便于测试；5.1 / 7 都能跑）。"""
    return (
        "$ErrorActionPreference = 'Stop'\n"
        "$word = New-Object -ComObject Word.Application\n"
        "$word.Visible = $false\n"
        "$word.DisplayAlerts = 0\n"
        "try {\n"
        f"    $doc = $word.Documents.Open({ps_quote(source)}, $false, $false)\n"
        "    $doc.Repaginate()\n"
        "    $doc.Fields.Update()\n"
        "    for ($i = 1; $i -le $doc.TablesOfContents.Count; $i++) {\n"
        "        $doc.TablesOfContents.Item($i).Update()\n"
        "    }\n"
        "    foreach ($section in $doc.Sections) {\n"
        "        foreach ($index in 1, 2, 3) {\n"
        "            $header = $section.Headers.Item($index)\n"
        "            if ($header.Exists) { $header.Range.Fields.Update() }\n"
        "            $footer = $section.Footers.Item($index)\n"
        "            if ($footer.Exists) { $footer.Range.Fields.Update() }\n"
        "        }\n"
        "    }\n"
        "    $doc.Save()\n"
        "    $doc.Close($false)\n"
        "} finally {\n"
        "    $word.Quit()\n"
        "    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null\n"
        "}\n"
    )


def refresh_fields(source: Path, *, timeout: float = DEFAULT_TIMEOUT) -> None:
    """用 Word 更新 ``source`` 的全部域并保存；失败抛 ``E5006``。"""
    if not word_available():
        raise DocGenError(
            E_OFFICE,
            "刷新域缓存值需要 Windows + Microsoft Word（未检测到 Word.Application）；"
            "不加 --bake-fields 时，目录/页码由打开文档的查看器更新。",
        )
    source = source.resolve()
    script = build_refresh_script(source)
    with tempfile.TemporaryDirectory(prefix="docgen-bake-") as tmp:
        script_path = Path(tmp) / "bake-fields.ps1"
        # UTF-8 **带 BOM**：Windows PowerShell 5.1 才能正确读中文路径
        script_path.write_text(script, encoding="utf-8-sig")
        try:
            result = subprocess.run(
                [
                    powershell_path(),
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script_path),
                ],
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise DocGenError(E_OFFICE, f"Word 刷新域超时（>{timeout:g} 秒）") from None
    if result.returncode != 0:
        detail = tail_text(result.stderr or result.stdout)
        raise DocGenError(E_OFFICE, f"Word 刷新域失败：{detail}")
