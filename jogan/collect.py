"""RSS · GitHub · Hacker News · Hugging Face(논문·모델) 후보 수집과 별 스냅샷.

출처 하나가 죽어도(404, 타임아웃, 깨진 응답) 나머지로 계속하고 failed_sources에 남긴다.
"""
import json
import os
import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Protocol, TypedDict

import feedparser
import requests

from jogan.digest import normalize_url


class Candidate(TypedDict):
    id: str
    kind: str  # "article" | "repo" | "hn" | "paper" | "model"
    group: str  # 출처 갈래(공식·도구·사례·연구·매체·국내·커뮤니티·저장소·모델). 편집자가 코너를 고를 때 본다
    title: str
    url: str
    source: str
    published: str | None
    stars: int | None
    stars_delta: int | None
    text_file: str | None


class Http(Protocol):
    def get_json(self, url: str, headers: dict | None = None) -> Any: ...

    def get_bytes(self, url: str) -> bytes: ...


class RequestsHttp:
    """실제 네트워크. 테스트에서는 쓰지 않는다."""

    TIMEOUT = 15
    HEADERS = {"User-Agent": "ai-jogan/0.1"}

    def _get(self, url: str, headers: dict | None = None) -> requests.Response:
        resp = requests.get(url, headers={**self.HEADERS, **(headers or {})}, timeout=self.TIMEOUT)
        resp.raise_for_status()
        return resp

    def get_json(self, url: str, headers: dict | None = None) -> Any:
        return self._get(url, headers).json()

    def get_bytes(self, url: str) -> bytes:
        # resp.text 는 charset 이 없으면 ISO-8859-1 로 읽어 한글이 깨진다 — 원본 바이트를 그대로 준다
        return self._get(url).content


def _err(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:200]


def _entry_time(entry) -> datetime | None:
    stamp = entry.get("published_parsed") or entry.get("updated_parsed")
    if stamp:
        return datetime(*stamp[:6], tzinfo=UTC)
    try:  # 「Thu,31 Dec 2026 …」처럼 쉼표 뒤를 붙여 쓴 날짜는 feedparser 가 못 읽는다
        parsed = parsedate_to_datetime(entry.get("published") or "")
    except (TypeError, ValueError, IndexError):
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


def _title_wanted(title: str, feed: dict) -> bool:
    """전체 기사 피드에서 필요한 제목만 남긴다. title_any 가 있으면 하나는 들어 있어야 하고, title_none 은 없어야 한다."""
    wanted, unwanted = feed.get("title_any"), feed.get("title_none", ())
    return (not wanted or any(w in title for w in wanted)) and not any(w in title for w in unwanted)


def _collect_rss(feed: dict, now: datetime, max_age: timedelta, http: Http) -> list[Candidate]:
    if "max_age_hours" in feed:  # 글이 드문 출처, 날짜만 있고 시각이 없는 피드는 더 길게 본다
        max_age = timedelta(hours=feed["max_age_hours"])
    parsed = feedparser.parse(http.get_bytes(feed["url"]))
    if not parsed.version:  # 피드 형식으로 인식되지 않은 응답(HTML 오류 페이지 등)
        raise ValueError("피드로 읽히지 않는 응답")
    out: list[Candidate] = []
    undated_left = int(feed.get("undated_take", 0))  # 날짜를 안 주는 피드는 맨 위 몇 건만 받는다
    for entry in parsed.entries:
        link = (entry.get("link") or "").strip()
        title = " ".join((entry.get("title") or "").split())
        if not link or not title:
            continue
        if not _title_wanted(title, feed):
            continue
        published = _entry_time(entry)
        if published:
            if now - published > max_age:
                continue
        elif undated_left > 0:
            undated_left -= 1
        else:
            continue  # 날짜를 못 읽으면 48시간 안인지 알 수 없다
        out.append({
            "id": "", "kind": "article", "group": feed.get("group", ""), "title": title,
            "url": normalize_url(link), "source": feed["name"], "published": published.isoformat() if published else None,
            "stars": None, "stars_delta": None, "text_file": None,
        })
    return out


