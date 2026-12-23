"""검증과 채점. LLM을 쓰지 않는 부분은 전부 여기 있다."""
import math
import re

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
