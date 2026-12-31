"""다른 판(`--edition finance`)이 finance/ 를 뿌리로 돌고 AI 조간과 섞이지 않는지."""
import json
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from jogan import cli
from jogan.collect import _collect_rss, _title_wanted
from jogan.digest import CORNERS

REPO = Path(__file__).resolve().parents[1]
DAY = date(2026, 12, 31)


def _item(item_id, light=False):
    item = {"id": item_id, "title": f"{item_id} 제목", "summary": "요약", "tags": [],
            "sources": [{"title": "원문", "url": f"https://example.com/{item_id}"}]}
    if not light:
        item["detail"] = {k: "내용" for k in ("what", "why_now", "use_at_work", "lesson", "caution")}
    return item


@pytest.fixture
def root(tmp_path):
    for name in ("prompts", "finance/prompts", "finance/config"):
        shutil.copytree(REPO / name, tmp_path / name)
    ai = {"date": "2026-12-31", "corners": {"tech": {"items": [_item("ai-only")], "empty_note": None}}}
    (tmp_path / "issues/2026-12-31").mkdir(parents=True)
    (tmp_path / "issues/2026-12-31/digest.json").write_text(json.dumps(ai), encoding="utf-8")
    digest = {"date": "2026-12-31", "headline": "금융 제목", "lead": "요지",
              "corners": {k: {"items": [_item(f"{k.replace('_', '-')}-1", k == "briefs")], "empty_note": None}
                          for k in CORNERS}}
    (tmp_path / "finance/issues/2026-12-31").mkdir(parents=True)
    (tmp_path / "finance/issues/2026-12-31/digest.json").write_text(json.dumps(digest), encoding="utf-8")
    return tmp_path


def _run(root, *args):
    return cli.main([args[0], "--edition", "finance", "--date", DAY.isoformat(), *args[1:]], root=root)


def test_render_goes_to_its_own_folder_with_its_own_names(root):
    assert _run(root, "check") == 0
    assert _run(root, "render") == 0
    mail = (root / "finance/.work/email.html").read_text(encoding="utf-8")
    assert "규제·감독" in mail and "깃허브" not in mail and "AI 기획" not in mail
    assert "https://serenwoon.github.io/ai-jogan/finance/2026-12-31/one-line-1.html" in mail
    assert (root / "finance/.work/email_subject.txt").read_text(encoding="utf-8").startswith("금융 조간 12/31(목)")
    page = (root / "docs/finance/2026-12-31/index.html").read_text(encoding="utf-8")
    assert "url(../../font/paperlogy-4.woff2)" in page
    assert "url(../font/paperlogy-4.woff2)" in (root / "docs/finance/index.html").read_text(encoding="utf-8")
    assert not (root / "docs/index.html").exists()


@pytest.mark.parametrize("kind", ["daily", "polish"])
def test_prompt_paths_point_into_edition(root, kind):
    assert _run(root, "prompt", "--kind", kind) == 0
    text = (root / "finance/.work/prompt.md").read_text(encoding="utf-8")
    assert "`finance/issues/2026-12-31/digest.json`" in text
    assert "`issues/" not in text
    for token in ("{style}", "{date}", "{recent_titles}", "{sibling_titles}", "{draft_path}"):
        assert token not in text
    if kind == "daily":
        assert "ai-only 제목" in text and "`finance/data/2026-12-31/candidates.json`" in text


def test_title_filter():
    feed = {"title_any": ["은행"], "title_none": ["[인사]"]}
    assert _title_wanted("은행 대출 재개", feed)
    assert not _title_wanted("[인사] 은행", feed)
    assert not _title_wanted("정수기 출시", feed)
    assert _title_wanted("아무 제목", {})


def test_date_without_space_after_comma():
    class Http:
        def get_bytes(self, url):
            return ('<rss version="2.0"><channel><title>t</title><item><title>대출</title><link>https://e.com/1</link>'
                    "<pubDate>Thu,31 Dec 2026 10:08:34 +0900</pubDate></item></channel></rss>").encode()

    got = _collect_rss({"name": "x", "url": "u"}, datetime(2026, 12, 31, 5, tzinfo=UTC), timedelta(hours=30), Http())
    assert got[0]["published"] == "2026-12-31T01:08:34+00:00"


@pytest.mark.parametrize("day,hours", [(date(2027, 1, 4), 84), (date(2027, 1, 5), 30)])
def test_monday_looks_back_over_weekend(root, monkeypatch, day, hours):
    from jogan import collect
    seen = {}

    def fake(cfg, *_):
        seen.update(cfg)
        return {"date": day.isoformat(), "candidates": [], "failed_sources": []}

    monkeypatch.setattr(collect, "collect_all", fake)
    assert cli.main(["collect", "--edition", "finance", "--date", day.isoformat()], root=root) == 0
    assert seen["rss_max_age_hours"] == hours


def test_failure_mail_names_the_edition(root, monkeypatch):
    sent = []
    monkeypatch.setattr(cli, "send_mail", lambda subject, *a: sent.append(subject))
    assert _run(root, "fail-mail", "--stage", "edit", "--run-url", "https://example.com") == 0
    assert sent == ["금융 조간 12/31(목) — 실패"]
