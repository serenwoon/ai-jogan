import json
from datetime import UTC, date, datetime
from pathlib import Path

from jogan.collect import collect_all
from jogan.dates import kst_today

FIX = Path(__file__).resolve().parent / "fixtures"
NOW = datetime(2026, 10, 27, 21, 0, tzinfo=UTC)
TODAY = kst_today(NOW)
assert TODAY == date(2026, 10, 28)

FEED = (FIX / "feed.xml").read_text(encoding="utf-8")
GITHUB = json.loads((FIX / "github_search.json").read_text(encoding="utf-8"))
HN = json.loads((FIX / "hn.json").read_text(encoding="utf-8"))


def make_cfg(**over):
    cfg = {
        "rss": [
            {"name": "OpenAI", "url": "https://feeds.example.com/openai.xml"},
            {"name": "Other", "url": "https://feeds.example.com/other.xml"},
        ],
        "rss_max_age_hours": 48,
        "github_topics": ["mcp", "ai-agents"],
        "github_created_within_days": 30,
        "hn_keywords": ["AI", "LLM", "agent", "MCP"],
        "hn_min_points": 100,
        "max_candidates": 60,
        "fetch_text_limit": 25,
    }
    cfg.update(over)
    return cfg


class FakeHttp:
    """URL로 응답을 고르는 가짜. fail에는 출처 이름('OpenAI', 'GitHub:mcp', 'Hacker News')을 준다."""

    def __init__(self, cfg, fail=(), feed=FEED.encode("utf-8"), github=GITHUB):
        self.cfg = cfg
        self.feed = feed
        self.github = github
        self.fail = set(fail)
        self.calls = []
        self.headers_seen = []

    def get_bytes(self, url):
        self.calls.append(url)
        for feed in self.cfg["rss"]:
            if feed["url"] == url:
                if feed["name"] in self.fail:
                    raise RuntimeError("HTTP 404")
                return self.feed
        raise AssertionError(f"unexpected text url {url}")

    def get_json(self, url, headers=None):
        self.calls.append(url)
        self.headers_seen.append(headers)
        if "api.github.com" in url:
            for topic in self.cfg["github_topics"]:
                if f"topic:{topic}+" in url and f"GitHub:{topic}" in self.fail:
                    raise RuntimeError("HTTP 403")
            return self.github
        if "hn.algolia.com" in url:
            if "Hacker News" in self.fail:
                raise RuntimeError("timeout")
            return HN
        raise AssertionError(f"unexpected json url {url}")


def run(tmp_path, cfg=None, stars=None, fail=(), http=None, today=TODAY):
    cfg = cfg or make_cfg()
    stars_path = tmp_path / "stars.json"
    if stars is not None:
        stars_path.write_text(json.dumps(stars), encoding="utf-8")
    http = http or FakeHttp(cfg, fail=fail)
    return collect_all(cfg, today, stars_path, http, now_utc=NOW), stars_path, http


def by_kind(out, kind):
    return [c for c in out["candidates"] if c["kind"] == kind]


def test_rss_items_older_than_48h_dropped(tmp_path):
    out, _, _ = run(tmp_path)
    articles = by_kind(out, "article")
    titles = [c["title"] for c in articles]
    assert titles == ["Fresh post one", "Fresh post two", "Almost stale post (47h)"]  # 최신순
    # 같은 글이 두 피드에 있어도 한 건
    urls = [c["url"] for c in articles]
    assert len(urls) == len(set(urls)) == 3
    assert articles[0]["url"] == "https://example.com/posts/one"  # utm 제거
    assert articles[0]["source"] == "OpenAI"
    assert articles[0]["published"].startswith("2026-10-27T12:00:00")


def test_repo_star_delta_from_snapshot(tmp_path):
    out, stars_path, _ = run(tmp_path, stars={"example/alpha": 120})
    alpha = next(c for c in by_kind(out, "repo") if c["title"].startswith("example/alpha"))
    assert alpha["stars"] == 300
    assert alpha["stars_delta"] == 180
    saved = json.loads(stars_path.read_text(encoding="utf-8"))
    assert saved["example/alpha"] == {"stars": 300, "date": "2026-10-28", "prev_stars": 120, "prev_date": None}
    assert saved["example/beta"] == {"stars": 900, "date": "2026-10-28", "prev_stars": None, "prev_date": None}


