"""digest.json → 아침 메일 HTML · GitHub Pages 상세 페이지 · 목차.

AI 없이 템플릿만 쓴다. 같은 입력이면 같은 출력이 나오도록 시각 같은 값은 넣지 않는다.
"""
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from jogan.art import draw
from jogan.dates import korean_date_label
from jogan.digest import (CORNER_LABELS, CORNERS, DETAIL_KEYS, EMPTY_NOTE, LIGHT_CORNERS,
                          OPTIONAL_DETAIL_KEYS, DigestError, clean_chart, corner_of, load_digest, reading_minutes)
from jogan.images import clean_images

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
INDEX_DAYS = 30
_WEEKDAY_NAMES = ("월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일")

# 상세 페이지 절 제목. what 은 본문 첫머리라 제목 없이 나간다.
DETAIL_HEADINGS: dict[str, str] = {
    "what": "",
    "why_now": "배경과 흐름",
    "how": "작동 원리",
    "use_at_work": "업무 적용",
    "requirement": "요구사항 문장 예시",
    "lesson": "시사점",
    "caution": "유의 사항",
}

def _labels(site: dict) -> dict[str, str]:
    """코너 이름. 다른 판은 site.json 의 corner_labels 로 바꿔 단다."""
    return {**CORNER_LABELS, **site.get("corner_labels", {})}


MORE = "자세히 읽기 →"

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# autoescape=True: 제목·요약·출처 제목·URL·사진 주소는 모두 속성/본문 이스케이프를 거친다.
_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)


def item_url(base_url: str, d: date, item_id: str) -> str:
    return f"{base_url.rstrip('/')}/{d.isoformat()}/{item_id}.html"


def long_date_label(d: date) -> str:
    """2026년 10월 28일 수요일"""
    return f"{d.year}년 {d.month}월 {d.day}일 {_WEEKDAY_NAMES[d.weekday()]}"


def _safe_href(url) -> str:
    """앞뒤 공백을 떼고 http/https만 돌려준다. 그 밖은 빈 문자열(링크 없이 글로만 보인다)."""
    if not isinstance(url, str):
        return ""
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme in ("http", "https") and parts.netloc:
        return url
    return ""


def _host(url: str) -> str:
    host = urlsplit(url).netloc.lower() if url else ""
    return host[4:] if host.startswith("www.") else host


def _first_source(item: dict) -> str:
    """항목의 첫 원문 주소(http/https). 없으면 빈 문자열."""
    for src in item.get("sources") or []:
        url = _safe_href(src.get("url")) if isinstance(src, dict) else ""
        if url:
            return url
    return ""


def _lines(text: str) -> list[str]:
    """상세 칸의 글을 줄로 나눈다. 줄 머리의 글머리표는 뗀다(화면이 목록으로 그린다)."""
    return [line for line in (re.sub(r"^\s*[-•·▪]\s*", "", raw).strip() for raw in text.splitlines()) if line]


def _mail_view(digest: dict, site: dict, link_for, images: dict[str, str]) -> dict:
    d = date.fromisoformat(digest["date"])
    label = korean_date_label(d)
    photos: dict[str, str] = {}  # 같은 원문을 쓴 항목이 여럿이면 사진은 먼저 나오는 항목에만 건다
    for key in CORNERS:
        for it in corner_of(digest, key)["items"]:
            url = images.get(it["id"], "")
            if url and url not in photos.values():
                photos[it["id"]] = url
    corners = []
    for key in CORNERS:
        corner = corner_of(digest, key)
        if not corner["items"]:
            continue  # 빈 코너는 메일에 자리를 잡지 않는다
        if key in LIGHT_CORNERS:  # 단신은 상세 페이지가 없다. 제목이 원문으로 바로 간다
            items = [{**it, "url": _first_source(it), "image": "", "art": "", "chart": None} for it in corner["items"]]
        else:
            items = [{**it, "url": link_for(it["id"]), "image": photos.pop(it["id"], ""),
                      "art": Markup(draw(key, it, site.get("corner_art"))), "chart": clean_chart(it)}
                     for it in corner["items"]]
        corners.append(
            {
                "key": key,
                "label": _labels(site)[key],
                "entries": items,
                "empty_note": corner.get("empty_note") or EMPTY_NOTE,
            }
        )
    lead = digest.get("lead")
    return {
        "subject": site["subject_format"].format(label=label, headline=digest["headline"]),
        "mail_title": site["mail_title"],
        "label": label,
        "long_label": long_date_label(d),
        "lead": lead.strip() if isinstance(lead, str) else "",
        "minutes": reading_minutes(digest),
        "corners": corners,
        "more": MORE,
    }


