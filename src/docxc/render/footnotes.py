"""脚注：手写 ``word/footnotes.xml``。

python-docx 不支持脚注，所以这里直接改包：

1. 渲染时收集脚注文本，在正文里写 ``w:footnoteReference`` 引用 run；
2. 存盘后往 docx 里补 ``word/footnotes.xml``、内容类型与关系项；
3. 部件里带 Word 要求的分隔符条目（``separator`` 与 ``continuationSeparator``）。

正文里的引用 run 用 ``FootnoteReference`` 字符样式，条目用 ``FootnoteText``。
"""

from __future__ import annotations

import io
import zipfile
from copy import deepcopy
from pathlib import Path
from typing import Any

from lxml import etree

__all__ = [
    "build_endnotes_xml",
    "build_footnotes_xml",
    "inject_endnotes",
    "inject_footnotes",
    "save_with_footnotes",
]

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XML = "http://www.w3.org/XML/1998/namespace"
_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

NSMAP = {"w": _W, "r": _R, "w14": _W14}

_FOOTNOTES_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
)
_RELATIONSHIP_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"

_ENDNOTES_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml"
)
_ENDNOTE_RELATIONSHIP_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/endnotes"
)


def build_footnotes_xml(footnotes: list[Any], *, style: dict[str, Any] | None = None) -> bytes:
    """生成 ``word/footnotes.xml``：分隔符条目 + 每条脚注（id 从 1 开始）。

    ``style`` 是可选样式属性（``[styles.footnote]``），目前用于行距。
    """
    return _build_footnotes(footnotes, style)[0]


def _build_footnotes(
    footnotes: list[Any], style: dict[str, Any] | None
) -> tuple[bytes, bytes | None]:
    """返回 ``(footnotes.xml, footnotes.xml.rels)``；rels 只包含链接/图片关系。"""
    root = etree.Element(f"{{{_W}}}footnotes", nsmap=NSMAP)
    renaming: dict[str, str] = {}
    rels: list[tuple[str, str, str, bool]] = []
    for footnote_id, kind in ((-1, "separator"), (0, "continuationSeparator")):
        root.append(_separator_entry(footnote_id, kind, "footnote"))
    for index, note in enumerate(footnotes, start=1):
        root.append(_footnote_entry(index, note, style, renaming, rels))
    xml = bytes(etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True))
    if not rels:
        return xml, None
    rels_root = etree.Element(f"{{{_PKG_REL}}}Relationships", nsmap={None: _PKG_REL})
    for relation_id, relation_type, target, external in rels:
        relation = etree.SubElement(rels_root, f"{{{_PKG_REL}}}Relationship")
        relation.set("Id", relation_id)
        relation.set("Type", relation_type)
        relation.set("Target", target)
        if external:
            relation.set("TargetMode", "External")
    return xml, bytes(
        etree.tostring(rels_root, xml_declaration=True, encoding="UTF-8", standalone=True)
    )


def _separator_entry(note_id: int, kind: str, tag: str) -> etree._Element:
    """分隔符条目：Word 要求脚注/尾注部件里有这两条（id -1 / 0）。

    元素名就是 ``w:separator`` / ``w:continuationSeparator``（**不是**
    ``w:br w:type="separator"``——那不在 ``ST_BrType`` 的取值集合里，
    会被 schema 判非法，实测抓到过）。
    """
    note = etree.Element(f"{{{_W}}}{tag}")
    note.set(f"{{{_W}}}id", str(note_id))
    note.set(f"{{{_W}}}type", kind)
    paragraph = etree.SubElement(note, f"{{{_W}}}p")
    run = etree.SubElement(paragraph, f"{{{_W}}}r")
    etree.SubElement(run, f"{{{_W}}}{kind}")
    return note