def _collect_github(topic: str, since: date, http: Http) -> list[dict]:
    url = (
        "https://api.github.com/search/repositories"
        f"?q=topic:{topic}+created:>={since.isoformat()}&sort=stars&order=desc&per_page=20"
    )
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return list(http.get_json(url, headers=headers)["items"])


def _title_has_keyword(title: str, keywords: list[str]) -> bool:
    # 앞쪽만 단어 경계로 본다 — "said" 안의 "ai" 는 아니고, "LLMs"·"agents" 는 맞는다
    return any(re.search(rf"(?<![A-Za-z0-9]){re.escape(k)}", title, re.IGNORECASE) for k in keywords)


def _collect_hn(cfg: dict, now: datetime, http: Http) -> list[Candidate]:
    since = int(now.timestamp()) - 24 * 3600
    url = (
        "https://hn.algolia.com/api/v1/search_by_date?tags=story"
        f"&numericFilters=created_at_i>{since},points>{cfg['hn_min_points']}&hitsPerPage=100"
    )
    out: list[Candidate] = []
    for hit in http.get_json(url)["hits"]:
        title = " ".join((hit.get("title") or "").split())
        if not title or not _title_has_keyword(title, cfg["hn_keywords"]):
            continue
        link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
        out.append({
            "id": "", "kind": "hn", "group": "커뮤니티", "title": title, "url": normalize_url(link),
            "source": "Hacker News", "published": hit.get("created_at"),
            "stars": None, "stars_delta": None, "text_file": None,
        })
    return out