def test_first_seen_repo_has_no_delta(tmp_path):
    out, stars_path, _ = run(tmp_path)
    repos = by_kind(out, "repo")
    assert len(repos) == 3  # 두 주제에서 나온 같은 저장소는 한 건
    assert all(c["stars_delta"] is None for c in repos)
    assert [c["stars"] for c in repos] == [900, 300, 40]  # delta가 없으면 stars 내림차순
    assert all(c["source"] == "GitHub" for c in repos)
    raw = stars_path.read_bytes().decode("utf-8")
    assert "\r" not in raw and raw.endswith("\n")
    assert list(json.loads(raw)) == sorted(json.loads(raw))


def test_repos_sorted_by_delta_before_stars(tmp_path):
    out, _, _ = run(tmp_path, stars={"example/alpha": 100, "example/beta": 890})
    names = [c["title"].split(":")[0] for c in by_kind(out, "repo")]
    assert names[0] == "example/alpha"  # delta 200 > 10


def test_existing_snapshot_entries_are_kept(tmp_path):
    _, stars_path, _ = run(tmp_path, stars={"old/repo": 7})
    saved = json.loads(stars_path.read_text(encoding="utf-8"))
    assert saved["old/repo"]["stars"] == 7 and saved["example/gamma"]["stars"] == 40


def test_same_day_rerun_keeps_same_delta(tmp_path):
    first, stars_path, _ = run(tmp_path, stars={"example/alpha": 120})
    second, _, _ = run(tmp_path)  # 같은 스냅샷 파일, 같은 날
    third, _, _ = run(tmp_path)
    for out in (second, third):
        alpha = next(c for c in by_kind(out, "repo") if c["title"].startswith("example/alpha"))
        assert alpha["stars_delta"] == 180
    assert [c["stars_delta"] for c in by_kind(first, "repo")] == [c["stars_delta"] for c in by_kind(second, "repo")]
    saved = json.loads(stars_path.read_text(encoding="utf-8"))
    assert saved["example/alpha"]["prev_stars"] == 120


def test_same_day_rerun_of_first_seen_repo_stays_none(tmp_path):
    run(tmp_path)
    again, _, _ = run(tmp_path)
    assert all(c["stars_delta"] is None for c in by_kind(again, "repo"))


def test_same_day_rerun_updates_current_stars(tmp_path):
    run(tmp_path, stars={"example/alpha": 120})
    grown = {"items": [{**GITHUB["items"][0], "stargazers_count": 330}]}
    out, stars_path, _ = run(tmp_path, http=FakeHttp(make_cfg(), github=grown))
    alpha = by_kind(out, "repo")[0]
    assert alpha["stars_delta"] == 210  # 기준은 여전히 120
    assert json.loads(stars_path.read_text(encoding="utf-8"))["example/alpha"]["stars"] == 330


def test_next_day_uses_updated_baseline(tmp_path):
    run(tmp_path, stars={"example/alpha": 120})
    grown = {"items": [{**GITHUB["items"][0], "stargazers_count": 350}]}
    tomorrow = date(2026, 10, 29)
    out, stars_path, _ = run(tmp_path, today=tomorrow, http=FakeHttp(make_cfg(), github=grown))
    alpha = by_kind(out, "repo")[0]
    assert alpha["stars_delta"] == 50  # 어제 기록한 300 이 기준
    saved = json.loads(stars_path.read_text(encoding="utf-8"))["example/alpha"]
    assert saved == {"stars": 350, "date": "2026-10-29", "prev_stars": 300, "prev_date": "2026-10-28"}
    # 같은 날 다시 돌려도 50
    again, _, _ = run(tmp_path, today=tomorrow, http=FakeHttp(make_cfg(), github=grown))
    assert by_kind(again, "repo")[0]["stars_delta"] == 50


