# 강의자료 학습 에이전트

분석한 과목을 바로 열어 보기: https://jung-seon-woo.github.io/study-agent/app/ (개념 정리, 문제 풀이, 약점 진단, 검증 결과)

이어서 개발할 때는 [인수인계 문서](HANDOVER.md)를 먼저 읽으세요.

강의자료나 자격증 교재(PDF, PPTX)를 올리면 개념을 정리하고, 예상문제를 만들고, 결과를 검증한 뒤, 틀린 문제로 약한 개념을 알려 줍니다. 웹 화면, Claude용 MCP 서버, 명령줄 세 가지로 쓸 수 있고 셋이 같은 데이터를 씁니다.

```
웹 화면 (study-web)   ─┐
Claude (study-mcp)    ─┼─▶ service.py ─▶ ~/.study-agent/data/
명령줄 (study)        ─┘
```

- 개발 보고서: [REPORT.md](REPORT.md)
- 다음 화면 시안(눌러 볼 수 있음): [docs/index.html](docs/index.html)
- 지금 화면 그림: [docs/screens](docs/screens)

## 설치하기 (Windows)

만들어 둔 결과만 보려면 설치 없이 위의 링크를 여세요. 내 강의자료를 분석하려면 아래 순서대로 합니다. 비용은 들지 않습니다.

### 1. 무료 AI 키 발급

1. https://aistudio.google.com/apikey 에 구글 계정으로 로그인합니다.
2. **API 키 만들기**(Create API key)를 누르고 나온 키를 복사합니다. 결제 정보는 등록하지 않아도 됩니다.

Gemini 키 하나면 됩니다. Gemini가 막힐 때 대신 쓸 예비 키가 필요하면 https://openrouter.ai/keys 에서 하나 더 발급받습니다.

### 2. uv 설치

uv는 파이썬과 필요한 부품을 알아서 받아 주는 프로그램입니다. PowerShell을 열어 아래 한 줄을 실행하고, 끝나면 창을 닫습니다.

