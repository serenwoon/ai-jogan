"""웹 페이지에 넣는 그림. 공개 페이지라 기사 사진을 쓰지 않고, 직접 그린 SVG 를 소식의 주제에 맞춰 고른다.

색은 페이지 CSS 변수(--c 코너 색, --ink, --bg, --sun, --soft)를 따른다. 그림에는 바깥에서 온 글을 넣지 않는다.
"""
import math

_RAYS = "".join(
    f'<path d="M{200 + 92 * math.cos(a):.0f} {190 - 92 * math.sin(a):.0f}'
    f'L{200 + r * math.cos(a):.0f} {190 - r * math.sin(a):.0f}"/>'
    for k in range(11)
    for a, r in [(math.pi * (k + .5) / 11, 118 if k % 2 else 136)]
)

# 이름 -> 400x220 화면에 그리는 도형. 클래스: c 코너 색 · i 먹 · b 종이 · s 노랑 · l 먹 선 · w 종이 선
_SCENES: dict[str, str] = {
    "sun": f'<g class="l">{_RAYS}</g><path class="c" d="M126 190a74 74 0 0 1 148 0z"/><path class="l" d="M60 190h280"/>',
    "shield": '<path class="c" d="M200 28l72 26v52c0 46-30 74-72 90-42-16-72-44-72-90V54z"/><circle class="b" cx="200" cy="96" r="18"/><path class="b" d="M191 104h18l7 42h-32z"/><path class="l" d="M60 70h40M44 110h56M60 150h48M300 70h40M300 110h56M292 150h48"/>',
    "phone": '<rect class="i" x="70" y="34" width="86" height="152" rx="14"/><rect class="b" x="79" y="50" width="68" height="112" rx="4"/><circle class="s" cx="113" cy="92" r="18"/><path class="s" d="M85 142a28 28 0 0 1 56 0z"/><path class="c" d="M186 46h144a12 12 0 0 1 12 12v56a12 12 0 0 1-12 12h-98l-28 24v-24h-18a12 12 0 0 1-12-12V58a12 12 0 0 1 12-12z"/><path class="w" d="M198 74h118M198 98h76"/><path class="l" d="M250 166h74M250 184h44"/>',
    "doc": '<rect class="s" x="92" y="42" width="120" height="152" rx="6"/><rect class="b l" x="116" y="26" width="120" height="152" rx="6"/><path class="l" d="M136 58h80M136 82h80M136 106h52"/><rect class="c" x="136" y="126" width="56" height="30" rx="4"/><path class="l" d="M262 102h48M294 84l18 18-18 18"/><rect class="c" x="326" y="72" width="34" height="60" rx="5"/>',
    "chart": '<rect class="c" x="84" y="122" width="44" height="66"/><rect class="s" x="148" y="92" width="44" height="96"/><rect class="c" x="212" y="66" width="44" height="122"/><rect class="i" x="276" y="36" width="44" height="152"/><path class="l" d="M60 190h284M74 92l60-32 58 8 88-46"/>',
    "clock": '<rect class="b l" x="66" y="44" width="152" height="140" rx="8"/><path class="c" d="M66 52a8 8 0 0 1 8-8h136a8 8 0 0 1 8 8v26H66z"/><g class="i"><rect x="86" y="96" width="22" height="18"/><rect x="120" y="96" width="22" height="18"/><rect x="154" y="96" width="22" height="18"/><rect x="86" y="126" width="22" height="18"/></g><rect class="s" x="120" y="126" width="22" height="18"/><circle class="s" cx="266" cy="130" r="56"/><path class="l" d="M266 94v36l26 18"/>',
    "model": '<g class="l"><path d="M96 60l104 50M96 160l104-50M96 60l104-22M96 160l104 22M200 38l104 72M200 110h104M200 182l104-72M96 110l104-72M96 110l104 72M96 110h104"/></g><g class="c"><circle cx="96" cy="60" r="17"/><circle cx="96" cy="110" r="17"/><circle cx="96" cy="160" r="17"/></g><g class="s"><circle cx="200" cy="38" r="20"/><circle cx="200" cy="110" r="20"/><circle cx="200" cy="182" r="20"/></g><circle class="i" cx="304" cy="110" r="28"/>',
    "lens": '<rect class="b l" x="78" y="30" width="146" height="160" rx="6"/><path class="l" d="M100 60h102M100 86h102M100 112h64M100 138h48"/><circle class="s" cx="238" cy="116" r="52"/><path class="l" d="M212 118l18 18 34-38"/><path class="c" d="M272 158l14-14 48 46-15 15z"/>',
    "code": '<rect class="i" x="66" y="32" width="268" height="156" rx="10"/><circle class="c" cx="88" cy="52" r="6"/><circle class="s" cx="108" cy="52" r="6"/><circle class="b" cx="128" cy="52" r="6"/><path class="w" d="M116 92l-24 24 24 24M152 146l22-62M208 92l24 24-24 24"/><rect class="c" x="256" y="88" width="54" height="12"/><rect class="s" x="256" y="112" width="38" height="12"/><rect class="b" x="256" y="136" width="48" height="12"/>',
    "law": '<path class="l" d="M200 34v146M112 62h176M112 62l-34 68M112 62l34 68M288 62l-34 68M288 62l34 68"/><path class="c" d="M70 130h84a42 34 0 0 1-84 0z"/><path class="s" d="M246 130h84a42 34 0 0 1-84 0z"/><rect class="i" x="146" y="178" width="108" height="14" rx="3"/><circle class="i" cx="200" cy="34" r="10"/>',
    "robot": '<path class="l" d="M200 26v28M118 112H88v36M282 112h30v36"/><circle class="s" cx="200" cy="24" r="10"/><rect class="c" x="136" y="52" width="128" height="78" rx="14"/><rect class="b" x="152" y="70" width="96" height="40" rx="8"/><circle class="i" cx="178" cy="90" r="9"/><circle class="i" cx="222" cy="90" r="9"/><rect class="i" x="120" y="140" width="160" height="50" rx="10"/><circle class="s" cx="200" cy="165" r="11"/>',
    "pencil": '<rect class="b l" x="74" y="34" width="160" height="156" rx="6"/><path class="l" d="M126 72h84M126 112h84M126 152h48M92 70l8 8 14-16M92 110l8 8 14-16"/><rect class="s" x="92" y="142" width="20" height="20" rx="3"/><path class="c" d="M304 44l28 20-78 108-28-20z"/><path class="i" d="M226 152l28 20-34 16z"/>',
    "book": '<path class="b l" d="M200 56c-32-22-78-24-120-14v132c42-10 88-8 120 14 32-22 78-24 120-14V42c-42-10-88-8-120 14z"/><path class="l" d="M200 56v132M104 74c24-4 50-2 74 8M104 104c24-4 50-2 74 8M296 74c-24-4-50-2-74 8"/><path class="c" d="M236 108l58-10v44l-58 12z"/>',
}

