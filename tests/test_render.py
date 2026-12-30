import copy
import json
import re
from datetime import date, timedelta
from pathlib import Path

from jogan.dates import load_site_config
from jogan.digest import CORNERS, LIGHT_CORNERS, load_digest
from jogan.render import html_to_text, item_url, render_email, render_site

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
SITE = load_site_config(ROOT)
OK = load_digest(FIX / "digest_ok.json")
EMPTY_GH = load_digest(FIX / "digest_empty_github.json")
TODAY = date(2026, 10, 28)

DETAIL_HEADINGS = ("배경과 흐름", "업무 적용", "시사점", "유의 사항", "원문")
CORNER_NAMES = ("오늘의 한 줄", "기술·모델 동향", "단신", "업무 자동화 사례", "깃허브·스킬 픽",
                "10분 따라 하기", "1분 용어")
MORE = "자세히 읽기 →"
IMG = "https://cdn.example.com/photo.jpg"


def all_items(d):
    """상세 페이지가 있는 항목(단신 제외)."""
    return [it for c in CORNERS if c not in LIGHT_CORNERS for it in d["corners"][c]["items"]]


def briefs(d):
    return d["corners"]["briefs"]["items"]


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def write_issue(issues_dir: Path, d: date, headline: str) -> None:
    digest = copy.deepcopy(OK)
    digest["date"] = d.isoformat()
    digest["headline"] = headline
    folder = issues_dir / d.isoformat()
    folder.mkdir(parents=True)
    (folder / "digest.json").write_text(json.dumps(digest, ensure_ascii=False), encoding="utf-8")


# ---------- item_url ----------

def test_item_url_format():
    assert item_url("https://x.github.io/ai-jogan", TODAY, "abc-1") == "https://x.github.io/ai-jogan/2026-10-28/abc-1.html"
    assert item_url("https://x.github.io/ai-jogan/", TODAY, "abc-1") == "https://x.github.io/ai-jogan/2026-10-28/abc-1.html"


# ---------- 메일 ----------

def test_email_has_no_style_block_details_or_input():
    _, html = render_email(OK, SITE)
    for bad in ("<style", "<details", "<input", "<script"):
        assert bad not in html.lower()


def test_email_subject_format():
    subject, _ = render_email(OK, SITE)
    assert subject == "AI 조간 10/28(수) — " + OK["headline"]


def test_email_header_and_corner_titles():
    _, html = render_email(OK, SITE)
    assert "2026년 10월 28일 수요일 · " in html and "분 읽기" in html
    for name in CORNER_NAMES:
        assert name in html
    assert "#ffc83d" in html
    assert 'style="' in html


def test_every_item_links_to_its_detail_page():
    _, html = render_email(OK, SITE)
    for item in all_items(OK):
        url = item_url(SITE["base_url"], TODAY, item["id"])
        assert html.count(f'href="{url}"') >= 2, item["id"]  # 제목 + 「자세히 읽기 →」
    assert html.count(MORE) == len(all_items(OK))


def test_empty_corner_is_left_out():
    _, html = render_email(EMPTY_GH, SITE)
    assert "오늘은 새 사례 없음" not in html
    assert "깃허브·스킬 픽" not in html and "업무 자동화 사례" not in html
    assert "오늘의 한 줄" in html and "1분 용어" in html  # 항목이 있는 코너는 그대로 나온다


def test_lead_sits_above_the_first_corner():
    _, html = render_email(OK, SITE)
    assert OK["lead"] in html
    assert html.index(OK["lead"]) < html.index("오늘의 한 줄")
    old = {k: v for k, v in OK.items() if k != "lead"}  # 머리 문장이 없던 옛 호
    assert "오늘의 요지" not in render_email(old, SITE)[1]


def test_briefs_link_straight_to_source_without_detail_page(tmp_path):
    _, html = render_email(OK, SITE)
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    for item in briefs(OK):
        assert item["title"] in html and item["summary"] in html
        assert f'href="{item["sources"][0]["url"]}"' in html
        assert not (docs / "2026-10-28" / f"{item['id']}.html").exists()


def test_old_issue_without_new_corners_still_renders(tmp_path):
    old = {"date": OK["date"], "headline": OK["headline"],
           "corners": {k: v for k, v in OK["corners"].items() if k not in ("tech", "briefs")}}
    _, html = render_email(old, SITE)
    assert "기술·모델 동향" not in html and "단신" not in html
    assert render_site(old, SITE, tmp_path / "docs", tmp_path / "issues")


def test_multiline_detail_becomes_a_list(tmp_path):
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    page = (docs / "2026-10-28" / "small-model-on-laptop.html").read_text(encoding="utf-8")
    assert '<ul class="pts"><li>연구팀은 노트북에서 구동되는 소형 모델 공개</li>' in page
    assert "<li>- " not in page  # 글머리표는 떼고 목록으로 그린다
    assert "<p>평가 수치는 연구팀 발표 기준</p>" in page  # 한 줄은 문단 그대로


