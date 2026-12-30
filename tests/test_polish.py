import copy
from pathlib import Path

from jogan.digest import load_digest
from jogan.polish import polish_problems, style_notes

FIX = Path(__file__).resolve().parent / "fixtures"


def ok():
    return load_digest(FIX / "digest_ok.json")


def first(d, corner="one_line"):
    return d["corners"][corner]["items"][0]


def test_identical_digest_has_no_problems():
    assert polish_problems(ok(), ok()) == []


def test_rewording_without_new_facts_is_fine():
    draft, polished = ok(), ok()
    draft["corners"]["tech"]["items"][0]["summary"] = "연구팀이 8GB 메모리에서 도는 모델 Small-7B를 1,200건으로 평가했다."
    polished["corners"]["tech"]["items"][0]["summary"] = "연구팀은 Small-7B(8GB 메모리 구동)를 1200건으로 평가"
    polished["headline"] = first(polished)["title"][:30]
    polished["lead"] = "스킬 규격은 공개 명세로 이관"
    assert polish_problems(draft, polished) == []  # 쉼표 표기 차이는 같은 숫자로 본다


def test_new_number_or_english_word_is_a_problem():
    polished = ok()
    first(polished)["detail"]["what"] = "스킬 규격을 공개 명세로 이관. 참여 기업 42곳"
    first(polished, "tech")["title"] = "노트북용 소형 모델 Falcon 공개"
    problems = polish_problems(ok(), polished)
    assert any("skills-open-spec" in p and "숫자" in p and "42" in p for p in problems)
    assert any("small-model-on-laptop" in p and "영문" in p and "falcon" in p for p in problems)


def test_number_moved_from_another_item_is_still_a_problem():
    draft, polished = ok(), ok()
    first(draft, "tech")["summary"] = "오류 37% 감소"
    first(polished, "tech")["summary"] = "오류 감소"
    first(polished)["summary"] = "오류 37% 감소"
    assert any("skills-open-spec" in p and "37" in p for p in polish_problems(draft, polished))


def test_headline_and_lead_may_use_numbers_from_any_item():
    draft, polished = ok(), ok()
    first(draft, "tech")["summary"] = "오류 37% 감소"
    first(polished, "tech")["summary"] = "오류 37% 감소"
    polished["lead"] = "소형 모델은 오류 37% 감소"
    assert polish_problems(draft, polished) == []
    polished["lead"] = "소형 모델은 오류 73% 감소"
    assert any(p.startswith("headline·lead") and "73" in p for p in polish_problems(draft, polished))


def test_structure_changes_are_problems():
    for change, word in [
        (lambda d: d.update(date="2026-10-29"), "날짜"),
        (lambda d: d["corners"]["github"]["items"].reverse(), "항목 구성"),
        (lambda d: first(d).update(id="renamed"), "항목 구성"),
        (lambda d: first(d).update(tags=["다른 태그"]), "태그"),
        (lambda d: first(d)["sources"].append({"title": "x", "url": "https://example.com/x"}), "출처"),
        (lambda d: d["corners"]["automation"].update(empty_note=""), "empty_note"),
    ]:
        polished = ok()
        change(polished)
        problems = polish_problems(ok(), polished)
        assert any(word in p for p in problems), (word, problems)


def test_broken_polished_is_reported_not_raised():
    assert polish_problems(ok(), {"corners": []}) == ["윤문본의 구조가 digest가 아닙니다."]
    assert polish_problems(ok(), []) == ["윤문본의 구조가 digest가 아닙니다."]
    broken = ok()
    broken["corners"]["tech"] = {"items": "x"}
    assert any("tech" in p for p in polish_problems(ok(), broken))


def notes_for(text: str) -> list[str]:
    d = copy.deepcopy(ok())
    for corner in d["corners"].values():
        corner["items"] = []
    d["headline"], d["lead"] = "제목", text
    return style_notes(d)


def test_style_notes_accept_noun_endings():
    for text in [
        "A사는 12월 9일 사내 문서 검색 에이전트를 전 직원에 배포",
        "문서 요약 정확도를 개선한 결과 공개. 이전 판 대비 오류 37% 감소",
        "게임 엔진용 프레임 생성 모델 공개, 책임 범위는 미확인",
        "응답 지연 없음 확인 (베타)",
        "결함 3건을 포함",
    ]:
        assert notes_for(text) == [], text


def test_style_notes_flag_sentence_endings_and_banned_marks():
    cases = {
        "A사가 모델을 공개했다.": "평서형",
        "A사가 모델을 공개했습니다": "존댓말",
        "추가 검토가 필요함": "종결",
        "일정 지연이 발생할 수 있음.": "종결",
        "규격을 바꾼 것으로 확인": "「것」",
        "모델 공개 — 요금 인하": "긴 줄표",
        "프로젝트 全 단계에 적용": "한자",
    }
    for text, word in cases.items():
        notes = notes_for(text)
        assert any(word in n for n in notes), (text, notes)


def test_style_notes_name_the_place_and_scan_detail_lines():
    d = ok()
    first(d, "tech")["detail"]["what"] = "- 연구팀은 소형 모델 공개\n- 오류가 줄었다"
    notes = style_notes(d)
    assert any(n.startswith("tech 'small-model-on-laptop' what: 평서형") and "오류가 줄었다" in n for n in notes)


def test_polish_may_not_drop_or_add_optional_detail():
    polished = ok()
    del first(polished, "plan")["detail"]["requirement"]
    assert any("상세 칸 구성" in p for p in polish_problems(ok(), polished))
    polished = ok()
    first(polished, "tech")["detail"]["how"] = "입력 37건을 나누어 요약"
    assert any("37" in p for p in polish_problems(ok(), polished))


def test_polish_may_not_change_chart():
    draft, polished = ok(), ok()
    draft["corners"]["tech"]["items"][0]["chart"] = {"caption": "견줌", "rows": []}
    assert any("그래프" in p for p in polish_problems(draft, polished))