def render_email(digest: dict, site: dict, images: dict[str, str] | None = None,
                 extra: dict | None = None) -> tuple[str, str]:
    """(제목줄, 메일 HTML). 링크는 절대 주소, 스타일은 모두 인라인.

    extra 는 메일 끝에 붙이는 비공개 글(jogan/extra.py)이다. 공개 페이지(render_site)는 받지 않는다.
    """
    d = date.fromisoformat(digest["date"])
    view = _mail_view(digest, site, lambda item_id: item_url(site["base_url"], d, item_id),
                      clean_images(images))
    view["index_url"] = site["base_url"].rstrip("/") + "/"
    view["extra"] = extra
    html = _env.get_template("email.html.j2").render(v=view)
    return view["subject"], html


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def _detail_view(digest: dict, site: dict, corner_key: str, item: dict,
                 prev_item: dict | None, next_item: dict | None) -> dict:
    d = date.fromisoformat(digest["date"])
    blocks = {}
    for key in DETAIL_KEYS + OPTIONAL_DETAIL_KEYS:
        text = (item["detail"].get(key) or "").strip()
        if text:
            blocks[key] = {"heading": DETAIL_HEADINGS[key], "text": text, "lines": _lines(text)}
    sources = []
    for s in item["sources"]:
        url = _safe_href(s.get("url"))
        sources.append({"title": s.get("title", ""), "url": url, "host": _host(url)})
    return {
        "page_title": f"{item['title']} — {site['mail_title']} {korean_date_label(d)}",
        "mail_title": site["mail_title"],
        "label": korean_date_label(d),
        "long_label": long_date_label(d),
        "corner_label": _labels(site)[corner_key],
        "item": {**item, "sources": sources},
        "corner_key": corner_key,
        "art": Markup(draw(corner_key, item, site.get("corner_art"))),
        "chart": clean_chart(item),
        "blocks": blocks,
        "page_url": item_url(site["base_url"], d, item["id"]),
        "prev": {"url": f"{prev_item['id']}.html", "title": prev_item["title"]} if prev_item else None,
        "next": {"url": f"{next_item['id']}.html", "title": next_item["title"]} if next_item else None,
    }


def _lead_art(digest: dict) -> Markup:
    """그날 호의 대표 그림 — 오늘의 한 줄에 맞춘다."""
    items = corner_of(digest, "one_line")["items"]
    return Markup(draw("one_line", items[0] if items and isinstance(items[0], dict) else {}))


def _index_entries(digest: dict, issues_dir: Path) -> list[dict]:
    """issues/*/digest.json 과 지금 digest 를 합쳐 최근 30개를 새것부터 돌려준다."""
    by_date: dict[str, dict] = {}
    issues_dir = Path(issues_dir)
    if issues_dir.is_dir():
        for folder in issues_dir.iterdir():
            if not (folder.is_dir() and _ISO_DATE.fullmatch(folder.name)):
                continue
            try:
                past = load_digest(folder / "digest.json")
            except DigestError:
                continue
            headline = past.get("headline")
            if isinstance(headline, str) and headline.strip():
                by_date[folder.name] = {"headline": headline,
                                        "art": _lead_art(past)}
    by_date[digest["date"]] = {"headline": digest["headline"],  # 지금 digest 가 이긴다
                               "art": _lead_art(digest)}
    entries = []
    for iso in sorted(by_date, reverse=True)[:INDEX_DAYS]:
        d = date.fromisoformat(iso)
        entries.append({"date": iso, "label": korean_date_label(d), "long_label": long_date_label(d),
                        **by_date[iso]})
    return entries