def _load_stars(path: Path) -> dict[str, dict]:
    """full_name -> {"stars", "date", "prev_stars", "prev_date"}. 옛 형식(이름 -> 정수)도 읽는다."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, dict] = {}
    for name, v in data.items():
        if isinstance(v, int) and not isinstance(v, bool):
            v = {"stars": v, "date": None}
        if isinstance(v, dict) and isinstance(v.get("stars"), int):
            out[name] = {"stars": v["stars"], "date": v.get("date"),
                         "prev_stars": v.get("prev_stars"), "prev_date": v.get("prev_date")}
    return out


def _baseline(entry: dict | None, today: str) -> int | None:
    """증가분을 잴 기준 별 수. 오늘 이미 기록된 항목이면 오늘 전의 값(prev)을 쓴다."""
    if entry is None:
        return None
    return entry["prev_stars"] if entry["date"] == today else entry["stars"]


def _updated_entry(entry: dict | None, stars: int, today: str) -> dict:
    if entry is None:
        return {"stars": stars, "date": today, "prev_stars": None, "prev_date": None}
    if entry["date"] == today:  # 같은 날 다시 실행 — 기준(prev)은 그대로 둔다
        return {**entry, "stars": stars}
    return {"stars": stars, "date": today, "prev_stars": entry["stars"], "prev_date": entry["date"]}


def _save_stars(path: Path, stars: dict[str, dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(stars, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def _repo_candidate(item: dict, baseline: int | None) -> Candidate:
    name = item["full_name"]
    stars = int(item["stargazers_count"])
    desc = " ".join((item.get("description") or "").split())
    title = f"{name}: {desc[:120]}" if desc else name
    return {
        "id": "", "kind": "repo", "group": "저장소", "title": title, "url": item["html_url"],
        "source": "GitHub",
        "published": None, "stars": stars,
        "stars_delta": stars - baseline if baseline is not None else None,
        "text_file": None,
    }


def _parse_iso(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def _collect_hf_papers(cfg: dict, now: datetime, http: Http) -> list[Candidate]:
    """Hugging Face 「오늘의 논문」에서 최근 며칠 치를 추천 수 순으로. stars 칸에 추천 수를 넣는다."""
    max_age = timedelta(days=cfg.get("within_days", 4))
    rows = []
    for row in http.get_json("https://huggingface.co/api/daily_papers?limit=100"):
        paper = row.get("paper") or {}
        title = " ".join((row.get("title") or paper.get("title") or "").split())
        stamp = _parse_iso(paper.get("submittedOnDailyAt") or row.get("publishedAt"))
        if not paper.get("id") or not title or stamp is None or now - stamp > max_age:
            continue
        rows.append((int(paper.get("upvotes") or 0), stamp, paper["id"], title))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [{
        "id": "", "kind": "paper", "group": "연구", "title": title,
        "url": f"https://huggingface.co/papers/{paper_id}", "source": "Hugging Face Papers",
        "published": stamp.isoformat(), "stars": upvotes, "stars_delta": None, "text_file": None,
    } for upvotes, stamp, paper_id, title in rows[:cfg["limit"]]]


# 같은 모델을 다시 포장한 올림(양자화·변환본)은 후보에서 뺀다
_REPACK_RE = re.compile(r"gguf|awq|gptq|exl2|mlx|fp8|[-_.](?:\d+bit|bnb|onnx|ov|int[48])\b", re.IGNORECASE)


def _collect_hf_models(cfg: dict, now: datetime, http: Http) -> list[Candidate]:
    """Hugging Face에서 지금 뜨는 모델. 최근에 올라온 원본만, 뜨는 순서 그대로. stars 칸에 좋아요 수."""
    max_age = timedelta(days=cfg.get("created_within_days", 30))
    out: list[Candidate] = []
    for row in http.get_json("https://huggingface.co/api/models?sort=trendingScore&direction=-1&limit=50"):
        model_id = row.get("id") or ""
        stamp = _parse_iso(row.get("createdAt"))
        if "/" not in model_id or stamp is None or now - stamp > max_age:
            continue
        if _REPACK_RE.search(model_id.split("/", 1)[1]):
            continue
        task = row.get("pipeline_tag") or ""
        out.append({
            "id": "", "kind": "model", "group": "모델", "title": f"{model_id}: {task}" if task else model_id,
            "url": f"https://huggingface.co/{model_id}", "source": "Hugging Face Models",
            "published": stamp.isoformat(), "stars": int(row.get("likes") or 0), "stars_delta": None,
            "text_file": None,
        })
        if len(out) >= cfg["limit"]:
            break
    return out


def _round_robin(lists: list[list[Candidate]], takes: list[int] | None = None) -> list[Candidate]:
    """출처별 목록에서 한 건씩 돌아가며 뽑는다. 글이 많은 출처가 앞자리를 다 차지하지 않는다.

    takes 를 주면 그 출처에서는 한 바퀴에 그만큼씩 뽑는다(피드 설정의 per_round).
    """
    takes = takes or [1] * len(lists)
    out: list[Candidate] = []
    pos = [0] * len(lists)
    while any(pos[i] < len(lst) for i, lst in enumerate(lists)):
        for i, lst in enumerate(lists):
            out.extend(lst[pos[i]:pos[i] + takes[i]])
            pos[i] += takes[i]
    return out


def _interleave(groups: list[list[Candidate]], limit: int,
                weights: list[int] | None = None) -> list[Candidate]:
    """종류별 순서를 지키며 돌아가면서 limit건까지 뽑는다. 한 종류가 자리를 독차지하지 않는다.

    weights 를 주면 한 바퀴에 그 종류에서 그만큼씩 뽑는다(기사 3 : 나머지 1 처럼).
    """
    weights = weights or [1] * len(groups)
    out: list[Candidate] = []
    pos = [0] * len(groups)
    while len(out) < limit and any(pos[i] < len(g) for i, g in enumerate(groups)):
        for i, g in enumerate(groups):
            for _ in range(weights[i]):
                if pos[i] < len(g) and len(out) < limit:
                    out.append(g[pos[i]])
                    pos[i] += 1
    return out


def collect_all(cfg: dict, today: date, stars_path: Path, http: Http, *,
                now_utc: datetime | None = None) -> dict:
    """모든 출처에서 후보를 모아 {"date", "candidates", "failed_sources"}를 돌려준다.

    stars_path 의 별 스냅샷을 읽어 증가분을 계산하고, 오늘 본 별 수를 합쳐 다시 쓴다.
    같은 날 다시 실행해도 기준은 오늘 전의 값(prev_stars)이라 증가분이 같다.
    """
    now = now_utc or datetime.now(UTC)
    failed: list[dict] = []
    seen: set[str] = set()

    def unique(cands: list[Candidate]) -> list[Candidate]:
        kept = []
        for c in cands:
            key = normalize_url(c["url"])
            if key not in seen:
                seen.add(key)
                kept.append(c)
        return kept

    per_feed: list[list[Candidate]] = []
    takes: list[int] = []
    max_age = timedelta(hours=cfg["rss_max_age_hours"])
    for feed in cfg["rss"]:
        try:
            found = _collect_rss(feed, now, max_age, http)
        except Exception as exc:
            failed.append({"source": feed["name"], "error": _err(exc)})
            continue
        found.sort(key=lambda c: c["published"] or "", reverse=True)
        per_feed.append(found)
        takes.append(max(1, int(feed.get("per_round", 1))))
    # 출처마다 최신 글부터 한 건씩 돌아가며 놓는다. 하루 수십 건을 내는 매체가 공식 블로그를 밀어내지 않는다.
    articles = _round_robin(per_feed, takes)

    previous = _load_stars(stars_path)
    today_iso = today.isoformat()
    today_stars: dict[str, int] = {}
    repos_by_name: dict[str, Candidate] = {}
    since = today - timedelta(days=cfg.get("github_created_within_days", 30))
    for topic in cfg.get("github_topics", ()):
        try:
            items = _collect_github(topic, since, http)
            found = [(item, _repo_candidate(item, _baseline(previous.get(item["full_name"]), today_iso)))
                     for item in items]
        except Exception as exc:
            failed.append({"source": f"GitHub:{topic}", "error": _err(exc)})
            continue
        for item, cand in found:
            today_stars[item["full_name"]] = cand["stars"]
            repos_by_name.setdefault(item["full_name"], cand)
    repos = sorted(repos_by_name.values(),
                   key=lambda c: c["stars_delta"] if c["stars_delta"] is not None else c["stars"],
                   reverse=True)

    hn: list[Candidate] = []
    if cfg.get("hn_keywords"):
        try:
            hn = _collect_hn(cfg, now, http)
        except Exception as exc:
            failed.append({"source": "Hacker News", "error": _err(exc)})
    hn.sort(key=lambda c: c["published"] or "", reverse=True)

    if today_stars:
        updated = {name: _updated_entry(previous.get(name), stars, today_iso)
                   for name, stars in today_stars.items()}
        _save_stars(stars_path, {**previous, **updated})

    extra: list[list[Candidate]] = []
    for key, name, collector in (("hf_papers", "Hugging Face Papers", _collect_hf_papers),
                                 ("hf_models", "Hugging Face Models", _collect_hf_models)):
        if key not in cfg:
            continue
        try:
            extra.append(collector(cfg[key], now, http))
        except Exception as exc:
            failed.append({"source": name, "error": _err(exc)})

    repo_limit = cfg.get("repo_limit")  # None 이면 자르지 않는다
    groups = [unique(articles), unique(repos)[:repo_limit], unique(hn), *(unique(g) for g in extra)]
    weights = [cfg.get("article_weight", 1)] + [1] * (len(groups) - 1)
    candidates = _interleave(groups, cfg["max_candidates"], weights)
    for i, cand in enumerate(candidates, start=1):
        cand["id"] = f"c{i:03d}"
    return {"date": today.isoformat(), "candidates": candidates, "failed_sources": failed}
