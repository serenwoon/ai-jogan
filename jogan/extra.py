"""월요일 메일 끝에 붙이는 비공개 글. 마크다운을 메일용 HTML(인라인 style, 표)로 바꾼다.

이 저장소는 공개라 글을 두지 않는다. 글은 발송 직전에 비공개 저장소에서 .work/ 로 받아 메일에만 넣고,
docs/ · issues/ · 커밋 · 로그 어디에도 남기지 않는다.
"""
import re

from markupsafe import Markup, escape

_SANS = ("font-family:Paperlogy,-apple-system,BlinkMacSystemFont,Apple SD Gothic Neo,Pretendard,"
         "Malgun Gothic,sans-serif;word-break:keep-all;")
_BODY = _SANS + "font-size:15px;line-height:1.7;color:#353a45;"
_INLINE = re.compile(r"\*\*(.+?)\*\*|\[([^\[\]]+)\]\((https?://[^\s()]+)\)|\[\[([^\[\]|]+)(?:\|([^\[\]]+))?\]\]")


def _inline(text: str) -> Markup:
    """굵은 글씨, http(s) 링크, 위키링크(글만)를 바꾼다. 나머지는 모두 이스케이프한다."""
    out, at = Markup(""), 0
    for m in _INLINE.finditer(text):
        out += escape(text[at:m.start()])
        bold, label, url, wiki, alias = m.groups()
        if bold:
            out += Markup('<strong style="color:#15171c;">{}</strong>').format(_inline(bold))
        elif url:
            out += Markup('<a href="{}" style="color:#1d49cf;">{}</a>').format(url, label)
        else:
            out += escape(alias or wiki)
        at = m.end()
    return out + escape(text[at:])


def parse_extra(source: str) -> dict | None:
    """{title, body}. 제목(# )이나 본문이 없으면 None — 덧붙이지 않고 메일만 나간다."""
    text = source.replace("\r\n", "\n").lstrip("\ufeff")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S)
    title, parts = "", []

    def add(style: str, content: Markup) -> None:
        parts.append(Markup('<div style="{}">{}</div>').format(style, content))

    for raw in text.split("\n"):
        line = raw.strip()
        if not line or re.fullmatch(r"-{3,}", line) or line.startswith("> [!"):
            continue
        if line.startswith("# "):
            title = title or line[2:].strip()
        elif line.startswith("### "):
            add(_SANS + "font-size:18px;line-height:1.4;font-weight:800;color:#15171c;margin:20px 0 4px;", _inline(line[4:]))
        elif line.startswith("## "):
            add(_SANS + "font-size:20px;line-height:1.4;font-weight:800;color:#15171c;"
                "border-top:2px solid #15171c;padding:10px 0 0;margin:26px 0 4px;", _inline(line[3:]))
        elif line.startswith(">"):
            if line[1:].strip():
                add(_SANS + "font-size:16px;line-height:1.7;font-weight:600;color:#15171c;margin:8px 0 0;", _inline(line[1:].strip()))
        elif line.startswith("- "):
            parts.append(Markup(
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
                '<td valign="top" width="14" style="width:14px;padding:4px 0 0;{0}">·</td>'
                '<td valign="top" style="padding:4px 0 0;{0}">{1}</td></tr></table>').format(_BODY, _inline(line[2:])))
        else:
            add(_BODY + "margin:8px 0 0;", _inline(line))
    return {"title": title, "body": Markup("\n").join(parts)} if title and parts else None