def render_site(digest: dict, site: dict, docs_dir: Path, issues_dir: Path) -> list[Path]:
    """docs/<날짜>/index.html · docs/<날짜>/<id>.html · docs/index.html · docs/.nojekyll 을 쓴다.

    쓴 파일 목록을 돌려준다. 그날 폴더에 남은 옛 항목 페이지(id 가 바뀐 경우)는 지운다.
    공개 페이지라 기사 사진은 싣지 않는다. 사진은 나 혼자 받는 메일(render_email)에만 건다.
    """
    docs_dir = Path(docs_dir)
    iso = digest["date"]
    day_dir = docs_dir / iso
    written: list[Path] = []

    day_view = _mail_view(digest, site, lambda item_id: f"{item_id}.html", {})
    day_view["index_url"] = "../index.html"
    written.append(_write(day_dir / "index.html", _env.get_template("day.html.j2").render(v=day_view, font_up=site.get("font_up", ""))))

    detail_tpl = _env.get_template("detail.html.j2")
    ordered = [(key, item) for key in CORNERS if key not in LIGHT_CORNERS
               for item in corner_of(digest, key)["items"]]
    for n, (key, item) in enumerate(ordered):
        prev_item = ordered[n - 1][1] if n > 0 else None
        next_item = ordered[n + 1][1] if n + 1 < len(ordered) else None
        view = _detail_view(digest, site, key, item, prev_item, next_item)
        written.append(_write(day_dir / f"{item['id']}.html", detail_tpl.render(v=view, font_up=site.get("font_up", ""))))

    keep = {p.name for p in written}
    for old in sorted(day_dir.glob("*.html")):
        if old.name not in keep:
            old.unlink()

    index_html = _env.get_template("index.html.j2").render(
        mail_title=site["mail_title"], entries=_index_entries(digest, issues_dir),
        tagline=site.get("tagline", "매일 아침 5분, AI에서 일어난 일"), font_up=site.get("font_up", "")
    )
    written.append(_write(docs_dir / "index.html", index_html))
    written.append(_write(docs_dir / ".nojekyll", ""))
    return written


# ---------- 평문 본문 ----------

_BLOCK_GAP = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table"}
_BLOCK_LINE = {"div", "li", "tr", "td", "section", "article", "header", "footer", "blockquote", "hr"}
_SKIP = {"head", "title", "style", "script"}


class _TextExtractor(HTMLParser):
    # 자체 상태는 _jg_ 접두사로 둔다. HTMLParser가 판마다 내부 속성(예: 3.12.15의 _pending)을 늘려서, 같은 이름을 쓰면 close()가 깨진다.
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._jg_skip = 0
        self._jg_pending = 0  # 다음 글 앞에 넣을 줄바꿈 수(1 = 줄바꿈, 2 = 빈 줄)
        self._jg_href: str | None = None
        self._jg_link_text: list[str] = []

    def _jg_break(self, n: int) -> None:
        self._jg_pending = max(self._jg_pending, n)

    def _jg_put(self, s: str) -> None:
        if self._jg_pending and self.parts:
            self.parts.append("\n" * self._jg_pending)
        self._jg_pending = 0
        self.parts.append(s)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._jg_skip += 1
        elif tag == "br":
            self._jg_pending = min(2, self._jg_pending + 1)
        elif tag in _BLOCK_GAP:
            self._jg_break(2)
        elif tag in _BLOCK_LINE:
            self._jg_break(1)
        elif tag == "a":
            self._jg_href = dict(attrs).get("href") or ""
            self._jg_link_text = []

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self._jg_skip = max(0, self._jg_skip - 1)
        elif tag in _BLOCK_GAP:
            self._jg_break(2)
        elif tag in _BLOCK_LINE:
            self._jg_break(1)
        elif tag == "a" and self._jg_href is not None:
            href, self._jg_href = self._jg_href, None
            text = re.sub(r"\s+", " ", "".join(self._jg_link_text)).strip()
            if href and text != href:
                self._jg_put(f" ({href})" if text else href)

    def handle_data(self, data):
        if self._jg_skip:
            return
        data = re.sub(r"\s+", " ", data)  # 소스의 줄바꿈은 공백일 뿐, 줄은 블록 태그가 만든다
        if self._jg_pending and not data.strip():
            return
        if self._jg_href is not None:
            self._jg_link_text.append(data)
        self._jg_put(data)


def html_to_text(html: str) -> str:
    """메일 평문 본문. 링크는 「글 (주소)」, 블록은 줄바꿈, 공백은 한 칸으로 모은다."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    raw = "".join(parser.parts)
    lines = [re.sub(r"[ \t\r\f\v ]+", " ", line).strip() for line in raw.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return text.strip("\n")