def _footnote_entry(
    footnote_id: int,
    note: Any,
    style: dict[str, Any] | None,
    renaming: dict[str, str],
    rels: list[tuple[str, str, str, bool]],
) -> Any:
    """一条脚注：``w:footnoteRef``（编号占位）+ 行内内容。

    两个坑（都是实测踩到的）：

    1. **必须有 ``w:footnoteRef``**，那是 Word 自动编号的占位元素。
       只写 ``w:footnoteReference``（正文里的引用）而没有条目内的 ``w:footnoteRef``，
       页脚处就**不会自动编号**。
    2. ``vertAlign=superscript`` 只加在**编号 run** 上；以前把它加在整条文本上，
       导致脚注正文整体变成上标（用户实测报的正是这个）。
    """
    footnote = etree.Element(f"{{{_W}}}footnote")
    footnote.set(f"{{{_W}}}id", str(footnote_id))
    paragraph = etree.SubElement(footnote, f"{{{_W}}}p")

    ppr = etree.SubElement(paragraph, f"{{{_W}}}pPr")
    p_style = etree.SubElement(ppr, f"{{{_W}}}pStyle")
    p_style.set(f"{{{_W}}}val", "FootnoteText")
    spacing = _footnote_spacing(style)
    if spacing is not None:
        spacing_element = etree.SubElement(ppr, f"{{{_W}}}spacing")
        spacing_element.set(f"{{{_W}}}line", str(spacing))
        spacing_element.set(f"{{{_W}}}lineRule", "auto")

    # 编号 run：w:footnoteRef 由 Word 替换成自动编号，并作为上标显示
    reference_run = etree.SubElement(paragraph, f"{{{_W}}}r")
    reference_rpr = etree.SubElement(reference_run, f"{{{_W}}}rPr")
    reference_style = etree.SubElement(reference_rpr, f"{{{_W}}}rStyle")
    reference_style.set(f"{{{_W}}}val", "FootnoteReference")
    reference_align = etree.SubElement(reference_rpr, f"{{{_W}}}vertAlign")
    reference_align.set(f"{{{_W}}}val", "superscript")
    etree.SubElement(reference_run, f"{{{_W}}}footnoteRef")

    # 编号与正文之间的空格
    space_run = etree.SubElement(paragraph, f"{{{_W}}}r")
    space_element = etree.SubElement(space_run, f"{{{_W}}}t")
    space_element.set(f"{{{_XML}}}space", "preserve")
    space_element.text = " "
    runs = note if isinstance(note, list) else note[0]
    links = {} if isinstance(note, list) else note[1]
    for run in runs:
        cloned = deepcopy(run)
        _rewrite_relationships(cloned, links, renaming, rels)
        paragraph.append(cloned)
    return footnote


def _rewrite_relationships(
    element: Any,
    links: dict[str, Any],
    renaming: dict[str, str],
    rels: list[tuple[str, str, str, bool]],
) -> None:
    """把正文 part 的 r:id/r:embed/r:link 改为脚注 part 的关系 id。"""
    prefix = f"{{{_R}}}"
    for node in element.iter():
        for attr, value in list(node.attrib.items()):
            if not attr.startswith(prefix) or value not in links:
                continue
            new_id = renaming.get(value)
            if new_id is None:
                new_id = f"rId{len(renaming) + 1}"
                renaming[value] = new_id
                relation = links[value]
                rels.append((new_id, relation.reltype, relation.target_ref, relation.is_external))
            node.set(attr, new_id)


def build_endnotes_xml(endnotes: list[str], *, style: dict[str, Any] | None = None) -> bytes:
    """生成 ``word/endnotes.xml``：分隔符条目 + 每条尾注（id 从 1 开始）。"""
    root = etree.Element(f"{{{_W}}}endnotes", nsmap=NSMAP)
    for note_id, kind in ((-1, "separator"), (0, "continuationSeparator")):
        root.append(_separator_entry(note_id, kind, "endnote"))
    for index, text in enumerate(endnotes, start=1):
        root.append(_endnote_entry(index, text, style))
    return bytes(etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True))


def _endnote_entry(note_id: int, text: str, style: dict[str, Any] | None = None) -> Any:
    """一条尾注：``w:endnoteRef``（编号占位）+ 正文文本，样式 ``EndnoteText``。"""
    endnote = etree.Element(f"{{{_W}}}endnote")
    endnote.set(f"{{{_W}}}id", str(note_id))
    paragraph = etree.SubElement(endnote, f"{{{_W}}}p")
    ppr = etree.SubElement(paragraph, f"{{{_W}}}pPr")
    p_style = etree.SubElement(ppr, f"{{{_W}}}pStyle")
    p_style.set(f"{{{_W}}}val", "EndnoteText")
    spacing = _footnote_spacing(style)
    if spacing is not None:
        spacing_element = etree.SubElement(ppr, f"{{{_W}}}spacing")
        spacing_element.set(f"{{{_W}}}line", str(spacing))
        spacing_element.set(f"{{{_W}}}lineRule", "auto")
    reference_run = etree.SubElement(paragraph, f"{{{_W}}}r")
    reference_rpr = etree.SubElement(reference_run, f"{{{_W}}}rPr")
    reference_style = etree.SubElement(reference_rpr, f"{{{_W}}}rStyle")
    reference_style.set(f"{{{_W}}}val", "EndnoteReference")
    reference_align = etree.SubElement(reference_rpr, f"{{{_W}}}vertAlign")
    reference_align.set(f"{{{_W}}}val", "superscript")
    etree.SubElement(reference_run, f"{{{_W}}}endnoteRef")
    text_run = etree.SubElement(paragraph, f"{{{_W}}}r")
    text_element = etree.SubElement(text_run, f"{{{_W}}}t")
    text_element.set(f"{{{_XML}}}space", "preserve")
    text_element.text = f" {text}"
    return endnote


