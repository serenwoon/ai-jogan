"""지난 호와 겹치는 항목 찾기 · 지난 호 제목 목록.

같은 원문은 30일 안에 다시 싣지 않는다(7일로 두었더니 8일 뒤에 같은 저장소가 다시 나갔다).
1분 용어는 같은 용어를 30일 안에 다시 풀지 않는다. 최근 14일 제목은 편집 프롬프트에 넣어
편집자가 같은 사건을 되풀이하지 않고 흐름을 이어 쓰게 한다.
"""
import re
from datetime import date, timedelta
from pathlib import Path

from jogan.digest import CORNERS, DigestError, corner_of, load_digest, normalize_url

RECENT_DAYS = 30
TITLE_DAYS = 14


def _item_urls(item) -> list[str]:
    """항목 하나의 출처 URL(정규화). 깨진 구조는 빈 목록."""
    if not isinstance(item, dict) or not isinstance(item.get("sources"), list):
        return []
    return [
        normalize_url(s["url"])
        for s in item["sources"]
        if isinstance(s, dict) and isinstance(s.get("url"), str)
    ]


def _items(d: dict):
    corners = d.get("corners")
    if not isinstance(corners, dict):
        return
    for corner in CORNERS:
        c = corners.get(corner)
        if isinstance(c, dict) and isinstance(c.get("items"), list):
            yield from c["items"]


def _past_digests(issues_dir: Path, today: date, days: int):
    """오늘을 뺀 앞선 `days`일의 (날짜, digest). 가까운 날부터. 없거나 깨진 파일은 건너뛴다."""
    for back in range(1, days + 1):
        day = today - timedelta(days=back)
        try:
            yield day, load_digest(Path(issues_dir) / day.isoformat() / "digest.json")
        except DigestError:
            continue


def recent_keys(issues_dir: Path, today: date, days: int = RECENT_DAYS) -> set[str]:
    """오늘을 뺀 앞선 `days`일 digest의 출처 URL(정규화)."""
    keys: set[str] = set()
    for _, d in _past_digests(issues_dir, today, days):
        for item in _items(d):
            keys.update(_item_urls(item))
    return keys


def find_duplicates(d: dict, keys: set[str]) -> list[str]:
    """출처 URL이 keys와 겹치는 항목의 id (코너 순서·항목 순서)."""
    dup: list[str] = []
    for item in _items(d):
        if any(u in keys for u in _item_urls(item)):
            dup.append(item.get("id", ""))
    return dup


def term_key(title) -> str:
    """용어 제목을 견주려고 맞춘 꼴 — 괄호 풀이를 떼고 공백·대소문자를 없앤다. 「양자내성암호 (PQC)」 → 「양자내성암호」"""
    if not isinstance(title, str):
        return ""
    return re.sub(r"\s+", "", re.sub(r"[(（][^)）]*[)）]", "", title)).lower()


def recent_terms(issues_dir: Path, today: date, days: int = RECENT_DAYS) -> dict[str, str]:
    """앞선 `days`일의 1분 용어. {맞춘 꼴: 실린 제목}"""
    terms: dict[str, str] = {}
    for _, d in _past_digests(issues_dir, today, days):
        for item in corner_of(d, "term")["items"]:
            key = term_key(item.get("title")) if isinstance(item, dict) else ""
            if key:
                terms.setdefault(key, item["title"])
    return terms


def find_repeated_terms(d: dict, terms: dict[str, str]) -> list[str]:
    """오늘 1분 용어 가운데 terms에 이미 있는 것의 제목."""
    out: list[str] = []
    for item in corner_of(d, "term")["items"]:
        if isinstance(item, dict) and term_key(item.get("title")) in terms:
            out.append(item.get("title", ""))
    return out


def recent_titles(issues_dir: Path, today: date, days: int = TITLE_DAYS) -> list[tuple[str, str, str]]:
    """앞선 `days`일에 실린 (날짜, 코너, 제목). 가까운 날부터, 코너 순서대로."""
    rows: list[tuple[str, str, str]] = []
    for day, d in _past_digests(issues_dir, today, days):
        for corner in CORNERS:
            for item in corner_of(d, corner)["items"]:
                if isinstance(item, dict) and isinstance(item.get("title"), str):
                    rows.append((day.isoformat(), corner, " ".join(item["title"].split())))
    return rows