```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### 3. 프로그램 받기

이 페이지 위쪽의 초록색 **Code** → **Download ZIP**을 누르고, 받은 파일의 압축을 풉니다.

### 4. 키 넣기

`start.bat`이 있는 폴더에 메모장으로 `.env` 파일을 만들고 아래처럼 적습니다.

```
GEMINI_API_KEY=복사한 키
GEMINI_MODEL=gemini-3.5-flash-lite
```

예비 키도 있으면 `OPENROUTER_API_KEY=복사한 키`를 한 줄 더 적습니다. 저장할 때 파일 형식을 **모든 파일**로 바꿔야 `.env.txt`가 되지 않습니다.

### 5. 실행

`start.bat`을 더블클릭합니다. 처음에는 부품을 받느라 시간이 걸리고, 끝나면 브라우저가 열립니다. 끝낼 때는 검은 창을 닫습니다.

### 주의

- 키는 비밀번호처럼 다루세요. 깃허브나 게시판, 단톡방에 올리면 안 됩니다.
- Gemini 무료 등급에 보낸 내용은 구글이 서비스 개선에 쓸 수 있습니다. 개인정보가 든 파일은 올리지 마세요.
- `'uv'은(는) 내부 또는 외부 명령... 아닙니다`가 나오면 2번을 한 뒤 컴퓨터를 다시 시작하세요.

## 웹 화면

`start.bat`을 더블클릭하거나 `uv run study-web`. http://127.0.0.1:8010 에서 파일을 끌어다 놓고 "분석 시작"을 누릅니다.
이름에 `시험`, `기출`, `중간`, `기말`, `exam`이 들어간 PDF는 기출로 자동 인식하며, 파일 이름을 눌러 바꿀 수 있습니다. 기출은 없어도 됩니다.

로그인이 없으므로 인터넷에 공개하면 안 됩니다.

## Claude에서 쓰기 (MCP 서버 + skill)

플러그인으로 설치하면 MCP 서버와 사용 방법 skill이 함께 들어갑니다. Claude Code에서:

```
/plugin marketplace add jung-seon-woo/study-agent
/plugin install study@study-agent
```

MCP 서버만 연결하려면: `claude mcp add study -- uv run --quiet --directory <이 폴더> study-mcp`

그다음 "딥러닝 과목 문제 5개 내줘", "내 약점 알려줘", "이 폴더 자료 분석해줘"처럼 말하면 됩니다.

| 도구 | 하는 일 |
|---|---|
| `list_courses`, `get_status` | 과목 목록, 분석 진행 상황 |
| `analyze_materials` | 폴더의 자료로 과목 만들기 |
| `get_concepts` | 강의별 요약과 개념 |
| `get_questions` | 풀 문제 받기 (정답 없음) |
| `submit_answer`, `mark_correct` | 채점과 기록 |
| `get_weakness`, `get_study_advice` | 약한 개념, AI 학습 조언 |
| `get_verification` | 검증 결과와 A/B 통계 |
| `delete_course` | 과목 삭제 |

## 명령줄

```
uv run study list
uv run study analyze <폴더> [--exam 시험지.pdf] [--name 과목이름]
uv run study quiz <과목 id> [-n 5] [--wrong]
uv run study weak <과목 id>
uv run study verify <과목 id>
uv run study delete <과목 id>
uv run study report --lectures <폴더> --exam <시험지.pdf>   # 서버 없이 열리는 report.html
```

## 검증 방법

| 단계 | 방법 | 기출 필요 |
|---|---|---|
| 근거 대조 | 정리와 문제마다 인용 구절과 정답이 적어 낸 쪽 원문에 있는지 코드로 확인. 없으면 버림 | 아니오 |
| 교차 풀이 | 별도 LLM 호출이 근거 쪽만 보고 문제를 다시 풀고, 답이 다르면 제외 | 아니오 |
| 기출 적중률 | 기출 빈칸의 절반을 숨겨 두고 예상문제가 몇 칸을 맞혔는지 셈. LLM 채점자의 판정은 코드로 정답을 대조해 통과한 것만 인정 | 예 |
| A/B 비교 | A(강의자료만)와 B(기출 분석 추가)를 같은 문항 수로 만들어 비교. 적중률 차이의 95% 신뢰구간, 감지 가능한 최소 차이(MDE), 필요한 표본 수를 함께 표시 | 예 |

기출은 정답이 `___정답___` 형태로 본문에 들어 있어야 빈칸으로 인식합니다.

## 설정과 저장 위치

데이터와 키는 코드 폴더가 아니라 사용자 폴더 `~/.study-agent`에 둡니다. 플러그인으로 설치하면 Claude Code가 코드를 다른 폴더로 복사해 실행하므로, 코드 옆에 두면 웹 화면과 MCP 서버가 서로 다른 데이터를 보게 됩니다.

- LLM 키: `~/.study-agent/.env`의 `GEMINI_API_KEY`, `OPENROUTER_API_KEY` (없으면 코드 폴더의 `.env`, 옆 폴더 `agent-service/.env` 순서로 찾음)
- `GEMINI_RPM`: Gemini 분당 호출 수 제한(기본 12). 무료 한도에 걸리지 않게 합니다
- `STUDY_HOME`, `STUDY_DATA`: 위치를 바꿀 때
- `~/.study-agent/data/courses/<과목 id>/`: 올린 파일, 분석 결과(`course.json`), 풀이 기록(`attempts.jsonl`)
- `~/.study-agent/data/cache/`: LLM 응답 저장본. 호출이 실패하면 저장본으로 대신하고 검증 화면에 그 횟수를 표시합니다

코드를 고친 뒤 플러그인에 반영하려면 `plugin.json`의 버전을 올리고 `claude plugin marketplace update study-agent`, `claude plugin update study@study-agent`를 실행합니다.

## 시험

```
uv run pytest
```

LLM을 부르지 않습니다. `test_core.py`는 빈칸 분리·근거 대조·답 비교·A/B 통계를, `test_mcp.py`는 MCP 서버를 실제로 띄워 도구 11개를 확인합니다.

## 구성

| 경로 | 역할 |
|---|---|
| `study/service.py` | 과목, 풀이 기록, 약점 진단의 규칙. 웹·MCP·명령줄이 함께 씀 |
| `study/web.py`, `study/static/` | 웹 서버와 화면 |
| `study/mcp_server.py` | MCP 서버 (도구 11개) |
| `study/cli.py` | 명령줄 |
| `study/pipeline.py` | 분석 흐름 |
| `study/ingest.py` | PDF/PPTX 읽기, 중복 파일 제외, 시험지 빈칸 분리 |
| `study/generate.py` | LLM 프롬프트 |
| `study/evaluate.py` | 근거 대조, 채점, A/B 통계 (LLM 없음) |
| `study/paths.py` | 데이터와 키의 위치 |
| `study/llm.py` | LLM 호출, 속도 제한, 저장본 |
| `study/report.py` | 기출 검증 보고서 HTML |
| `skills/study/SKILL.md` | Claude용 사용 방법 |
| `.claude-plugin/`, `.mcp.json` | 플러그인·마켓플레이스 설정 |
| `tests/` | 자동 시험 |