def _footnote_spacing(style: dict[str, Any] | None) -> int | None:
    """FootnoteText 的行距（twentieths of a point）；默认单倍行距。

    不设行距时 Word 会跟随正文的行距设置，脚注区看起来就会「行间距偏大」。
    """
    settings = style if isinstance(style, dict) else {}
    spacing = settings.get("line_spacing")
    if spacing is None:
        return 240  # 单倍行距
    try:
        return max(1, round(float(spacing) * 240))
    except (TypeError, ValueError):
        return 240


def save_with_footnotes(document: object, output: Path, footnotes: list[Any]) -> Path:
    """存盘：先保存 python-docx 文档，再把脚注部件注入 zip。"""
    buffer = io.BytesIO()
    document.save(buffer)  # type: ignore[attr-defined]
    data = inject_footnotes(buffer.getvalue(), footnotes) if footnotes else buffer.getvalue()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return output


def inject_footnotes(
    data: bytes, footnotes: list[Any], *, style: dict[str, Any] | None = None
) -> bytes:
    """往 docx 字节里注入 ``word/footnotes.xml``、内容类型与关系项（幂等）。"""
    if not footnotes:
        return data
    xml, rels = _build_footnotes(footnotes, style)
    return _inject_part(
        data,
        part_name="word/footnotes.xml",
        content_type=_FOOTNOTES_CONTENT_TYPE,
        relationship_type=_RELATIONSHIP_TYPE,
        target="footnotes.xml",
        xml=xml,
        rels=rels,
        rels_name="word/_rels/footnotes.xml.rels",
    )


def inject_endnotes(
    data: bytes, endnotes: list[str], *, style: dict[str, Any] | None = None
) -> bytes:
    """往 docx 字节里注入 ``word/endnotes.xml``、内容类型与关系项（幂等）。"""
    if not endnotes:
        return data
    return _inject_part(
        data,
        part_name="word/endnotes.xml",
        content_type=_ENDNOTES_CONTENT_TYPE,
        relationship_type=_ENDNOTE_RELATIONSHIP_TYPE,
        target="endnotes.xml",
        xml=build_endnotes_xml(endnotes, style=style),
    )


def _inject_part(
    data: bytes,
    *,
    part_name: str,
    content_type: str,
    relationship_type: str,
    target: str,
    xml: bytes,
    rels: bytes | None = None,
    rels_name: str | None = None,
) -> bytes:
    """把 ``part_name`` 部件写进 zip，并补齐内容类型与关系项（幂等）。"""
    source = zipfile.ZipFile(io.BytesIO(data))
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target_zip:
        for item in source.infolist():
            payload = source.read(item.filename)
            if item.filename == "[Content_Types].xml":
                payload = _with_content_type(payload, part_name, content_type)
            elif item.filename == "word/_rels/document.xml.rels":
                payload = _with_relationship(payload, relationship_type, target)
            target_zip.writestr(item, payload)
        target_zip.writestr(part_name, xml)
        if rels is not None and rels_name is not None:
            target_zip.writestr(rels_name, rels)
    source.close()
    return output.getvalue()


def _with_content_type(payload: bytes, part_name: str, content_type: str) -> bytes:
    root = etree.fromstring(payload)
    if any(
        override.get("PartName") == f"/{part_name}"
        for override in root.findall(
            "{http://schemas.openxmlformats.org/package/2006/content-types}Override"
        )
    ):
        return payload
    override = etree.SubElement(
        root, "{http://schemas.openxmlformats.org/package/2006/content-types}Override"
    )
    override.set("PartName", f"/{part_name}")
    override.set("ContentType", content_type)
    return bytes(etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True))


def _with_relationship(payload: bytes, relationship_type: str, target: str) -> bytes:
    root = etree.fromstring(payload)
    ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    if any(
        relation.get("Type") == relationship_type
        for relation in root.findall(f"{{{ns}}}Relationship")
    ):
        return payload
    existing = [relation.get("Id", "") for relation in root.findall(f"{{{ns}}}Relationship")]
    next_id = 1
    while f"rId{next_id}" in existing:
        next_id += 1
    relation = etree.SubElement(root, f"{{{ns}}}Relationship")
    relation.set("Id", f"rId{next_id}")
    relation.set("Type", relationship_type)
    relation.set("Target", target)
    return bytes(etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True))
