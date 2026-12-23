"""읽기 -> (기출 분석) -> 강의별 정리와 예상문제 -> 검증까지 돌린다. 시험지는 없어도 된다."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import evaluate, generate, llm
from .ingest import load_exam, load_lectures


def run(lecture_dir: Path, exam_path: Path | None = None, progress=None, on_lecture=None,
        notes: list[str] | None = None, style: str = "") -> dict:
    """progress(done, total, message)로 진행 상황을, on_lecture(result)로 끝난 강의를 알린다.

    시험지가 있으면 A(강의자료만)와 B(기출 분석 추가)를 둘 다 만들어 적중률을 비교하고 B를 보여 준다.
    없으면 A만 만든다.
    """
    lectures, skipped = load_lectures(lecture_dir, exam_path)
    lectures = [x for x in lectures if sum(len(p["text"]) for p in x["pages"]) > 200]
    if not lectures:
        raise ValueError("글자를 읽을 수 있는 강의자료가 없습니다. (스캔한 이미지 PDF는 읽지 못합니다)")
    exam = load_exam(exam_path) if exam_path else None
    if exam and not exam["blanks"]:
        raise ValueError("시험지에서 빈칸(___정답___ 형태)을 찾지 못했습니다. 시험지 없이 다시 올려 주세요.")

    total, done = (2 * len(lectures) + 4 if exam else len(lectures) + 1), 0

    def step(message: str) -> None:
        nonlocal done
        done += 1
        if progress:
            progress(done, total, message)

    step(f"자료 읽기 완료: 강의 {len(lectures)}개" + (f", 시험 빈칸 {len(exam['blanks'])}개" if exam else ""))

    prof = style_blocks = None
    held, seen = [], []
    if exam:
        # 시험지를 반으로 나눈다. 짝수 번째 문항은 B의 예시, 홀수 번째 문항은 채점 전용.
        style_blocks = [b for b in exam["blocks"] if b["index"] % 2 == 0 and b["answers"]]
        style_ids = {b["index"] for b in style_blocks}
        held = [b for b in exam["blanks"] if b["block"] not in style_ids]
        seen = [b for b in exam["blanks"] if b["block"] in style_ids]
        prof = generate.profile(style_blocks)
        step("기출 출제 경향 분석 완료")
    shown = "B" if exam else "A"

    def make(n: int, lecture: dict, out: dict, v: str) -> list[dict]:
        """한 강의의 예상문제를 v 방식으로 만들고 근거 검증까지 한다."""
        concepts = out["analysis"]["concepts"]
        names = [c["name"] for c in concepts]
        made = generate.questions(lecture, names, *((prof, style_blocks) if v == "B" else (None, None)))
        for i, q in enumerate(made):
            q["qid"] = f"{n}-{v}-{i}"
            q["lecture"] = lecture["id"]
            q["level"] = generate.level_of(q)
            q["fail"] = evaluate.ground(q, lecture, need_answer=True)
            q["doubt"] = None
            if q.get("concept") not in names:  # 목록에 없는 이름이면 같은 쪽의 개념으로 잇는다
                q["concept"] = next((c["name"] for c in concepts if c.get("page") == q.get("page")), "기타")
        return made

    def control(arg: tuple[int, dict, dict]) -> None:
        n, lecture, out = arg
        out["A"] = make(n, lecture, out, "A")
        step(f"비교용 문제(A 방식) 완료: {lecture['id']}")

    def work(arg: tuple[int, dict]) -> dict:
        n, lecture = arg
        analysis = generate.summarize(lecture, style)
        out = {"id": lecture["id"], "pages": len(lecture["pages"]), "analysis": analysis, "shown": shown,
               "A": None, "B": None}
        out[shown] = make(n, lecture, out, shown)
        # 교차 풀이: 보여 줄 문제만, 근거 검증을 통과한 것에 대해
        grounded = [q for q in out[shown] if not q["fail"]]
        solved = generate.solve(lecture, grounded)
        for i, q in enumerate(grounded):
            answer = solved.get(i, "")
            if not answer.strip():
                q["doubt"] = "다시 풀었을 때 답을 정하지 못함"
            elif not evaluate.answers_overlap({"answer": answer}, q):
                q["doubt"] = f"다시 풀었을 때 다른 답이 나옴: {answer}"
        try:
            generate.add_choices(lecture, [q for q in grounded if not q["doubt"]])
        except Exception as e:  # 보기를 못 만들어도 주관식으로는 쓸 수 있다
            llm.log.warning("객관식 보기 실패 [%s] %s", lecture["id"], e)
        step(f"정리와 예상문제 완료: {lecture['id']}")
        if on_lecture:
            on_lecture(out)
        return out

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(work, enumerate(lectures)))

    evaluation = None
    if exam:
        # 사용자에게 보일 결과는 위에서 끝났다. 여기부터는 A/B 비교를 위한 작업.
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(control, [(n, lec, results[n]) for n, lec in enumerate(lectures)]))
        evaluation = {}
        for v in "AB":
            every = [q for r in results for q in r[v]]
            passed = [q for q in every if not q["fail"]]  # A/B 공정 비교를 위해 근거 검증만 적용
            for i, q in enumerate(passed):
                q["idx"] = i
            evaluation[v] = {
                "generated": len(every), "passed": len(passed),
                "held": evaluate.score(held, passed, generate.judge(held, passed)),
                # A는 시험지를 전혀 보지 않았으므로 나머지 절반으로도 채점할 수 있다
                "seen": evaluate.score(seen, passed, generate.judge(seen, passed)) if v == "A" else None,
            }
            step(f"채점 완료: {v} 방식")

    concepts = [c for r in results for c in r["analysis"]["concepts"]]
    final = [q for r in results for q in r[shown]]
    return {
        "notes": notes or [],
        "meta": {"made": datetime.now().strftime("%Y-%m-%d %H:%M"), "models": sorted(llm.used_models),
                 "lectures": len(lectures), "pages": sum(len(x["pages"]) for x in lectures),
                 "skipped": skipped, "per_lecture": generate.N_QUESTIONS, "shown": shown,
                 "concepts": len(concepts), "concepts_passed": sum(not c["fail"] for c in concepts),
                 "questions": len(final), "grounded": sum(not q["fail"] for q in final),
                 "usable": sum(not q["fail"] and not q["doubt"] for q in final)},
        "exam": exam and {"file": exam["file"], "blanks": len(exam["blanks"]), "held": len(held),
                          "seen": len(seen), "unparsed": [b["no"] for b in exam["blocks"] if not b["answers"]],
                          "style_nos": [b["no"] for b in style_blocks]},
        "profile": prof, "lectures": results, "eval": evaluation,
        "texts": {x["id"]: {p["n"]: p["text"] for p in x["pages"]} for x in lectures},
    }
