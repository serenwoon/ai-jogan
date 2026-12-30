import json
from pathlib import Path

from jogan import cli
from jogan.dates import load_site_config
from jogan.digest import load_digest
from jogan.extra import parse_extra
from jogan.render import render_email

ROOT = Path(__file__).resolve().parents[1]
SITE = load_site_config(ROOT)
OK = load_digest(ROOT / "tests" / "fixtures" / "digest_ok.json")
NOTE = """---
title: 숨김머리
---

# 비공개 주간 2026-W43

> [!summary]
> 요약 문장

## 세 건

### 1. 첫 건
- 내용 **굵게(말)**: 풀이 [출처](https://e.com/a?b=1&c=2) · [[다른 노트|표시]]
- <script>x</script> [나쁜](javascript:alert(1))
"""


def test_parse_extra_converts_and_escapes():
    extra = parse_extra(NOTE)
    assert extra["title"] == "비공개 주간 2026-W43"
    body = str(extra["body"])
    assert "숨김머리" not in body and "[!summary]" not in body and "요약 문장" in body
    assert '굵게(말)</strong>' in body and 'href="https://e.com/a?b=1&amp;c=2"' in body
    assert "표시" in body and "[[" not in body
    assert "<script" not in body and 'href="javascript' not in body
    assert parse_extra("") is None and parse_extra("# 제목만") is None and parse_extra("- 제목 없음") is None


def test_email_without_extra_is_unchanged():
    assert "메일 끝에" not in render_email(OK, SITE)[1]


def test_extra_goes_to_mail_only(tmp_path, capsys):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "site.json").write_bytes((ROOT / "config" / "site.json").read_bytes())
    folder = tmp_path / "issues" / OK["date"]
    folder.mkdir(parents=True)
    (folder / "digest.json").write_text(json.dumps(OK, ensure_ascii=False), encoding="utf-8")
    (tmp_path / ".work").mkdir()
    (tmp_path / ".work" / "extra.md").write_text(NOTE, encoding="utf-8")
    assert cli.main(["render", "--date", OK["date"]], root=tmp_path) == 0
    assert "요약 문장" in (tmp_path / ".work" / "email.html").read_text(encoding="utf-8")
    assert "요약 문장" in (tmp_path / ".work" / "email.txt").read_text(encoding="utf-8")
    for top in ("docs", "issues"):
        for p in (tmp_path / top).rglob("*"):
            if p.is_file():
                assert "비공개 주간".encode() not in p.read_bytes() and "요약 문장".encode() not in p.read_bytes(), p
    assert "요약 문장" not in capsys.readouterr().out


def test_workflow_keeps_token_in_one_publish_step():
    text = (ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert text.count("secrets.EXTRA_TOKEN") == 1
    publish = text[text.index("\n  publish:"):text.index("\n  notify:")]
    assert publish.index("- id: extra") < publish.index("secrets.EXTRA_TOKEN") < publish.index("- id: render")
    assert "git add -A -- data issues docs\n" in publish  # .work/ 는 올리지 않는다
    assert ".work/" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()