def test_escapes_html_in_titles():
    d = copy.deepcopy(OK)
    d["corners"]["one_line"]["items"][0]["title"] = 'A<B & "C"'
    d["headline"] = "A<B"
    subject, html = render_email(d, SITE)
    assert "A&lt;B &amp; " in html
    assert "A<B" not in html
    assert subject == "AI 조간 10/28(수) — A<B"  # 제목줄은 HTML이 아니라 그대로


def test_source_urls_are_stripped_and_only_http_rendered(tmp_path):
    d = copy.deepcopy(OK)
    item = d["corners"]["one_line"]["items"][0]
    item["sources"] = [
        {"title": "공백 있음", "url": "  https://example.com/a  "},
        {"title": "나쁜 주소", "url": "javascript:alert(1)"},
    ]
    render_site(d, SITE, tmp_path / "docs", tmp_path / "issues")
    page = (tmp_path / "docs" / "2026-10-28" / f"{item['id']}.html").read_text(encoding="utf-8")
    assert 'href="https://example.com/a"' in page
    assert "javascript:" not in page
    assert "나쁜 주소" in page  # 제목은 글로 남는다


# ---------- 사이트 ----------

def test_detail_page_has_six_sections_and_source_link(tmp_path):
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    item = OK["corners"]["automation"]["items"][0]
    page = (docs / "2026-10-28" / f"{item['id']}.html").read_text(encoding="utf-8")
    for heading in DETAIL_HEADINGS:
        assert f">{heading}<" in page, heading
    for src in item["sources"]:
        assert f'href="{src["url"]}"' in page
    text = re.sub(r"<[^>]+>", "", page)
    assert "업무 자동화 사례" in text and "2026년 10월 28일 수요일" in text
    assert 'href="index.html"' in page
    assert item["detail"]["what"] in page


def test_empty_detail_field_omits_its_heading(tmp_path):
    d = copy.deepcopy(OK)
    item = d["corners"]["term"]["items"][0]
    item["detail"]["caution"] = ""
    docs = tmp_path / "docs"
    render_site(d, SITE, docs, tmp_path / "issues")
    page = (docs / "2026-10-28" / f"{item['id']}.html").read_text(encoding="utf-8")
    assert ">조심할 점<" not in page
    assert ">원문<" in page


def test_site_files_and_day_page(tmp_path):
    docs = tmp_path / "docs"
    written = render_site(OK, SITE, docs, tmp_path / "issues")
    assert (docs / ".nojekyll").is_file()
    assert (docs / "index.html").is_file()
    day = docs / "2026-10-28" / "index.html"
    assert day.is_file()
    assert len(written) == len(set(written))
    assert all(p.is_file() for p in written)
    assert {p for p in written if p.parent == docs / "2026-10-28"} >= {day}
    html = day.read_text(encoding="utf-8")
    for item in all_items(OK):
        assert (docs / "2026-10-28" / f"{item['id']}.html").is_file()
        assert f'href="{item["id"]}.html"' in html  # 상대 링크


def test_index_lists_last_30_days_newest_first(tmp_path):
    issues = tmp_path / "issues"
    for n in range(1, 36):  # 10-28 이전 35일
        write_issue(issues, TODAY - timedelta(days=n), f"머리말 {n}")
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, issues)
    html = (docs / "index.html").read_text(encoding="utf-8")
    dates = re.findall(r'href="(\d{4}-\d{2}-\d{2})/index\.html"', html)
    assert len(dates) == 30
    assert dates == sorted(dates, reverse=True)
    assert dates[0] == "2026-10-28"
    assert dates[-1] == (TODAY - timedelta(days=29)).isoformat()


def test_index_includes_current_digest_once_even_if_in_issues(tmp_path):
    issues = tmp_path / "issues"
    write_issue(issues, TODAY, "이미 저장된 같은 날")
    write_issue(issues, TODAY - timedelta(days=1), "어제")
    (issues / "2026-10-20").mkdir()  # digest.json 없는 폴더
    (issues / "2026-10-19").mkdir()
    (issues / "2026-10-19" / "digest.json").write_text("{깨짐", encoding="utf-8")
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, issues)
    html = (docs / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'href="(\d{4}-\d{2}-\d{2})/index\.html"', html) == ["2026-10-28", "2026-10-27"]
    assert OK["headline"] in html


