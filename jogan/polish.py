"""윤문본 지키기 · 문체 점검.

편집 단계가 쓴 초안(digest.json)을 윤문 단계가 다시 쓴다. 윤문은 말투만 고쳐야 하므로,
윤문본이 초안의 사실(항목 구성·출처·숫자·영문 이름)을 바꿨는지 여기서 기계로 가린다.
하나라도 어긋나면 윤문본을 버리고 초안을 그대로 낸다.

style_notes 는 개조식 문체(명사 끝)에서 벗어난 곳을 세어 실행 기록에 남기는 용도다. 발송을 막지 않는다.
"""
import re

from jogan.digest import CORNERS, DETAIL_KEYS, OPTIONAL_DETAIL_KEYS, corner_of

_ALL_DETAIL_KEYS = DETAIL_KEYS + OPTIONAL_DETAIL_KEYS

_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#]{2,}")


def _item_texts(item: dict) -> list[str]:
    out = [item.get("title"), item.get("summary")]
    detail = item.get("detail")
    if isinstance(detail, dict):
        out += [detail.get(k) for k in _ALL_DETAIL_KEYS]
    return [t for t in out if isinstance(t, str)]


def _optional_keys(item: dict) -> set[str]:
    detail = item.get("detail")
    return {k for k in OPTIONAL_DETAIL_KEYS if isinstance(detail, dict) and k in detail}


def _numbers(texts: list[str]) -> set[str]:
    return {m.replace(",", "") for t in texts for m in _NUM_RE.findall(t)}


def _words(texts: list[str]) -> set[str]:
    return {m.lower() for t in texts for m in _WORD_RE.findall(t)}


def _new_facts(where: str, before: list[str], after: list[str], out: list[str]) -> None:
    numbers = sorted(_numbers(after) - _numbers(before))
    if numbers:
        out.append(f"{where}: 초안에 없던 숫자가 생겼습니다 ({', '.join(numbers[:5])}).")
    words = sorted(_words(after) - _words(before))
    if words:
        out.append(f"{where}: 초안에 없던 영문 낱말이 생겼습니다 ({', '.join(words[:5])}).")


def polish_problems(draft: dict, polished: dict) -> list[str]:
    """윤문본이 초안의 사실을 바꾼 곳을 한국어 문장 목록으로 돌려준다. 빈 목록이면 말투만 고친 것이다."""
    if not isinstance(polished, dict) or not isinstance(polished.get("corners"), dict):
        return ["윤문본의 구조가 digest가 아닙니다."]
    out: list[str] = []
    if polished.get("date") != draft.get("date"):
        out.append("윤문본의 날짜가 초안과 다릅니다.")
    all_before: list[str] = [t for t in (draft.get("headline"), draft.get("lead")) if isinstance(t, str)]
    for corner in CORNERS:
        before, after = corner_of(draft, corner), corner_of(polished, corner)
        if before.get("empty_note") != after.get("empty_note"):
            out.append(f"{corner}: empty_note가 초안과 다릅니다.")
        ids_before = [it.get("id") if isinstance(it, dict) else None for it in before["items"]]
        ids_after = [it.get("id") if isinstance(it, dict) else None for it in after["items"]]
        if ids_before != ids_after:
            out.append(f"{corner}: 항목 구성이 초안과 다릅니다 ({ids_before} → {ids_after}).")
            continue
        for b, a in zip(before["items"], after["items"]):
            if not isinstance(b, dict) or not isinstance(a, dict):
                continue
            where = f"{corner} '{b.get('id')}'"
            if a.get("sources") != b.get("sources"):
                out.append(f"{where}: 출처가 초안과 다릅니다.")
            if a.get("tags") != b.get("tags"):
                out.append(f"{where}: 태그가 초안과 다릅니다.")
            if a.get("chart") != b.get("chart"):
                out.append(f"{where}: 그래프가 초안과 다릅니다.")
            if _optional_keys(a) != _optional_keys(b):
                out.append(f"{where}: 상세 칸 구성이 초안과 다릅니다.")
            _new_facts(where, _item_texts(b), _item_texts(a), out)
            all_before += _item_texts(b)
    top_after = [t for t in (polished.get("headline"), polished.get("lead")) if isinstance(t, str)]
    _new_facts("headline·lead", all_before, top_after, out)
    return out


# ---------- 문체 점검 ----------

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_TAIL = r"[.!?\"')\]」』]*$"
_STYLE_RULES: tuple[tuple[str, re.Pattern], ...] = (
    ("평서형 종결(~다)", re.compile(r"[가-힣]다" + _TAIL)),
    ("존댓말(~요·~니다)", re.compile(r"(?:니다|세요|어요|아요|해요|예요|이에요|네요)" + _TAIL)),
    ("「~함·~음·~됨」 종결", re.compile(
        r"(?:있음|없음|했음|하였음|되었음|됐음|않음|같음|[가-힣]됨|필요함|가능함|[가-힣]{2}하였음"
        r"|예정임|것임|중임|[가-힣]{2}(?:하|되)지 않음)" + _TAIL)),
    ("「것」", re.compile(r"[가-힣][는은을ㄴ한할된던] 것(?![가-힣]*같)|(?:^|\s)것(?:이|을|은|도|으로)\b")),
    ("긴 줄표", re.compile(r"[—―]")),
    ("한자", re.compile(r"[一-鿿]")),
)


def style_notes(d: dict) -> list[str]:
    """개조식(명사 끝) 문체에서 벗어난 문장을 「자리: 규칙 — 문장」으로 돌려준다. 참고용이라 검사 결과에 넣지 않는다."""
    notes: list[str] = []

    def scan(where: str, text) -> None:
        if not isinstance(text, str):
            return
        for sentence in _SENTENCE_SPLIT.split(text):
            sentence = sentence.strip().lstrip("-•· ").strip()
            if not sentence:
                continue
            for name, pattern in _STYLE_RULES:
                if pattern.search(sentence):
                    notes.append(f"{where}: {name} — {sentence[:60]}")

    scan("headline", d.get("headline"))
    scan("lead", d.get("lead"))
    for corner in CORNERS:
        for item in corner_of(d, corner)["items"]:
            if not isinstance(item, dict):
                continue
            where = f"{corner} '{item.get('id')}'"
            scan(f"{where} title", item.get("title"))
            scan(f"{where} summary", item.get("summary"))
            detail = item.get("detail")
            if isinstance(detail, dict):
                for key in _ALL_DETAIL_KEYS:
                    scan(f"{where} {key}", detail.get(key))
    return notes
