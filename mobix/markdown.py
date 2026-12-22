"""``ui.Markdown(text)``: headings, **bold**, *italic*, ~~struck~~, `code`, [links](https://…), lists,
check lists, quotes, code blocks, tables, pictures and lines, drawn with ordinary Mobix controls in the
app's theme. Links open in the browser. HTML inside the text is shown as text.
"""

from __future__ import annotations

import re
from typing import Any

from . import _ft as ft

_INLINE = re.compile(
    r"(?P<code>`+)(?P<code_text>.+?)(?P=code)"
    r"|!\[(?P<alt>[^\]]*)\]\((?P<img>[^)\s]+)[^)]*\)"
    r"|\[(?P<link>[^\]]+)\]\((?P<url>[^)\s]+)[^)]*\)"
    r"|(?P<auto>https?://[^\s<>)\]]+[^\s<>)\].,;:!?])"
    r"|\*\*(?P<b1>.+?)\*\*(?!\*)|(?<!\w)__(?P<b2>.+?)__(?!\w)"
    r"|~~(?P<s>.+?)~~"
    r"|\*(?P<i1>[^*\s](?:[^*]*[^*\s])?)\*|(?<!\w)_(?P<i2>[^_\s](?:[^_]*[^_\s])?)_(?!\w)"
    r"|\\(?P<esc>[\\`*_{}\[\]()#+\-.!~|>])")
_SAFE = ("http://", "https://", "mailto:", "tel:")
_HEADING = {1: 26, 2: 22, 3: 19, 4: 17, 5: 15, 6: 14}
_LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")


def spans(text: str, **style: Any) -> list[ft.TextSpan]:
    """The pieces of one paragraph."""
    out, at = [], 0

    def plain(part: str) -> None:
        if part:
            out.append(ft.TextSpan(part, style=ft.TextStyle(**style) if style else None))
    for m in _INLINE.finditer(text):
        plain(text[at:m.start()])
        at = m.end()
        g = m.groupdict()
        if g["code_text"] is not None:
            out.append(ft.TextSpan(g["code_text"].strip() or g["code_text"], style=ft.TextStyle(
                **{**style, "font_family": "monospace", "bgcolor": ft.Colors.SURFACE_CONTAINER_HIGHEST})))
        elif g["img"] is not None:
            plain(g["alt"])
        elif g["link"] is not None:
            url = g["url"] if g["url"].startswith(_SAFE) else None
            out.append(ft.TextSpan(style=ft.TextStyle(**style) if style else None, spans=spans(g["link"], **style), url=url)
                       if url is None else ft.TextSpan(re.sub(r"[*_`]", "", g["link"]), url=url,
                                                       style=ft.TextStyle(**style) if style else None))
        elif g["auto"] is not None:
            out.append(ft.TextSpan(g["auto"], url=g["auto"], style=ft.TextStyle(**style) if style else None))
        elif g["b1"] or g["b2"]:
            out.extend(spans(g["b1"] or g["b2"], **{**style, "weight": ft.FontWeight.BOLD}))
        elif g["s"]:
            out.extend(spans(g["s"], **{**style, "decoration": ft.TextDecoration.LINE_THROUGH}))
        elif g["i1"] or g["i2"]:
            out.extend(spans(g["i1"] or g["i2"], **{**style, "italic": True}))
        else:
            plain(g["esc"])
    plain(text[at:])
    return out


def _line(text: str, **kw: Any) -> ft.Text:
    return ft.Text("", spans=spans(text), **kw)


def _table(rows: list[str], selectable: bool) -> ft.Control:
    cells = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", r.strip().strip("|"))] for r in rows]
    head, body = cells[0], cells[2:]
    lines: list[ft.Control] = []
    for n, row in enumerate([head, *body]):
        row = (row + [""] * len(head))[:len(head)]
        lines.append(ft.Container(
            ft.Row([ft.Container(_line(c, weight=ft.FontWeight.BOLD if n == 0 else None, selectable=selectable), expand=1)
                    for c in row], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST if n == 0 else None,
            border=ft.Border.only(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)) if n else None))
    return ft.Container(ft.Column(lines, spacing=0), border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), border_radius=12)