def test_render_is_idempotent(tmp_path):
    issues = tmp_path / "issues"
    write_issue(issues, TODAY - timedelta(days=1), "어제")
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, issues)
    first = snapshot(docs)
    render_site(OK, SITE, docs, issues)
    assert snapshot(docs) == first
    assert render_email(OK, SITE) == render_email(OK, SITE)
    assert all(b"\r" not in data for data in first.values())


def test_rerender_removes_stale_item_pages_of_that_day(tmp_path):
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    d = copy.deepcopy(OK)
    d["corners"]["term"]["items"][0]["id"] = "term-new-id"
    render_site(d, SITE, docs, tmp_path / "issues")
    assert (docs / "2026-10-28" / "term-new-id.html").is_file()
    assert not (docs / "2026-10-28" / "term-tool-calling.html").exists()


# ---------- html_to_text (R1) ----------

def test_html_to_text_links_become_text_and_url():
    out = html_to_text('<p>보세요 <a href="https://e.com/x">여기</a> 입니다</p>')
    assert out == "보세요 여기 (https://e.com/x) 입니다"


def test_html_to_text_blocks_make_lines_and_whitespace_collapses():
    html = "<div>  첫째   줄\n\n계속 </div><div>둘째</div><p>문단</p><ul><li>하나</li><li>둘</li></ul>a<br>b"
    lines = html_to_text(html).split("\n")
    assert lines[0] == "첫째 줄 계속"
    assert lines[1] == "둘째"
    assert "문단" in lines and "하나" in lines and "둘" in lines
    assert lines[-2:] == ["a", "b"]
    assert "\n\n\n" not in html_to_text(html)
    assert not html_to_text(html).startswith("\n") and not html_to_text(html).endswith("\n")


def test_html_to_text_skips_head_style_script_and_decodes_entities():
    html = "<html><head><title>제목</title><style>p{color:red}</style></head><body><script>x()</script><p>A &lt; B &amp; C</p></body></html>"
    assert html_to_text(html) == "A < B & C"


def test_html_to_text_link_edge_cases():
    assert html_to_text('<a href="https://e.com">https://e.com</a>') == "https://e.com"
    assert html_to_text('<a href="https://e.com"></a>') == "https://e.com"
    assert html_to_text("<a>링크 아님</a>") == "링크 아님"


def test_email_plain_text_keeps_titles_and_detail_urls():
    _, html = render_email(OK, SITE)
    text = html_to_text(html)
    assert "<" not in text
    assert "오늘의 한 줄" in text
    item = OK["corners"]["github"]["items"][0]
    assert item["title"] in text
    assert f"({item_url(SITE['base_url'], TODAY, item['id'])})" in text
    assert "분 읽기" in text


def test_text_extractor_state_does_not_shadow_htmlparser():
    # 파이썬 3.12.15의 HTMLParser는 내부에 _pending(목록)을 둔다. 같은 이름의 정수를 두면 close()가 깨졌다(10-28 첫 실행).
    from html.parser import HTMLParser

    from jogan.render import _TextExtractor

    base = set(vars(HTMLParser()))
    own_attrs = set(vars(_TextExtractor())) - base
    assert own_attrs, "자체 상태가 하나는 있어야 한다"
    assert all(name == "parts" or name.startswith("_jg_") for name in own_attrs), own_attrs
    own_methods = {n for n in vars(_TextExtractor) if not n.startswith("__")} - set(dir(HTMLParser))
    assert all(n.startswith("_jg_") for n in own_methods), own_methods


def test_html_to_text_survives_parser_with_pending_list(monkeypatch):
    # 3.12.15처럼 close()가 self._pending 목록을 합치는 HTMLParser에서도 돈다.
    from html.parser import HTMLParser

    from jogan.render import html_to_text

    original_init = HTMLParser.reset
    original_close = HTMLParser.close

    def reset(self):
        original_init(self)
        self._pending = []

    def close(self):
        self.rawdata += "".join(self._pending)
        original_close(self)

    monkeypatch.setattr(HTMLParser, "reset", reset)
    monkeypatch.setattr(HTMLParser, "close", close)
    assert html_to_text('<p>가 <a href="https://example.com">나</a></p>') == "가 나 (https://example.com)"


# ---------- 사진 ----------

def test_email_without_images_has_no_img_tag():
    _, html = render_email(OK, SITE)
    assert "<img" not in html


def test_email_shows_lead_and_side_images(tmp_path):
    lead = OK["corners"]["one_line"]["items"][0]["id"]
    side = OK["corners"]["automation"]["items"][0]["id"]
    _, html = render_email(OK, SITE, {lead: IMG, side: IMG + "?b"})
    assert f'src="{IMG}"' in html
    assert f'src="{IMG}?b"' in html
    assert html.count("<img") == 2
    _, html = render_email(OK, SITE, {lead: IMG, side: IMG})
    assert html.count("<img") == 1  # 같은 사진은 한 번만


