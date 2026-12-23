"""검증과 채점. LLM을 쓰지 않는 부분은 전부 여기 있다."""
import math
import re
import unicodedata
from difflib import SequenceMatcher

from .ingest import norm


def ground(item: dict, lecture: dict, need_answer: bool) -> str | None:
    """근거 확인. 통과하면 None, 아니면 탈락 이유."""
    pages = {p["n"]: norm(p["text"]) for p in lecture["pages"]}
    page = item.get("page")
    if not isinstance(page, int) or page not in pages:
        return "쪽 번호가 자료에 없음"
    evidence = norm(item.get("evidence", ""))
    if len(evidence) < 8:
        return "근거 구절이 너무 짧음"
    if evidence not in pages[page]:
        return "근거 구절이 그 쪽 원문에 없음"
    if need_answer:
        if "____" not in str(item.get("stem", "")):
            return "빈칸 표시가 없음"
        answers = [norm(a) for a in [item.get("answer", ""), *(item.get("aliases") or [])]]
        if not answers[0]:
            return "정답이 비어 있음"
        if item.get("type") != "계산" and not any(a and a in pages[page] for a in answers):
            return "정답이 그 쪽 원문에 없음"
    return None


def plain(s: str) -> str:
    """원문 대조용: 수식 글꼴(𝑋→X)을 보통 글자로 바꾸고, 글자와 숫자만 남긴다(목록 기호, 문장부호 제거)."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(s)).lower().replace("×", "x"))


def locate(concept: dict, lecture: dict) -> str | None:
    """개념의 인용 구절을 원문에서 찾는다. 찾으면 page를 실제 쪽으로 바로잡고 None, 못 찾으면 이유.

    AI가 쪽 번호를 틀리게 적거나 떨어진 줄을 이어 붙인 경우는 원문에 있는 말이므로 인정한다:
    한 쪽에서 4자 이상 이어진 조각들로 구절의 90% 이상이 채워지면 찾은 것으로 본다.
    """
    quote = plain(concept.get("evidence", ""))
    if len(quote) < 8:
        return "근거 구절이 너무 짧음"
    said = concept.get("page") if isinstance(concept.get("page"), int) else 0
    pages = sorted(((p["n"], plain(p["text"])) for p in lecture["pages"]), key=lambda x: abs(x[0] - said))
    for n, text in pages:
        if quote in text:
            concept["page"] = n
            return None
    for n, text in pages:
        blocks = SequenceMatcher(None, quote, text, autojunk=False).get_matching_blocks()
        if sum(b.size for b in blocks if b.size >= 4) >= 0.9 * len(quote):
            concept["page"] = n
            return None
    return "근거 구절이 자료에 없음"


GREEK = dict(alpha="α", beta="β", gamma="γ", delta="δ", epsilon="ε", theta="θ", lambda_="λ", mu="μ", sigma="σ")


def foreign(sentence: str, source: str) -> list[str]:
    """문장에 나온 숫자와 영어 낱말 가운데 자료(source는 plain을 거친 전체 글)에 없는 것."""
    out = []
    for w in re.findall(r"\d[\d,.]*|[A-Za-z][A-Za-z0-9]+", unicodedata.normalize("NFKC", sentence)):
        key = plain(w)
        letter = GREEK.get(key) or GREEK.get(key + "_")
        if key not in source and key.rstrip("s") not in source and not (letter and letter in source):
            out.append(w)
    return out


def strict_hit(blank: dict, pool: list[dict]) -> int | None:
    """정답 문자열이 같은 예상문제 번호. 숫자뿐인 정답은 우연히 겹칠 수 있어 세지 않는다."""
    target = norm(blank["answer"])
    if not target or re.fullmatch(r"[\dx×]+", target):
        return None
    for i, q in enumerate(pool):
        if target in {norm(a) for a in [q.get("answer", ""), *(q.get("aliases") or [])]}:
            return i
    return None


def answers_overlap(blank: dict, question: dict) -> bool:
    """LLM 채점자의 판정을 코드로 다시 확인한다: 두 정답이 서로 포함 관계인가.

    짧거나 숫자뿐인 정답은 우연히 포함될 수 있어 완전히 같을 때만 인정한다.
    """
    target = norm(blank["answer"])
    for a in [question.get("answer", ""), *(question.get("aliases") or [])]:
        a = norm(a)
        if not a or not target:
            continue
        short = min(len(a), len(target)) < 3 or re.fullmatch(r"[\dx×]+", target) or re.fullmatch(r"[\dx×]+", a)
        if a == target or (not short and (a in target or target in a)):
            return True
    return False


def compare(a_rows: list[dict], b_rows: list[dict]) -> dict | None:
    """A/B 적중률 차이(B − A)의 95% 신뢰구간과, 이 표본으로 감지할 수 있는 최소 차이(MDE).

    두 방식을 같은 빈칸으로 채점했으므로 신뢰구간은 빈칸별 차이(대응 표본)로 계산한다.
    표본이 작아 정규 근사는 거칠다. MDE와 필요 표본 수는 유의수준 5%, 검정력 80%의
    두 비율 비교 공식으로 구한 어림값이다.
    """
    n = len(a_rows)
    if n < 2 or n != len(b_rows):
        return None
    a = [r["hit"] is not None for r in a_rows]
    b = [r["hit"] is not None for r in b_rows]
    pa, pb = sum(a) / n, sum(b) / n
    diffs = [int(y) - int(x) for x, y in zip(a, b)]
    diff = sum(diffs) / n
    se = math.sqrt(sum((d - diff) ** 2 for d in diffs) / (n - 1) / n)
    low, high = diff - 1.96 * se, diff + 1.96 * se
    p = min(max((pa + pb) / 2, 1 / (2 * n)), 1 - 1 / (2 * n))  # 0이나 1이면 분산이 0이 되어 버린다
    spread = 2 * p * (1 - p)
    verdict = "B가 높음" if low > 0 else "A가 높음" if high < 0 else "판단 보류"
    return {"n": n, "a": pa, "b": pb, "diff": diff, "low": low, "high": high, "verdict": verdict,
            "only_a": sum(x and not y for x, y in zip(a, b)), "only_b": sum(y and not x for x, y in zip(a, b)),
            "mde": 2.8 * math.sqrt(spread / n), "need_for_10p": math.ceil(spread * (2.8 / 0.10) ** 2)}


def score(blanks: list[dict], pool: list[dict], judged: dict[str, dict]) -> dict:
    """hit: 확정 적중(정답 문자열 일치, 또는 LLM 판정이 정답 대조까지 통과). judge: LLM 판정만."""
    rows = []
    for b in blanks:
        j = judged.get(b["id"], {})
        m, strict = j.get("match"), strict_hit(b, pool)
        hit = strict if strict is not None else (m if m is not None and answers_overlap(b, pool[m]) else None)
        rows.append({"id": b["id"], "no": b["no"], "stem": b["stem"], "answer": b["answer"],
                     "judge": m, "reason": j.get("reason", ""), "strict": strict, "hit": hit})
    return {"total": len(rows),
            "hits": sum(r["hit"] is not None for r in rows),
            "judge_hits": sum(r["judge"] is not None for r in rows),
            "strict_hits": sum(r["strict"] is not None for r in rows),
            "rows": rows}
