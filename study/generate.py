"""LLM 단계: 강의 정리, 출제 프로파일, 예상문제 생성(A/B), 적중 판정."""
import json

from .llm import ask_json

N_QUESTIONS = 12
TYPES = ["개념 빈칸", "코드·명령어 빈칸", "인물·약자", "계산"]
N_ADVANCED = 5
ADVANCED_TYPES = {"코드·명령어 빈칸", "계산"}


def level_of(q: dict) -> str:
    """문제 난이도. 생성할 때 매긴 level을 쓰고, 없으면(예전에 분석한 과목) 유형으로 어림한다."""
    if q.get("level") in ("basic", "advanced"):
        return q["level"]
    return "advanced" if q.get("type") in ADVANCED_TYPES else "basic"

GROUNDING_RULE = """규칙:
- 주어진 강의자료에 적힌 내용만 사용한다. 자료에 없는 지식을 보태지 않는다.
- page는 근거가 있는 쪽 번호([p.N]의 N)다.
- evidence는 그 쪽 원문에서 한 글자도 바꾸지 않고 그대로 복사한 15~80자 구절이다. 요약하거나 고쳐 쓰지 않는다.
- JSON만 출력한다."""

ANALYZE_SYS = f"""너는 대학 강의자료를 시험 대비용으로 정리하는 조교다.
{GROUNDING_RULE}

출력 형식:
{{"title": "강의 주제", "summary": ["핵심을 담은 문장 3~5개"],
 "concepts": [{{"name": "개념 이름", "explanation": "한두 문장 설명", "page": 3, "evidence": "원문 구절"}}]}}
concepts는 시험에 나올 만한 것 8~12개."""

GENERATE_SYS = f"""너는 대학 강의자료로 시험 예상문제를 만드는 조교다.
{GROUNDING_RULE}
- 문제는 정확히 {N_QUESTIONS}개. 모두 빈칸 채우기 또는 단답형이고, stem에서 답이 들어갈 자리는 ____ 로 표시한다.
- type은 {TYPES} 중 하나.
- answer는 짧게(단어, 구, 숫자, 코드 조각). "계산" 유형이 아니면 answer가 page 쪽 원문에 그대로 있어야 한다.
- aliases에는 같은 답의 다른 표기(한글/영문, 띄어쓰기 차이)를 넣는다. 없으면 빈 배열.
- 같은 내용을 묻는 문제를 두 번 내지 않는다.
- concept은 주어진 "개념 목록"의 이름 중 그 문제가 묻는 개념 하나를 글자 그대로 적는다.
- stem만 읽고도 답이 하나로 정해지게 쓴다. 답이 여러 개 가능한 문제는 내지 않는다.
- level은 난이도다. "basic" 또는 "advanced".
  - basic: 정의나 설명을 주고 그 용어·이름을 묻는 문제. 용어를 외웠으면 풀린다.
  - advanced: 용어만 외워서는 안 되고 내용을 이해해야 풀리는 문제. 다음 중 하나여야 한다.
    (1) 코드나 명령어에서 핵심 부분을 채우기
    (2) 자료에 나온 수치로 계산하기(출력 크기, 개수 등)
    (3) 자료가 함께 설명한 비슷한 것들 가운데, 주어진 조건에 맞는 하나를 가려내기
    (4) 자료에 적힌 결과·증상·목적을 주고, 그 원인이 되는 개념이나 써야 할 방법을 묻기
  - advanced도 자료에 적힌 내용만 쓴다. 자료에 없는 상황이나 수치를 지어내지 않는다. "계산"이 아니면 answer가 page 쪽 원문에 그대로 있어야 한다.
- {N_QUESTIONS}개 중 {N_ADVANCED}개 이상을 advanced로 낸다. 자료에 코드나 수치가 없으면 (3), (4)로 채운다. basic 문제에 advanced를 붙이지 않는다.

출력 형식:
{{"questions": [{{"type": "개념 빈칸", "level": "basic", "concept": "개념 이름", "stem": "…은 ____ 이다.", "answer": "정답", "aliases": [], "page": 3, "evidence": "원문 구절"}}]}}"""

SOLVE_SYS = """너는 시험을 보는 학생이다. 주어진 강의자료 발췌만 보고 각 문제의 빈칸(____)에 들어갈 답을 쓴다.
- 자료에서 답을 찾을 수 없거나 답이 여러 개 가능하면 answer를 빈 문자열로 둔다. 추측하지 않는다.
- 답은 짧게(단어, 구, 숫자, 코드 조각) 쓴다. JSON만 출력한다.
출력 형식: {"answers": [{"id": 0, "answer": "답"}]}"""

DIAGNOSE_SYS = """너는 학습 코치다. 학생이 틀린 문제와 그 문제가 나온 강의자료 발췌를 보고, 개념별로 무엇이 부족한지와 무엇을 공부하면 좋은지 알려준다.
- 주어진 강의자료 발췌에 있는 내용만 근거로 삼는다. 자료에 없는 내용을 지어내지 않는다.
- diagnosis는 학생의 오답을 보고 무엇을 헷갈렸는지 한두 문장으로 쓴다. 답을 비워 둔 경우는 그 내용을 외우지 못한 것으로 본다.
- study는 그 개념에서 다시 확인할 내용 2~3개를 구체적으로 쓴다(외울 용어, 구분해야 할 것, 따라 써 볼 코드 등).
- JSON만 출력한다.
출력 형식: {"overall": "전체 상태를 요약한 두세 문장", "items": [{"concept": "개념 이름", "diagnosis": "…", "study": ["…"]}]}"""