def test_unsafe_image_urls_are_dropped(tmp_path):
    lead = OK["corners"]["one_line"]["items"][0]["id"]
    for bad in ("http://cdn.example.com/a.jpg", "javascript:alert(1)", 'https://e.com/a.jpg" onerror="x',
                " https://e.com/a.jpg", 42, None):
        _, html = render_email(OK, SITE, {lead: bad})
        assert "<img" not in html, bad
        assert "onerror" not in html


def test_public_site_never_shows_article_photos(tmp_path):
    issues, docs = tmp_path / "issues", tmp_path / "docs"
    write_issue(issues, TODAY - timedelta(days=1), "어제")
    lead = OK["corners"]["one_line"]["items"][0]["id"]
    for day in ("2026-10-27", "2026-10-28"):
        (issues / day).mkdir(exist_ok=True)
        (issues / day / "images.json").write_text(json.dumps({lead: IMG}), encoding="utf-8")
    pages = [p for p in render_site(OK, SITE, docs, issues) if p.suffix == ".html"]
    assert len(pages) == len(all_items(OK)) + 2  # 항목 + 그날 호 + 목차
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert "<img" not in html and "og:image" not in html and IMG not in html, page.name
        assert '<svg class="art"' in html, page.name


def test_every_corner_and_keyword_has_a_drawing():
    from jogan import art

    names = {n for n, _ in art._KEYWORDS} | set(art._FIXED.values()) | set(art._DEFAULT.values())
    assert names <= set(art._SCENES)
    assert art.scene_for("tech", {"title": "은행 침해 사고", "tags": ["모델"]}) == "shield"  # 제목이 태그보다 먼저
    assert art.scene_for("tech", {"title": "새 소식", "tags": None}) == "model"
    assert art.scene_for("term", {"title": "보안"}) == "book"


CHART = {"caption": "견줌", "rows": [{"label": "앞", "value": 180, "text": "6개월"},
                                    {"label": "뒤", "value": 45, "text": "45일"}]}


def with_chart(chart):
    d = copy.deepcopy(OK)
    item = d["corners"]["tech"]["items"][0]
    item["summary"] += " 6개월에서 45일로 단축"
    item["chart"] = chart
    return d, item


def test_chart_is_drawn_in_mail_and_on_site(tmp_path):
    d, item = with_chart(CHART)
    _, html = render_email(d, SITE)
    assert "6개월</td>" in html and 'width="25.0%"' in html
    render_site(d, SITE, tmp_path / "docs", tmp_path / "issues")
    for name in ("index", item["id"]):
        page = (tmp_path / "docs" / "2026-10-28" / f"{name}.html").read_text(encoding="utf-8")
        assert 'style="width:25.0%"' in page and "45일</strong>" in page


def test_bad_chart_is_left_out_without_failing():
    def rows(*r):
        return {"caption": "견줌", "rows": [dict(zip(("label", "value", "text"), x)) for x in r]}

    good = ("앞", 180, "6개월")
    for bad in (None, "x", {}, {"caption": "견줌", "rows": None}, rows(good), rows(good, ("뒤", 77, "77일")),  # 글에 없는 숫자
                rows(good, ("뒤", "45", "45일")), rows(good, ("뒤", True, "45일")), rows(good, ("뒤", -1, "45일")),
                rows(good, ("뒤", float("nan"), "45일")), rows(good, ("뒤", 45, "짧음")), rows(*[good] * 5),
                rows(("앞", 0, "6개월"), ("뒤", 0, "45일")), {**CHART, "caption": "가" * 41}):
        d, _ = with_chart(bad)
        assert "견줌" not in render_email(d, SITE)[1], bad


def test_detail_pages_link_previous_and_next_items(tmp_path):
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    items = all_items(OK)
    first = (docs / "2026-10-28" / f"{items[0]['id']}.html").read_text(encoding="utf-8")
    assert f'href="{items[1]["id"]}.html"' in first and "← 앞 기사" not in first
    last = (docs / "2026-10-28" / f"{items[-1]['id']}.html").read_text(encoding="utf-8")
    assert f'href="{items[-2]["id"]}.html"' in last and "다음 기사 →" not in last


def test_plan_and_tech_pages_show_their_own_sections(tmp_path):
    docs = tmp_path / "docs"
    render_site(OK, SITE, docs, tmp_path / "issues")
    plan = (docs / "2026-10-28" / "agent-callers.html").read_text(encoding="utf-8")
    tech = (docs / "2026-10-28" / "small-model-on-laptop.html").read_text(encoding="utf-8")
    assert "AI 기획" in plan and "요구사항 문장 예시" in plan and "작동 원리" not in plan
    assert "작동 원리" in tech and "요구사항 문장 예시" not in tech