# 위에서부터 보고, 제목·태그에 낱말이 처음 걸리는 그림을 쓴다
_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("shield", ("보안", "해킹", "해커", "탈취", "침해", "유출", "취약점", "암호", "악성", "방어")),
    ("law", ("규제", "법원", "법안", "정책", "협약", "소송", "지침", "의무화", "저작권", "정부")),
    ("phone", ("고객", "상담", "전화", "이용자", "챗봇", "쇼핑")),
    ("chart", ("비용", "매출", "투자", "가격", "단가", "수익", "생산성", "상장", "예산", "펀드")),
    ("clock", ("종료", "통지", "일정", "운영", "수명", "예약")),
    ("doc", ("문서", "서류", "보고서", "OCR", "PDF", "요약", "회의록")),
    ("lens", ("평가", "논문", "검색", "벤치", "시험", "검증", "정확도", "연구")),
    ("robot", ("에이전트", "로봇", "자동화")),
    ("code", ("코딩", "코드", "개발", "MCP", "스킬", "오픈소스", "터미널", "API")),
    ("model", ("모델", "학습", "추론", "오픈웨이트", "GPT", "제미나이", "클로드")),
)
# 코너가 곧 주제인 곳은 낱말을 보지 않는다
_FIXED = {"try_this": "pencil", "term": "book"}
_DEFAULT = {"one_line": "sun", "plan": "phone", "tech": "model", "automation": "doc", "github": "code"}


def scene_for(corner: str, item: dict, defaults: dict[str, str] | None = None) -> str:
    """항목에 맞는 그림 이름. 태그보다 제목을 먼저 본다."""
    if corner in _FIXED:
        return _FIXED[corner]
    tags = item.get("tags") if isinstance(item.get("tags"), list) else []
    for text in (item.get("title"), " ".join(t for t in tags if isinstance(t, str))):
        for name, words in _KEYWORDS:
            if isinstance(text, str) and any(w in text for w in words):
                return name
    name = {**_DEFAULT, **(defaults or {})}.get(corner, "sun")
    return name if name in _SCENES else "sun"


def draw(corner: str, item: dict, defaults: dict[str, str] | None = None) -> str:
    """항목에 맞는 장식용 SVG."""
    return f'<svg class="art" viewBox="0 0 400 220" aria-hidden="true">{_SCENES[scene_for(corner, item, defaults)]}</svg>'
