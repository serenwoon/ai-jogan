# AI 조간

5분이면 다 읽는 AI 소식 메일을 하루 한 통 나에게 보내는 저장소다.

**[지난 호 보기](https://serenwoon.github.io/ai-jogan/)**

사무·문서 업무를 하면서 새 모델과 기술의 흐름, AI 업무 자동화 사례, 화제가 된 GitHub 저장소와 에이전트 스킬, MCP 서버를 따라가고 싶었다. 피드를 직접 돌며 고르는 데만 아침 30분이 들어서 그 일을 GitHub Actions에 넘겼다. 2026년 10월 28일부터 매일 돌고 있다.

## 메일에 담기는 것

맨 위에 그날 호 전체를 두 줄로 줄인 「오늘의 요지」가 있고, 그 아래로 여덟 코너가 이어진다. 오늘의 한 줄, AI 기획, 기술·모델 동향, 단신, 업무 자동화 사례, 깃허브·스킬 픽, 10분 따라 하기, 1분 용어다. 항목이 없는 코너는 그날 빠진다.

단신은 제목이 원문으로 바로 이어진다. 나머지는 「자세히 읽기 →」를 누르면 GitHub Pages의 상세 페이지가 열리고, 핵심 내용과 배경, 업무 적용, 시사점, 유의 사항을 원문 링크와 함께 읽을 수 있다. 기술 항목에는 작동 원리가, 기획 항목에는 요구사항 문장 예시가 붙는다. 요구사항 문장은 원문이 아니라 Claude가 쓴 제안이다.

글은 컨설팅 보고서처럼 개조식으로 쓴다. 기준은 `prompts/style.md` 한 곳에 있고 편집 프롬프트와 윤문 프롬프트가 함께 읽는다. 사진은 원문 페이지의 대표 이미지(og:image) 주소를 그대로 걸고 저장소에 복사하지 않는다.

## 하루가 도는 순서

예약 시각은 한국 시간 07:41이고 08:23과 09:13에 예비 실행이 있다. 정각이 가장 붐빈다고 해서 피했는데도 GitHub의 예약 실행은 자주 늦는다. 12월 하순에는 대개 오전 10시 반에서 낮 12시 반 사이에 메일이 왔고, 저녁에 온 날도 있다.

그날 호가 이미 저장소에 있으면 예비 실행은 `gate` 작업에서 바로 끝나므로 메일이 두 번 가지 않는다. 손으로 돌린 실행은 언제나 끝까지 돈다. 날짜는 모든 단계에서 KST로 센다.

| 작업 | 저장소 권한 | 하는 일 |
|---|---|---|
| `edit` | 읽기 | 후보를 모으고 Claude가 `issues/<날짜>/digest.json`(초안)을 쓴다. 윤문 단계가 말투만 다시 고쳐 `digest.polished.json`에 쓴다 |
| `publish` | 쓰기 | 저장소를 새로 받아 정해진 결과 파일만 꺼내고, 검사하고, 메일과 상세 페이지를 만들고, 커밋·푸시한 뒤 메일을 보낸다 |
| `notify` | 읽기 | 앞 두 작업이 실패하거나 취소되거나 시간을 넘기면 실패 메일을 보낸다 |

후보는 RSS 서른세 곳과 GitHub 주제 검색, Hacker News, Hugging Face의 오늘의 논문과 뜨는 모델에서 100건까지 모은다. 글은 출처마다 한 건씩 돌아가며 뽑는다. 하루 수십 건을 내는 매체가 공식 블로그를 밀어내지 않게 하려는 것이다. Anthropic은 공식 피드가 없어 다른 사람이 만든 피드(Olshansk/rss-feeds)를 쓴다.

검사는 스키마와 코너별 항목 수, 글자 수, 원문 링크, 최근 30일 안에 나간 원문과 1분 용어의 중복을 본다.

윤문본은 초안과 항목 구성, 출처, 태그가 같고 초안에 없던 숫자나 영문 낱말이 생기지 않았을 때만 쓴다. 하나라도 어긋나면 초안이 그대로 나간다. 메일을 만들고 보내는 일은 템플릿과 네이버 SMTP로 하고 AI를 쓰지 않는다.

월요일에는 지난주 digest 일곱 개를 모아 `weekly/<YYYY-Www>.md` 주간 노트를 쓴다. 지난주 소식을 비용·능력·표준·규제 네 신호와 소음으로 다시 나눈 글이다. 주간 노트가 실패해도 그날 메일은 그대로 나가고 알림만 한 통 더 간다.

## 웹에서 읽은 글을 믿지 않는다

매일 남이 쓴 글을 읽어 오는 일이라, 그 안에 숨은 지시가 섞여 있어도 Claude가 메일을 보내거나 명령을 돌릴 수 없게 하고 싶었다.

Claude가 쓸 수 있는 도구는 Read, Write, WebFetch, WebSearch 넷뿐이고 윤문 단계는 Read와 Write 둘이다. 셸 실행과 커밋, 발송은 Claude 밖의 파이썬이 맡는다. Claude가 도는 `edit` 작업의 토큰은 읽기 권한뿐이고, 저장소를 받을 때 푸시용 인증 정보도 남기지 않는다.

`publish`는 저장소를 새로 받아서 시작하고, `edit`이 올린 아티팩트에서 이름이 정해진 파일만 옮긴다. 다른 것이 섞여 있으면 거기서 멈춘다. 검사 없이 커밋되는 수집 결과는 Claude가 돌기 전에 sha256을 재어 넘기고, 받은 파일이 그 값과 다르면 역시 멈춘다. 같은 이름으로 다시 올린 아티팩트를 받지 않도록 업로드 단계가 돌려준 ID로만 받는다.

Claude가 편집 중에 코드나 다른 파일을 고쳤더라도 그 변경은 `edit` 실행기와 함께 사라진다. 메일 비밀번호를 받는 코드는 커밋된 그대로다.

커밋하는 것은 제목, 링크, 출처, 날짜, 별 수 같은 메타데이터와 완성된 호뿐이다. 기사 본문은 실행기의 `.work/`에만 두고 올리지 않는다. 상세 페이지의 원문 인용도 항목마다 15단어 미만 한 번으로 묶었다.

## 실패한 날

Claude가 `digest.json`을 쓰지 않았거나 깨진 JSON을 쓴 날은 커밋도 메일도 없다. `notify`가 멈춘 단계 이름과 실행 기록 링크를 담아 실패 메일을 보낸다. `notify`는 표준 라이브러리만으로 돌아서 패키지 설치가 실패한 날에도 메일은 나간다.

커밋한 뒤에는 그날 상세 페이지가 Pages에서 열릴 때까지 최대 3분을 기다린다. 그래도 안 열리면 메일을 먼저 보낸다. 링크가 잠깐 404를 내더라도 메일이 안 오는 것보다는 낫다고 봤다.

## 구독 토큰을 쓰는 이유

편집 단계는 [claude-code-action](https://github.com/anthropics/claude-code-action)을 Claude 구독의 OAuth 토큰으로 돌린다. 내 구독 한도 안에서 나 한 사람이 받아 볼 메일을 만드는 개인 용도로만 쓴다. 남에게 보내거나 서비스로 돌리려면 구독 토큰이 아니라 API 키와 그에 맞는 약관을 따라야 한다.

API 키는 저장소에도 워크플로에도 두지 않았다. 둘이 같이 있으면 구독 대신 API 요금이 조용히 나가기 때문이다. 토큰이 만료되거나 한도가 차서 편집이 실패한 날은 그냥 건너뛴다. 실패 메일에 토큰을 다시 만드는 명령(`claude setup-token`)을 적어 두었다.

모델은 매일 편집에 `claude-sonnet-5-5`(최대 60턴)와 윤문에 같은 모델(최대 12턴), 월요일 주간 노트에 `claude-opus-5-5`(최대 30턴)를 쓴다.

## 비밀값

저장소의 Settings → Secrets and variables → Actions에 넷을 넣는다.

| 이름 | 쓰는 곳 | 내용 |
|---|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | `edit`의 Claude 단계 | 노트북에서 `claude setup-token`으로 만든 구독 토큰 |
| `NAVER_USER` | 발송·실패 메일 단계 | 보내는 네이버 계정 주소 |
| `NAVER_APP_PASSWORD` | 발송·실패 메일 단계 | 네이버 2단계 인증의 애플리케이션 비밀번호 |
| `MAIL_TO` | 발송·실패 메일 단계 | 받는 주소. 여럿이면 쉼표로 가른다 |

`GITHUB_TOKEN`은 Actions가 알아서 준다. `edit`에서는 읽기 권한으로 GitHub 검색과 claude-code-action에 쓰고, `publish`에서만 쓰기 권한으로 커밋을 푸시한다. claude-code-action에는 이 토큰을 `github_token`으로 넘겨서 Claude GitHub 앱을 설치하지 않고 돌린다.

## 직접 돌리기

파이썬 3.12에서 만들었다. 윈도우 11에서 테스트를 돌렸고 워크플로는 우분투 실행기에서 돈다. 패키지 버전은 `requirements.txt`에 고정했다.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # 맥·리눅스는 .venv/bin/python
.venv/Scripts/python -m pytest
```

단계는 `python -m jogan.cli <명령> [--date YYYY-MM-DD]`로 하나씩 부른다. 날짜를 안 주면 KST 오늘이다.

| 명령 | 만드는 것 |
|---|---|
| `collect` | `data/<날짜>/candidates.json`, `data/stars.json`, `.work/texts/` |
| `prompt --kind daily` | `.work/prompt.md`. 윤문은 `--kind polish --out .work/prompt-polish.md`, 주간은 `--kind weekly --out .work/prompt-weekly.md` |
| `pick --polished <파일>` | 윤문본이 검사를 통과하고 초안의 사실을 그대로 두었으면 `issues/<날짜>/digest.json`을 윤문본으로 바꾼다 |
| `check` | 위반이 있으면 한국어로 찍고 종료 코드 1 |
| `images` | `issues/<날짜>/images.json`에 항목별 원문 대표 사진 주소를 적는다. 못 찾아도 0으로 끝난다 |
| `render` | `docs/`, `.work/email.html`, `.work/email_subject.txt`, `.work/email.txt`. `images.json`이 있으면 사진을 넣는다 |
| `send` | `.work/`의 메일을 보낸다. 비밀값 셋이 환경 변수에 있어야 하고, 메일 서버 오류는 한 줄로 알리고 1로 끝난다 |
| `fail-mail --stage <이름> --run-url <주소>` | 실패 알림 메일 |
| `check-weekly --week 2026-W43` | 주간 노트 검사 |

편집 단계만은 로컬 명령이 없다. `.work/prompt.md`를 만든 뒤 Claude Code에서 그 파일을 읽혀 `issues/<날짜>/digest.json`을 쓰게 하면 같은 흐름을 손으로 따라갈 수 있다. 수집 출처와 키워드는 `config/sources.json`, Pages 주소와 메일 제목 형식은 `config/site.json`에서 고친다.

## 주간 노트를 노트북으로 옮기기

`tools/import_weekly.py`는 저장소의 `weekly/` 목록을 읽고, 내 노트 폴더에 아직 없는 주간 노트만 받아 `AI 조간 주간 <YYYY-Www>.md`로 저장한다. 이미 있는 파일은 절대 덮어쓰지 않는다. 내가 고친 노트를 지키려는 것이다.

처음 한 번, 받을 폴더를 직접 정해 설정 파일을 만든다.

```powershell
python "<저장소 경로>\tools\import_weekly.py" --init "<노트를 받을 폴더>"
```

설정은 `%LOCALAPPDATA%\ai-jogan\config.json`의 `dest`에 들어가고, 폴더는 첫 노트를 받을 때 만든다. 한 번만 다른 곳에 받고 싶으면 `--dest`를 주거나 환경 변수 `AI_JOGAN_DEST`를 쓴다. 둘 다 있으면 `--dest`를 따른다. 셋 다 없으면 아무것도 받지 않고 로그에 그 사실만 남긴다.

네트워크가 끊겨도 종료 코드는 늘 0이고, 무슨 일이 있었는지는 `%LOCALAPPDATA%\ai-jogan\import.log`에 한 줄씩 남긴다.

윈도우 작업 스케줄러에는 `tools/import_weekly_task.xml`로 등록한다. 로그온할 때와 매주 월요일 10:00에 돌고, 그 시각을 놓치면 다음 기회에 바로 돈다. PowerShell 7에서 저장소 경로를 넣어 한 번 실행한다.

```powershell
schtasks /Create /TN "AI 조간 주간 가져오기" /XML "<저장소 경로>\tools\import_weekly_task.xml"
```

XML 안의 파이썬 경로와 스크립트 경로는 지금 노트북 기준이라, 다른 기기에서는 두 경로를 먼저 고친다.

## 지금 상태

2026년 12월 22일까지 55호와 주간 노트 여덟 편이 나갔다. 예약 실행이 늦는 문제는 풀지 못했다.

라이선스 파일은 두지 않았다. 호마다 걸린 기사와 사진의 권리는 각 원문에 있다.
