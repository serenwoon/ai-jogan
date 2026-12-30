import json
from datetime import date
from pathlib import Path

from jogan.digest import load_digest
from jogan.history import find_duplicates, recent_keys

FIX = Path(__file__).resolve().parent / "fixtures"
TODAY = date(2026, 10, 28)


def put_digest(issues_dir, day, url_by_id):
    """issues/<day>/digest.json 에 id: url 목록으로 간단한 digest를 쓴다."""
    d = load_digest(FIX / "digest_ok.json")
    d["date"] = day
    for corner in d["corners"].values():
        corner["items"] = []
    items = d["corners"]["one_line"]["items"]
    for item_id, url in url_by_id.items():
        items.append({"id": item_id, "title": "t", "summary": "s", "tags": [], "detail": {},
                      "sources": [{"title": "x", "url": url}]})
    folder = issues_dir / day
    folder.mkdir(parents=True)
    (folder / "digest.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def test_dedupe_ignores_same_date(tmp_path):
    put_digest(tmp_path, "2026-10-28", {"a": "https://example.com/today"})
    assert recent_keys(tmp_path, TODAY) == set()


def test_dedupe_finds_url_from_3_days_ago(tmp_path):
    put_digest(tmp_path, "2026-10-25", {"a": "https://Example.com/post/?utm_source=x"})
    keys = recent_keys(tmp_path, TODAY)
    assert keys == {"https://example.com/post"}
    d = load_digest(FIX / "digest_ok.json")
    first = d["corners"]["one_line"]["items"][0]
    first["sources"][0]["url"] = "https://example.com/post#top"
    assert find_duplicates(d, keys) == [first["id"]]


def test_window_is_thirty_days_before_today(tmp_path):
    put_digest(tmp_path, "2026-09-28", {"a": "https://example.com/thirty"})      # 30일 전: 포함
    put_digest(tmp_path, "2026-09-27", {"a": "https://example.com/thirty-one"})  # 31일 전: 제외
    put_digest(tmp_path, "2026-10-29", {"a": "https://example.com/future"})      # 미래: 제외
    assert recent_keys(tmp_path, TODAY) == {"https://example.com/thirty"}
    assert recent_keys(tmp_path, TODAY, days=7) == set()


def test_missing_and_broken_files_are_skipped(tmp_path):
    put_digest(tmp_path, "2026-10-27", {"a": "https://example.com/ok"})
    (tmp_path / "2026-10-26").mkdir()  # digest.json 없음
    broken = tmp_path / "2026-10-25"
    broken.mkdir()
    (broken / "digest.json").write_text("{", encoding="utf-8")
    odd = tmp_path / "2026-10-24"
    odd.mkdir()
    (odd / "digest.json").write_text('{"corners": [1]}', encoding="utf-8")
    assert recent_keys(tmp_path, TODAY) == {"https://example.com/ok"}
    assert recent_keys(tmp_path / "nope", TODAY) == set()


def test_all_sources_of_an_item_are_keys(tmp_path):
    folder = tmp_path / "2026-10-27"
    folder.mkdir()
    d = load_digest(FIX / "digest_ok.json")
    (folder / "digest.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    keys = recent_keys(tmp_path, TODAY)
    assert "https://example.org/blog/minutes-report" in keys
    assert "http://example.org/templates/weekly" in keys


def test_find_duplicates_none_and_multiple():
    d = load_digest(FIX / "digest_ok.json")
    assert find_duplicates(d, set()) == []
    keys = {"https://example.com/skills/spec", "https://github.com/example/prompt-lint"}
    assert find_duplicates(d, keys) == ["skills-open-spec", "prompt-linter"]


# ---------- 용어 · 지난 제목 ----------

def put_full(issues_dir, day, term=None):
    d = load_digest(FIX / "digest_ok.json")
    d["date"] = day
    if term is not None:
        d["corners"]["term"]["items"][0]["title"] = term
    folder = issues_dir / day
    folder.mkdir(parents=True)
    (folder / "digest.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def test_term_key_ignores_gloss_spacing_and_case():
    from jogan.history import term_key
    assert term_key("양자내성암호(PQC)") == term_key("양자내성암호 (pqc)") == term_key(" 양자 내성 암호 ") == "양자내성암호"
    assert term_key("RAG") == "rag" and term_key(None) == ""


def test_recent_terms_and_repeats(tmp_path):
    from jogan.history import find_repeated_terms, recent_terms
    put_full(tmp_path, "2026-10-20", term="양자내성암호(PQC)")
    put_full(tmp_path, "2026-09-20", term="너무 오래된 용어")  # 38일 전
    terms = recent_terms(tmp_path, TODAY)
    assert terms == {"양자내성암호": "양자내성암호(PQC)"}
    today = load_digest(FIX / "digest_ok.json")
    assert find_repeated_terms(today, terms) == []
    today["corners"]["term"]["items"][0]["title"] = "양자내성암호"
    assert find_repeated_terms(today, terms) == ["양자내성암호"]


def test_recent_titles_newest_first_in_corner_order(tmp_path):
    from jogan.history import recent_titles
    d = put_full(tmp_path, "2026-10-27")
    put_full(tmp_path, "2026-10-25", term="이틀 전 용어")
    put_full(tmp_path, "2026-10-10")  # 18일 전: 제목 목록(14일)에는 없다
    rows = recent_titles(tmp_path, TODAY)
    assert {r[0] for r in rows} == {"2026-10-27", "2026-10-25"}
    assert rows[0] == ("2026-10-27", "one_line", d["corners"]["one_line"]["items"][0]["title"])
    assert [r[1] for r in rows[1:4]] == ["plan", "tech", "briefs"]
    assert ("2026-10-25", "term", "이틀 전 용어") in rows


def test_old_issue_without_new_corners_is_read(tmp_path):
    from jogan.history import recent_terms, recent_titles
    d = load_digest(FIX / "digest_ok.json")
    del d["corners"]["plan"], d["corners"]["tech"], d["corners"]["briefs"], d["lead"]
    folder = tmp_path / "2026-10-27"
    folder.mkdir()
    (folder / "digest.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert len(recent_keys(tmp_path, TODAY)) >= 5
    assert len(recent_terms(tmp_path, TODAY)) == 1
    assert [r[1] for r in recent_titles(tmp_path, TODAY)][:2] == ["one_line", "automation"]
