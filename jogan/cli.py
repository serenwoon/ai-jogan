"""하위 명령: collect prompt pick check images render send fail-mail check-weekly.

`python -m jogan.cli <명령> [--date YYYY-MM-DD]` — 날짜를 안 주거나 빈 값이면 KST 오늘.
워크플로가 단계마다 하나씩 부른다. 실패는 종료 코드 1과 한국어 메시지로 알리고 추적 정보는 찍지 않는다.

수집·렌더 모듈(feedparser·requests·trafilatura·jinja2)은 그 명령 안에서만 불러온다.
의존성 설치가 실패한 날에도 `fail-mail`은 표준 라이브러리만으로 돌아야 하기 때문이다.
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from jogan.dates import kst_today, load_site_config, previous_iso_week
from jogan.digest import (CORNER_LABELS, CORNERS, LIGHT_CORNERS, DigestError, corner_of, load_digest,
                          validate_digest)
from jogan.history import (RECENT_DAYS, find_duplicates, find_repeated_terms, recent_keys,
                           recent_terms, recent_titles)
from jogan.mail import MailConfigError, failure_mail, send_mail
from jogan.polish import polish_problems, style_notes
from jogan.weekly import validate_weekly

REPO_ROOT = Path(__file__).resolve().parents[1]
WORK = ".work"
TEXTS_DIR = f"{WORK}/texts"
# 다른 판. `--edition finance` 면 저장소의 finance/ 를 뿌리로 삼아 같은 단계를 돈다(finance/config · prompts · issues · data).
EDITIONS = ("finance",)
MAIL_FILES = ("email_subject.txt", "email.html", "email.txt")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _write_json(path: Path, data) -> None:
    _write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _site(root: Path) -> dict:
    """그 판의 config/site.json. 없으면 빈 사전(기본값으로 돈다)."""
    try:
        site = load_site_config(root)
    except (OSError, ValueError):
        return {}
    return site if isinstance(site, dict) else {}


def _prefix(root: Path) -> str:
    """저장소 뿌리에서 이 판의 폴더까지(「finance/」). 기본 판은 빈 글. 편집자가 읽는 경로에 붙인다."""
    return _site(root).get("path_prefix", "")


def _shared_prompt(root: Path, name: str) -> Path:
    """그 판의 프롬프트. 없으면 기본 판의 것을 함께 쓴다(문체 기준·윤문)."""
    own = root / "prompts" / name
    return own if own.is_file() or not _prefix(root) else root.parent / "prompts" / name


def _digest_path(root: Path, day: date) -> Path:
    return root / "issues" / day.isoformat() / "digest.json"


# ---------- 명령 ----------

def cmd_collect(root: Path, day: date) -> int:
    from jogan import collect, fetch_text

    cfg = _read_json(root / "config" / "sources.json")
    if day.weekday() == 0 and "monday_max_age_hours" in cfg:  # 주말에 쉬는 판은 월요일에 금요일 저녁부터 본다
        cfg = {**cfg, "rss_max_age_hours": cfg["monday_max_age_hours"]}
    result = collect.collect_all(cfg, day, root / "data" / "stars.json", collect.RequestsHttp())

    work = root / WORK
    texts = work / "texts"
    for old in texts.glob("*.txt"):  # 같은 날 다시 돌 때 지난 실행의 본문이 섞이지 않게
        old.unlink()
    candidates = fetch_text.fetch_texts(result["candidates"], work, cfg["fetch_text_limit"],
                                        fetch_text.extract_url_text)
    for cand in candidates:
        if cand["text_file"]:  # fetch_texts 는 .work 기준 경로를 준다 → 저장소 뿌리 기준으로
            cand["text_file"] = f"{_prefix(root)}{WORK}/{cand['text_file']}"
    result["candidates"] = candidates

    _write_json(root / "data" / day.isoformat() / "candidates.json", result)
    with_text = sum(1 for c in candidates if c["text_file"])
    print(f"후보 {len(candidates)}건, 본문 {with_text}건, 실패한 출처 {len(result['failed_sources'])}곳")
    for failed in result["failed_sources"]:
        print(f"  실패: {failed['source']} — {failed['error']}")
    return 0


def _study_notes_text(root: Path) -> str:
    path = root / "config" / "study_notes.json"
    notes = _read_json(path) if path.is_file() else []
    return "\n".join(f"- {n['title']} — {n['topic']}" for n in notes)


def polished_rel(day: date) -> str:
    """윤문 단계가 쓰는 파일(저장소 뿌리 기준). 커밋하지 않고, publish 가 초안과 견준 뒤 골라 쓴다."""
    return f"issues/{day.isoformat()}/digest.polished.json"


def cmd_prompt(root: Path, day: date, kind: str, out: str = f"{WORK}/prompt.md") -> int:
    template = _shared_prompt(root, f"{kind}.md").read_text(encoding="utf-8")
    prefix = _prefix(root)
    labels = {**CORNER_LABELS, **_site(root).get("corner_labels", {})}
    keys = sorted(recent_keys(root / "issues", day))
    titles = [f"{d[5:]} | {labels.get(corner, corner)} | {title}"
              for d, corner, title in recent_titles(root / "issues", day)]
    terms = sorted(recent_terms(root / "issues", day).values())
    sibling = []
    if prefix:  # 같은 아침에 나가는 기본 판의 최근 제목. 같은 소식을 두 번 싣지 않게 한다
        sibling = [f"{d[5:]} | {title}" for d, _, title
                   in recent_titles(root.parent / "issues", day + timedelta(days=1), 4)]
    style = _shared_prompt(root, "style.md")  # 편집·윤문 프롬프트가 함께 쓰는 문체 기준
    values = {
        "{style}": style.read_text(encoding="utf-8").strip() if style.is_file() else "",
        "{date}": day.isoformat(),
        "{candidates_path}": f"{prefix}data/{day.isoformat()}/candidates.json",
        "{texts_dir}": prefix + TEXTS_DIR,
        "{sibling_titles}": "\n".join(sibling) if sibling else "(없음)",
        "{recent_keys}": "\n".join(keys) if keys else "(없음)",
        "{recent_titles}": "\n".join(titles) if titles else "(없음)",
        "{recent_terms}": "\n".join(terms) if terms else "(없음)",
        "{draft_path}": f"{prefix}issues/{day.isoformat()}/digest.json",
        "{polished_path}": prefix + polished_rel(day),
        "{study_notes}": _study_notes_text(root),
        "{week}": previous_iso_week(day),
    }
    text = template
    for token, value in values.items():  # str.format 은 스키마의 JSON 중괄호를 깨뜨린다
        text = text.replace(token, value)
    _write(root / out, text)
    print(f"{out} 를 썼다 ({kind}, {day.isoformat()})")
    return 0


def _problems(root: Path, day: date, digest: dict) -> list[str]:
    """스키마 · 30일 안에 나간 원문 · 30일 안에 푼 용어."""
    problems = validate_digest(digest, day)
    duplicates = find_duplicates(digest, recent_keys(root / "issues", day))
    problems += [f"항목 '{item_id}'의 출처가 최근 {RECENT_DAYS}일 안에 이미 나갔습니다."
                 for item_id in duplicates]
    repeated = find_repeated_terms(digest, recent_terms(root / "issues", day))
    problems += [f"1분 용어 '{title}'은(는) 최근 {RECENT_DAYS}일 안에 이미 풀었습니다." for title in repeated]
    return problems


def _print_style(digest: dict) -> None:
    notes = style_notes(digest)
    print(f"문체 점검(참고): 개조식에서 벗어난 문장 {len(notes)}건")
    for note in notes[:20]:
        print(f"  · {note}")


def cmd_check(root: Path, day: date) -> int:
    try:
        digest = load_digest(_digest_path(root, day))
    except DigestError as e:
        print(f"검사 실패: {e}")
        return 1
    problems = _problems(root, day, digest)
    if problems:
        print(f"검사 실패: {len(problems)}건")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"검사 통과: {day.isoformat()}")
    _print_style(digest)
    return 0


def cmd_pick(root: Path, day: date, polished: str) -> int:
    """윤문본이 검사를 통과하고 초안의 사실을 그대로 두었으면 그것을 그날 digest 로 삼는다.

    아니면 초안을 그대로 둔다. 윤문은 덤이라 어느 쪽이든 0으로 끝난다(초안은 뒤의 check 가 검사한다).
    """
    target = _digest_path(root, day)
    try:
        draft = load_digest(target)
    except DigestError as e:
        print(f"초안을 읽을 수 없어 고르지 않는다: {e}")
        return 0
    try:
        raw = Path(polished).read_bytes()
        candidate = load_digest(Path(polished))
    except (OSError, DigestError) as e:
        print(f"윤문본 없음 — 초안을 그대로 쓴다 ({e})")
        return 0
    problems = _problems(root, day, candidate) + polish_problems(draft, candidate)
    if problems:
        print(f"윤문본을 버리고 초안을 쓴다: {len(problems)}건")
        for p in problems:
            print(f"  - {p}")
        return 0
    before, after = len(style_notes(draft)), len(style_notes(candidate))
    target.write_bytes(raw)
    print(f"윤문본 채택: 개조식에서 벗어난 문장 {before}건 → {after}건")
    return 0


def cmd_check_weekly(root: Path, week: str) -> int:
    path = root / "weekly" / f"{week}.md"
    try:
        text = path.read_bytes().decode("utf-8")  # CR 을 잡으려고 줄바꿈 변환 없이 읽는다
    except (OSError, UnicodeDecodeError) as e:
        print(f"주간 노트를 읽을 수 없습니다: {path.relative_to(root)} ({e})")
        return 1
    problems = validate_weekly(text, week)
    if problems:
        print(f"주간 노트 검사 실패: {len(problems)}건")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"주간 노트 검사 통과: {week}")
    return 0


def _images_path(root: Path, day: date) -> Path:
    return root / "issues" / day.isoformat() / "images.json"


def cmd_images(root: Path, day: date) -> int:
    """항목마다 원문의 대표 사진 주소를 찾아 issues/<날짜>/images.json 에 쓴다. 못 찾아도 실패가 아니다."""
    from jogan import images

    try:
        digest = load_digest(_digest_path(root, day))
    except DigestError as e:
        print(f"사진 찾기 실패: {e}")
        return 1
    found = images.find_images(digest, images.fetch_page, images.image_ok)
    _write_json(_images_path(root, day), dict(sorted(found.items())))
    total = sum(len(corner_of(digest, k)["items"]) for k in CORNERS if k not in LIGHT_CORNERS)
    print(f"사진 {len(found)}/{total}건")
    return 0


def _load_images(root: Path, day: date) -> dict:
    try:
        return _read_json(_images_path(root, day))
    except (OSError, ValueError):
        return {}


def _load_extra(root: Path) -> dict | None:
    """발송 직전에 받아 둔 비공개 글(.work/extra.md). 없거나 못 읽으면 붙이지 않는다. 내용은 찍지 않는다."""
    from jogan.extra import parse_extra

    try:
        return parse_extra((root / WORK / "extra.md").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        print("덧붙일 글을 읽지 못해 빼고 렌더한다")
        return None


def cmd_render(root: Path, day: date) -> int:
    from jogan.render import html_to_text, render_email, render_site

    try:
        digest = load_digest(_digest_path(root, day))
    except DigestError as e:
        print(f"렌더 실패: {e}")
        return 1
    site = load_site_config(root)
    pictures = _load_images(root, day)
    render_site(digest, site, root / site.get("docs_dir", "docs"), root / "issues")  # 공개 웹에는 사진을 넘기지 않는다
    subject, html = render_email(digest, site, pictures, _load_extra(root))
    work = root / WORK
    _write(work / "email_subject.txt", subject + "\n")
    _write(work / "email.html", html)
    _write(work / "email.txt", html_to_text(html) + "\n")
    print(f"렌더 끝: docs/{day.isoformat()}/ · {WORK}/email.html")
    return 0


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _send(subject: str, html: str, text: str) -> int:
    try:
        send_mail(subject, html, text, os.environ)
    except MailConfigError as e:
        return _fail(f"발송 실패: {e}")
    except OSError as e:  # smtplib.SMTPException 도 OSError 다. 추적 정보 없이 한 줄만
        return _fail(f"발송 실패: 메일 서버와 주고받지 못했습니다 ({type(e).__name__}: {e})")
    print(f"발송 끝: {subject}")
    return 0


def cmd_send(root: Path) -> int:
    work = root / WORK
    try:
        subject, html, text = (
            (work / name).read_bytes().decode("utf-8") for name in MAIL_FILES
        )
    except OSError as e:
        return _fail(f"발송 실패: 렌더 결과가 없습니다 ({e})")
    return _send(subject.strip(), html, text)


def cmd_fail_mail(root: Path, day: date, stage: str, run_url: str) -> int:
    return _send(*failure_mail(day, stage, run_url, _site(root).get("mail_title", "AI 조간")))


# ---------- 인자 ----------

def _date_arg(value: str) -> date | None:
    if not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(f"날짜는 YYYY-MM-DD 형식이어야 합니다: {value!r}")


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--date", type=_date_arg, default=None,
                        help="YYYY-MM-DD. 없거나 빈 값이면 KST 오늘")
    common.add_argument("--edition", choices=EDITIONS, default=None, help="다른 판. 없으면 AI 조간")
    parser = argparse.ArgumentParser(prog="python -m jogan.cli", description="AI 조간 단계 실행기")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("collect", parents=[common], help="후보 수집과 본문 받기")
    p = sub.add_parser("prompt", parents=[common], help=".work/prompt.md 만들기")
    p.add_argument("--kind", choices=("daily", "polish", "weekly"), required=True)
    p.add_argument("--out", default=f"{WORK}/prompt.md", help="저장소 뿌리 기준 출력 경로")
    sub.add_parser("check", parents=[common], help="digest 검사와 30일 중복 검사")
    p = sub.add_parser("pick", parents=[common], help="윤문본이 초안의 사실을 지켰으면 그날 digest 로 삼기")
    p.add_argument("--polished", required=True, help="윤문본 파일 경로")
    sub.add_parser("images", parents=[common], help="원문 대표 사진 주소 찾기")
    sub.add_parser("render", parents=[common], help="docs/ 와 메일 파일 만들기")
    sub.add_parser("send", parents=[common], help=".work/ 의 메일 보내기")
    p = sub.add_parser("fail-mail", parents=[common], help="실패 알림 메일 보내기")
    p.add_argument("--stage", required=True)
    p.add_argument("--run-url", required=True)
    p = sub.add_parser("check-weekly", parents=[common], help="주간 노트 검사")
    p.add_argument("--week", default=None, help="2026-W43 꼴. 없으면 날짜의 지난 ISO 주")
    return parser


def main(argv: list[str] | None = None, *, root: Path | None = None) -> int:
    args = _parser().parse_args(argv)
    root = Path(root) if root is not None else REPO_ROOT
    if args.edition:
        root = root / args.edition
    day = args.date or kst_today()
    if args.command == "collect":
        return cmd_collect(root, day)
    if args.command == "prompt":
        return cmd_prompt(root, day, args.kind, args.out)
    if args.command == "check":
        return cmd_check(root, day)
    if args.command == "pick":
        return cmd_pick(root, day, args.polished)
    if args.command == "images":
        return cmd_images(root, day)
    if args.command == "render":
        return cmd_render(root, day)
    if args.command == "send":
        return cmd_send(root)
    if args.command == "fail-mail":
        return cmd_fail_mail(root, day, args.stage, args.run_url)
    if args.command == "check-weekly":
        return cmd_check_weekly(root, args.week or previous_iso_week(day))
    raise AssertionError(args.command)


if __name__ == "__main__":
    sys.exit(main())