def parse(text: str, selectable: bool = False) -> list[ft.Control]:
    """The controls of a Markdown text, one per block."""
    lines = text.replace("\r\n", "\n").expandtabs(4).split("\n")
    out: list[ft.Control] = []
    i = 0

    def starts_block(s: str) -> bool:
        return bool(re.match(r"\s{0,3}(#{1,6}\s|>|```|~~~)", s) or _LIST.match(s) or _rule(s))

    def _rule(s: str) -> bool:
        return bool(re.fullmatch(r"\s{0,3}([-*_])(\s*\1){2,}\s*", s))

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif m := re.match(r"\s{0,3}(```|~~~)", line):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(m[1]):
                code.append(lines[i])
                i += 1
            i += 1
            out.append(ft.Container(
                ft.Row([ft.Text("\n".join(code), style=ft.TextStyle(size=13, font_family="monospace"), selectable=selectable)],
                       scroll=ft.ScrollMode.AUTO),
                padding=14, border_radius=12, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST))
        elif m := re.match(r"\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line):
            size = _HEADING[len(m[1])]
            out.append(ft.Container(_line(m[2], size=size, weight=ft.FontWeight.BOLD, selectable=selectable),
                                    padding=ft.Padding.only(top=6 if out else 0)))
            i += 1
        elif _rule(line):
            out.append(ft.Divider())
            i += 1
        elif line.lstrip().startswith(">"):
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(ft.Container(ft.Column(parse("\n".join(quote), selectable), spacing=8),
                                    padding=ft.Padding.only(left=14, top=2, bottom=2),
                                    border=ft.Border.only(left=ft.BorderSide(3, ft.Colors.PRIMARY))))
        elif "|" in line and i + 1 < len(lines) and re.fullmatch(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*", lines[i + 1]) \
                and "|" in lines[i + 1]:
            rows = []
            while i < len(lines) and "|" in lines[i]:
                rows.append(lines[i])
                i += 1
            out.append(_table(rows, selectable))
        elif m := re.fullmatch(r"\s*!\[[^\]]*\]\(([^)\s]+)[^)]*\)\s*", line):
            out.append(ft.Image(src=m[1], border_radius=12))
            i += 1
        elif _LIST.match(line):
            items: list[ft.Control] = []
            while i < len(lines) and (m := _LIST.match(lines[i])):
                indent, mark, body = len(m[1]) // 2, m[2], [m[3]]
                i += 1
                while i < len(lines) and lines[i].strip() and not starts_block(lines[i]):
                    body.append(lines[i].strip())
                    i += 1
                content = " ".join(body)
                check = re.match(r"\[([ xX])\]\s+(.*)", content)
                if check:
                    done = check[1] != " "
                    content = check[2]
                    lead: ft.Control = ft.Icon(ft.Icons.CHECK_BOX if done else ft.Icons.CHECK_BOX_OUTLINE_BLANK, size=18,
                                               color=ft.Colors.PRIMARY if done else ft.Colors.ON_SURFACE_VARIANT)
                else:
                    lead = ft.Text("•" if mark in "-*+" else mark.rstrip(".)") + ".", color=ft.Colors.ON_SURFACE_VARIANT)
                items.append(ft.Container(
                    ft.Row([lead, ft.Container(_line(content, selectable=selectable), expand=True)], spacing=10,
                           vertical_alignment=ft.CrossAxisAlignment.START),
                    padding=ft.Padding.only(left=4 + 18 * indent)))
                while i + 1 < len(lines) and not lines[i].strip() and _LIST.match(lines[i + 1]):
                    i += 1
            out.append(ft.Column(items, spacing=6))
        else:
            para = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not starts_block(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(_line(" ".join(para), selectable=selectable))
    return out


def Markdown(value: str = "", selectable: bool = False, spacing: float = 12, **kw: Any) -> ft.Column:
    """Markdown text as controls: ``ui.Markdown("# Hi\\n\\nSome **bold** text")``."""
    return ft.Column(parse(value or "", selectable), spacing=spacing, **kw)