def test_github_query_and_token(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    _, _, http = run(tmp_path)
    gh = [u for u in http.calls if "api.github.com" in u]
    assert len(gh) == 2
    assert "topic:mcp+created:>=2026-09-28" in gh[0]
    assert "sort=stars&order=desc&per_page=20" in gh[0]
    assert all(h and h["Authorization"] == "Bearer tok" for h in http.headers_seen[:2])
    monkeypatch.delenv("GITHUB_TOKEN")
    _, _, http2 = run(tmp_path)
    assert not any(h and "Authorization" in h for h in http2.headers_seen)


def test_hn_keyword_filter(tmp_path):
    out, _, http = run(tmp_path)
    hn = {c["title"]: c for c in by_kind(out, "hn")}
    # "said" 안의 ai 는 키워드가 아니다
    assert set(hn) == {"Show HN: A new LLM agent framework", "MCP servers explained"}
    assert hn["MCP servers explained"]["url"] == "https://news.ycombinator.com/item?id=1004"
    assert all(c["source"] == "Hacker News" for c in hn.values())
    url = next(u for u in http.calls if "hn.algolia.com" in u)
    since = int(NOW.timestamp()) - 24 * 3600
    assert f"created_at_i>{since},points>100" in url


def test_hn_keyword_matches_plurals_but_not_inside_words(tmp_path):
    hn = {"hits": [
        {"objectID": "1", "title": "Why LLMs fail", "url": "https://example.org/a", "points": 200,
         "created_at": "2026-10-27T10:00:00.000Z"},
        {"objectID": "2", "title": "Agents everywhere", "url": "https://example.org/b", "points": 200,
         "created_at": "2026-10-27T09:00:00.000Z"},
        {"objectID": "3", "title": "Agentic coding in practice", "url": "https://example.org/c", "points": 200,
         "created_at": "2026-10-27T08:00:00.000Z"},
        {"objectID": "4", "title": "He said it was a mainstay", "url": "https://example.org/d", "points": 200,
         "created_at": "2026-10-27T07:00:00.000Z"},
    ]}

    class Hn(FakeHttp):
        def get_json(self, url, headers=None):
            return hn if "hn.algolia.com" in url else {"items": []}

    cfg = make_cfg()
    out, _, _ = run(tmp_path, cfg=cfg, http=Hn(cfg))
    assert [c["title"] for c in by_kind(out, "hn")] == [
        "Why LLMs fail", "Agents everywhere", "Agentic coding in practice"]


def test_korean_feed_bytes_without_charset_parse_correctly(tmp_path):
    korean = (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>피드</title>'
        "<item><title>한글 제목 테스트</title><link>https://example.com/ko</link>"
        "<pubDate>Tue, 27 Oct 2026 12:00:00 GMT</pubDate></item></channel></rss>"
    ).encode("utf-8")
    cfg = make_cfg(rss=[{"name": "KR", "url": "https://feeds.example.com/kr.xml"}])
    out, _, _ = run(tmp_path, cfg=cfg, http=FakeHttp(cfg, feed=korean))
    assert [c["title"] for c in by_kind(out, "article")] == ["한글 제목 테스트"]


def test_requests_http_get_bytes_returns_raw_content(monkeypatch):
    from jogan import collect

    class Resp:
        content = "한글".encode("utf-8")
        text = "í"  # charset 없이 .text 로 읽으면 이렇게 깨진다

        def raise_for_status(self):
            pass

    monkeypatch.setattr(collect.requests, "get", lambda url, headers, timeout: Resp())
    assert collect.RequestsHttp().get_bytes("https://example.com/x").decode("utf-8") == "한글"


def test_one_source_failure_does_not_abort(tmp_path):
    out, _, _ = run(tmp_path, fail={"OpenAI"})
    assert out["failed_sources"][0]["source"] == "OpenAI"
    assert "404" in out["failed_sources"][0]["error"]
    assert len(out["candidates"]) > 0
    assert out["date"] == "2026-10-28"


def test_github_and_hn_failures_are_recorded(tmp_path):
    out, _, _ = run(tmp_path, fail={"GitHub:mcp", "Hacker News"})
    names = [f["source"] for f in out["failed_sources"]]
    assert names == ["GitHub:mcp", "Hacker News"]
    assert len(by_kind(out, "repo")) == 3  # 다른 주제가 살아 있다
    assert by_kind(out, "hn") == []


def test_all_sources_failing_returns_empty(tmp_path):
    names = {"OpenAI", "Other", "GitHub:mcp", "GitHub:ai-agents", "Hacker News"}
    out, _, _ = run(tmp_path, fail=names)
    assert out["candidates"] == []
    assert len(out["failed_sources"]) == 5


def test_non_feed_response_counts_as_failure(tmp_path):
    cfg = make_cfg()

    class Html(FakeHttp):
        def get_bytes(self, url):
            return b"<html><body>not a feed</body></html>"

    out, _, _ = run(tmp_path, cfg=cfg, http=Html(cfg))
    assert {f["source"] for f in out["failed_sources"]} == {"OpenAI", "Other"}


def test_candidates_capped_at_max(tmp_path):
    out, _, _ = run(tmp_path, cfg=make_cfg(max_candidates=4))
    assert len(out["candidates"]) == 4
    # 한 종류가 자리를 독차지하지 않는다
    assert {c["kind"] for c in out["candidates"]} == {"article", "repo", "hn"}


def test_candidate_ids_are_sequential(tmp_path):
    out, _, _ = run(tmp_path)
    ids = [c["id"] for c in out["candidates"]]
    assert ids == [f"c{i:03d}" for i in range(1, len(ids) + 1)]
    assert len(ids) == 3 + 3 + 2
    assert all(c["text_file"] is None for c in out["candidates"])


# ---------- 출처별 돌려 뽑기 · 갈래 · Hugging Face ----------

def _rss(*items):
    """(제목, 주소, RFC822 날짜) 목록으로 RSS 바이트를 만든다."""
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><pubDate>{d}</pubDate></item>" for t, u, d in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>f</title>{body}</channel></rss>'.encode()


class FeedsHttp(FakeHttp):
    """피드 주소마다 다른 응답을 주고, Hugging Face API 응답도 준다."""

    def __init__(self, cfg, feeds, papers=None, models=None, fail=()):
        super().__init__(cfg, fail=fail)
        self.feeds, self.papers, self.models = feeds, papers, models

    def get_bytes(self, url):
        self.calls.append(url)
        return self.feeds[url]

    def get_json(self, url, headers=None):
        if "huggingface.co/api/daily_papers" in url:
            self.calls.append(url)
            if "Hugging Face Papers" in self.fail:
                raise RuntimeError("HTTP 500")
            return self.papers
        if "huggingface.co/api/models" in url:
            self.calls.append(url)
            if "Hugging Face Models" in self.fail:
                raise RuntimeError("HTTP 500")
            return self.models
        return super().get_json(url, headers)


BUSY = "https://feeds.example.com/busy.xml"
QUIET = "https://feeds.example.com/quiet.xml"


def test_articles_round_robin_by_source_and_carry_group(tmp_path):
    cfg = make_cfg(rss=[{"name": "Busy", "group": "국내", "url": BUSY},
                        {"name": "Quiet", "group": "공식", "url": QUIET}])
    feeds = {
        BUSY: _rss(("b1", "https://example.com/b1", "Tue, 27 Oct 2026 20:00:00 GMT"),
                   ("b2", "https://example.com/b2", "Tue, 27 Oct 2026 19:00:00 GMT"),
                   ("b3", "https://example.com/b3", "Tue, 27 Oct 2026 18:00:00 GMT")),
        QUIET: _rss(("q1", "https://example.com/q1", "Mon, 26 Oct 2026 08:00:00 GMT")),
    }
    out, _, _ = run(tmp_path, cfg=cfg, http=FeedsHttp(cfg, feeds))
    articles = by_kind(out, "article")
    # 글이 많은 출처의 둘째 글보다, 조용한 출처의 첫 글이 먼저 온다
    assert [c["title"] for c in articles] == ["b1", "q1", "b2", "b3"]
    assert [c["group"] for c in articles] == ["국내", "공식", "국내", "국내"]
    assert {c["group"] for c in by_kind(out, "repo")} == {"저장소"}
    assert {c["group"] for c in by_kind(out, "hn")} == {"커뮤니티"}


def test_feed_per_round_takes_more_each_pass(tmp_path):
    cfg = make_cfg(rss=[{"name": "Busy", "url": BUSY, "per_round": 2}, {"name": "Quiet", "url": QUIET}])
    day = "Tue, 27 Oct 2026"
    feeds = {
        BUSY: _rss(*[(f"b{i}", f"https://example.com/b{i}", f"{day} {20 - i}:00:00 GMT") for i in (1, 2, 3)]),
        QUIET: _rss(*[(f"q{i}", f"https://example.com/q{i}", f"{day} {10 - i}:00:00 GMT") for i in (1, 2)]),
    }
    out, _, _ = run(tmp_path, cfg=cfg, http=FeedsHttp(cfg, feeds))
    assert [c["title"] for c in by_kind(out, "article")] == ["b1", "b2", "q1", "b3", "q2"]


def test_feed_can_override_max_age(tmp_path):
    old = ("old", "https://example.com/old", "Sat, 24 Oct 2026 21:00:00 GMT")  # 72시간 전
    cfg = make_cfg(rss=[{"name": "Slow", "url": BUSY, "max_age_hours": 96},
                        {"name": "Fast", "url": QUIET}])
    feeds = {BUSY: _rss(old), QUIET: _rss(("old2", "https://example.com/old2", old[2]))}
    out, _, _ = run(tmp_path, cfg=cfg, http=FeedsHttp(cfg, feeds))
    assert [c["title"] for c in by_kind(out, "article")] == ["old"]


def _paper(pid, title, upvotes, when):
    return {"title": title, "publishedAt": when,
            "paper": {"id": pid, "title": title, "upvotes": upvotes, "submittedOnDailyAt": when}}


def _model(mid, likes, created, task="text-generation"):
    return {"id": mid, "likes": likes, "createdAt": created, "pipeline_tag": task}


HF_CFG = {"hf_papers": {"limit": 2, "within_days": 4}, "hf_models": {"limit": 2, "created_within_days": 30}}
PAPERS = [
    _paper("2610.00001", "Low votes", 1, "2026-10-27T00:00:00.000Z"),
    _paper("2610.00002", "Top  votes", 40, "2026-10-26T00:00:00.000Z"),
    _paper("2610.00003", "Mid votes", 9, "2026-10-25T00:00:00.000Z"),
    _paper("2610.00004", "Too old", 99, "2026-10-01T00:00:00.000Z"),
    {"title": "no id", "paper": {}},
]
MODELS = [
    _model("lab/Base-7B", 500, "2026-10-20T00:00:00.000Z"),
    _model("repack/Base-7B-GGUF", 300, "2026-10-21T00:00:00.000Z"),
    _model("repack/Base-7B-4bit", 200, "2026-10-21T00:00:00.000Z"),
    _model("lab/Old-Model", 900, "2026-01-01T00:00:00.000Z"),
    _model("lab/Speech-2", 80, "2026-10-22T00:00:00.000Z", task=""),
    _model("lab/Third", 70, "2026-10-23T00:00:00.000Z"),
]


def run_hf(tmp_path, fail=(), **over):
    cfg = make_cfg(rss=[], **HF_CFG, **over)
    http = FeedsHttp(cfg, {}, papers=PAPERS, models=MODELS, fail=fail)
    return run(tmp_path, cfg=cfg, http=http)[0]


def test_hf_papers_recent_sorted_by_upvotes(tmp_path):
    papers = by_kind(run_hf(tmp_path), "paper")
    assert [c["title"] for c in papers] == ["Top votes", "Mid votes"]  # 오래된 것·id 없는 것은 빠지고 2건까지
    assert papers[0]["url"] == "https://huggingface.co/papers/2610.00002"
    assert papers[0]["stars"] == 40 and papers[0]["source"] == "Hugging Face Papers"
    assert papers[0]["group"] == "연구" and papers[0]["published"].startswith("2026-10-26")


def test_hf_models_skip_repacks_and_old(tmp_path):
    models = by_kind(run_hf(tmp_path), "model")
    assert [c["title"] for c in models] == ["lab/Base-7B: text-generation", "lab/Speech-2"]
    assert models[0]["url"] == "https://huggingface.co/lab/Base-7B"
    assert models[0]["stars"] == 500 and models[0]["group"] == "모델"


def test_hf_failures_are_recorded_and_others_continue(tmp_path):
    out = run_hf(tmp_path, fail={"Hugging Face Papers", "Hugging Face Models"})
    assert [f["source"] for f in out["failed_sources"]] == ["Hugging Face Papers", "Hugging Face Models"]
    assert len(by_kind(out, "repo")) == 3


def test_hf_is_skipped_when_not_configured(tmp_path):
    out, _, http = run(tmp_path)
    assert not any("huggingface.co" in u for u in http.calls)
    assert by_kind(out, "paper") == [] and by_kind(out, "model") == []


def test_article_weight_and_repo_limit(tmp_path):
    cfg = make_cfg(rss=[{"name": "Busy", "url": BUSY}], article_weight=2, repo_limit=1, max_candidates=5)
    feeds = {BUSY: _rss(*[(f"b{i}", f"https://example.com/b{i}", f"Tue, 27 Oct 2026 {20 - i}:00:00 GMT")
                          for i in range(5)])}
    out, _, _ = run(tmp_path, cfg=cfg, http=FeedsHttp(cfg, feeds))
    kinds = [c["kind"] for c in out["candidates"]]
    assert kinds == ["article", "article", "repo", "hn", "article"]  # 한 바퀴에 기사 둘, 저장소는 1건뿐


def test_undated_feed_gives_only_its_first_items(tmp_path):
    items = "".join(f"<item><title>글 {n}</title><link>https://undated.example/{n}</link></item>" for n in range(5))
    feed = f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{items}</channel></rss>'.encode()
    url = "https://feeds.example.com/undated.xml"

    def urls(**extra):
        cfg = make_cfg(rss=[{"name": "Undated", "url": url, **extra}])
        out = collect_all(cfg, TODAY, tmp_path / "stars.json", FakeHttp(cfg, feed=feed), now_utc=NOW)
        return [(c["url"], c["published"]) for c in out["candidates"] if c["source"] == "Undated"]

    assert urls() == []
    assert urls(undated_take=2) == [("https://undated.example/0", None), ("https://undated.example/1", None)]