PROFILE_SYS = """너는 시험 출제 경향을 분석하는 조교다. 주어진 기출 문항만 보고 판단한다. JSON만 출력한다.
출력 형식:
{"types": [{"name": "유형 이름", "share": 30, "description": "어떤 식으로 묻는지"}],
 "tendencies": ["출제 경향을 설명하는 문장 3~5개 (어떤 종류의 내용을, 어느 정도 세부까지 묻는지)"]}
share는 문항 비중(%)이고 합이 100이다."""

JUDGE_SYS = """너는 채점자다. 실제 시험의 빈칸 하나하나에 대해, 예상문제 목록 중 같은 지식을 묻는 문제가 있는지 판정한다.
- "적중"의 조건: 예상문제의 정답이 실제 빈칸(【?】 자리)의 정답과 같은 것을 가리켜야 한다. 표기(한글/영문, 띄어쓰기, 괄호)만 다른 것은 같은 것으로 본다.
- 적중이 아닌 경우: 주제만 같고 정답이 다른 것(예: 실제 정답 adam, 예상문제 정답 rmsprop). 실제 정답이 예상문제의 문제 문장에 이미 적혀 있고 예상문제는 다른 것을 묻는 것. 약자를 묻는 문제와 약자의 원어를 묻는 문제처럼 묻는 방향이 반대인 것.
- 확신이 없으면 null로 둔다.
- JSON만 출력한다.
출력 형식: {"results": [{"id": "b1", "match": 12, "reason": "한 문장"}]}
match는 예상문제 번호 또는 null. 모든 빈칸 id에 대해 하나씩 답한다."""


def lecture_text(lecture: dict) -> str:
    return "\n\n".join(f"[p.{p['n']}]\n{p['text']}" for p in lecture["pages"])


def analyze(lecture: dict) -> dict:
    return ask_json(ANALYZE_SYS, f"강의자료: {lecture['id']}\n\n{lecture_text(lecture)}", "analyze")


def profile(blocks: list[dict]) -> dict:
    shown = [{"문항": b["no"], "문제": b["stem"], "정답": b["answers"]} for b in blocks]
    return ask_json(PROFILE_SYS, "기출 문항:\n" + json.dumps(shown, ensure_ascii=False, indent=1), "profile")


def solve(lecture: dict, items: list[dict]) -> dict[int, str]:
    """교차 풀이: 문제를 만든 호출과 별개의 호출이 근거 쪽만 보고 다시 푼다. 문제 번호 -> 답."""
    if not items:
        return {}
    pages = {p["n"]: p["text"] for p in lecture["pages"]}
    used = sorted({q["page"] for q in items})
    excerpt = "\n\n".join(f"[p.{n}]\n{pages[n]}" for n in used)
    asked = [{"id": i, "문제": q["stem"], "참고 쪽": q["page"]} for i, q in enumerate(items)]
    out = ask_json(SOLVE_SYS, f"강의자료 발췌:\n{excerpt}\n\n문제:\n"
                   + json.dumps(asked, ensure_ascii=False, indent=1), "solve")
    return {a["id"]: str(a.get("answer", "")) for a in out.get("answers", [])
            if isinstance(a, dict) and isinstance(a.get("id"), int)}


def diagnose(weak: list[dict]) -> dict:
    return ask_json(DIAGNOSE_SYS, json.dumps(weak, ensure_ascii=False, indent=1), "diagnose")


def questions(lecture: dict, concepts: list[str], prof: dict | None, examples: list[dict] | None) -> list[dict]:
    """prof와 examples가 없으면 A(강의자료만), 있으면 B(기출 프로파일과 예시 사용)."""
    user = (f"강의자료: {lecture['id']}\n개념 목록: {json.dumps(concepts, ensure_ascii=False)}\n\n"
            f"{lecture_text(lecture)}")
    if prof:
        shown = [{"문제": b["stem"], "정답": b["answers"]} for b in examples]
        user = ("이 과목의 과거 시험 분석 결과다. 이 출제 방식과 세부 수준에 맞춰 문제를 낸다.\n"
                "예시 문항은 다른 강의에서 나온 것일 수 있다. 예시를 그대로 베끼지 말고 아래 강의자료에서 낸다.\n"
                f"출제 경향:\n{json.dumps(prof, ensure_ascii=False, indent=1)}\n"
                f"기출 예시:\n{json.dumps(shown, ensure_ascii=False, indent=1)}\n\n" + user)
    out = ask_json(GENERATE_SYS, user, "genB" if prof else "genA")
    return [q for q in out.get("questions", []) if isinstance(q, dict)][:N_QUESTIONS]


def judge(blanks: list[dict], pool: list[dict]) -> dict[str, dict]:
    """빈칸 id -> {"match": 예상문제 번호 또는 None, "reason": ...}"""
    if not blanks or not pool:
        return {}
    listed = "\n".join(f"{i}. {q['stem']}  (정답: {q['answer']})" for i, q in enumerate(pool))
    asked = [{"id": b["id"], "문제": b["stem"], "정답": b["answer"]} for b in blanks]
    out = ask_json(JUDGE_SYS, f"예상문제 목록:\n{listed}\n\n실제 시험 빈칸:\n"
                   + json.dumps(asked, ensure_ascii=False, indent=1), "judge")
    result = {}
    for r in out.get("results", []):
        m = r.get("match") if isinstance(r, dict) else None
        if isinstance(r, dict) and r.get("id"):
            ok = isinstance(m, int) and not isinstance(m, bool) and 0 <= m < len(pool)
            result[r["id"]] = {"match": m if ok else None, "reason": str(r.get("reason", ""))}
    return result
