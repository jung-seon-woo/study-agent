"""과목, 풀이 기록, 약점 진단의 규칙을 한 곳에 둔다. 웹, MCP 서버, 명령줄이 모두 이 모듈을 쓴다.

과목 하나는 data/courses/<id>/ 폴더다: 올린 파일, course.json(분석 결과), texts.json(쪽별 원문),
attempts.jsonl(풀이 기록), report.html(기출 검증 보고서).
"""
import json
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import evaluate, generate, llm, pipeline, report
from .ingest import norm
from .paths import DATA

COURSES = DATA / "courses"
SUFFIXES = (".pdf", ".pptx")
EXAM_NAME = re.compile(r"시험|기출|exam|중간|기말", re.I)
ID = re.compile(r"^[0-9a-f]{12}$")
STALE = 300  # 분석 중이라고 적힌 채 이만큼(초) 갱신이 없으면 중단된 것으로 본다

LIVE: dict[str, dict] = {}  # 이 프로세스가 분석 중인 과목
RUN = threading.Lock()  # 분석은 한 번에 하나
WRITE = threading.Lock()


class StudyError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 오류."""


class NotFound(StudyError):
    pass


class Busy(StudyError):
    pass


# ---------- 과목 ----------

def course_dir(cid: str) -> Path:
    if not ID.match(str(cid)):
        raise NotFound("없는 과목입니다. list_courses로 과목 id를 확인하세요.")
    return COURSES / cid


def _save(course: dict) -> None:
    path = COURSES / course["id"] / "course.json"
    with WRITE:
        path.write_text(json.dumps(course, ensure_ascii=False), "utf-8")


def load(cid: str) -> dict:
    if cid in LIVE:
        return LIVE[cid]
    path = course_dir(cid) / "course.json"
    if not path.exists():
        raise NotFound("없는 과목입니다. list_courses로 과목 id를 확인하세요.")
    course = json.loads(path.read_text("utf-8"))
    if course["status"] == "running" and course.get("rework") and time.time() - path.stat().st_mtime > STALE:
        # 일부만 다시 만들다 멈춘 경우: 이전 정리와 문제는 그대로 있으므로 쓸 수 있는 과목이다
        course[course["rework"]] = "작업이 중간에 멈췄습니다. 이전 내용을 그대로 두었습니다."
        course.update(status="done", rework=None)
    if course["status"] == "running" and time.time() - path.stat().st_mtime > STALE:
        course.update(status="error", error="분석이 중간에 멈췄습니다. 과목을 지우고 다시 올려 주세요.")
    return course


def list_courses() -> list[dict]:
    out = []
    if COURSES.exists():
        for folder in COURSES.iterdir():
            if (folder / "course.json").exists():
                c = load(folder.name)
                row = {k: c.get(k) for k in ("id", "name", "created", "status", "has_exam", "meta", "progress")}
                if c["status"] == "done":  # 과목 목록에서 진도를 바로 보여 준다
                    ids = {q["qid"] for q in usable(c)}
                    done = [a for qid, a in attempts(folder.name).items() if qid in ids]
                    row.update(total=len(ids), tried=len(done), correct=sum(a["correct"] for a in done))
                out.append(row)
    return sorted(out, key=lambda c: c["created"], reverse=True)


def get_course(cid: str) -> dict:
    course = load(cid)
    ev = course.get("eval")
    return course | {"attempts": attempts(cid),
                     "compare": ev and evaluate.compare(ev["A"]["held"]["rows"], ev["B"]["held"]["rows"])}


def new_course(name: str, has_exam: bool) -> dict:
    """빈 과목을 만든다. 파일을 lectures/ 와 exam/ 에 넣은 뒤 start()를 부른다."""
    if RUN.locked():
        raise Busy("다른 과목을 분석하는 중입니다. 끝난 뒤 다시 시도해 주세요.")
    cid = uuid.uuid4().hex[:12]
    (COURSES / cid / "lectures").mkdir(parents=True)
    return {"id": cid, "name": name.strip()[:60] or "새 과목", "status": "running", "has_exam": has_exam,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "lectures": [], "eval": None,
            "progress": {"done": 0, "total": 1, "message": "자료를 읽는 중"}}


def start(course: dict, exam_path: Path | None, fresh: bool = True, wait: bool = False, style: str = "") -> str:
    cid = course["id"]
    course["style"] = generate.clean_style(style)
    LIVE[cid] = course
    _save(course)
    worker = threading.Thread(target=_analyze, args=(course, exam_path, fresh), daemon=not wait)
    worker.start()
    if wait:
        worker.join()
    return cid


def add_from_folder(folder: str | Path, name: str = "", exam: str | Path | None = None,
                    fresh: bool = True, wait: bool = False, style: str = "") -> str:
    """내 컴퓨터의 폴더(또는 파일 하나)에서 PDF/PPTX를 복사해 과목을 만들고 분석을 시작한다.

    exam을 주지 않으면 이름에 시험·기출·중간·기말·exam 이 들어간 PDF 하나를 기출로 쓴다.
    """
    src = Path(folder).expanduser()
    if not src.exists():
        raise StudyError(f"경로를 찾을 수 없습니다: {src}")
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.is_file())
    files = [p for p in files if p.suffix.lower() in SUFFIXES]
    exam_src = Path(exam).expanduser() if exam else next(
        (p for p in files if p.suffix.lower() == ".pdf" and EXAM_NAME.search(p.name)), None)
    if exam_src and (not exam_src.is_file() or exam_src.suffix.lower() != ".pdf"):
        raise StudyError(f"기출은 PDF 파일이어야 합니다: {exam_src}")
    lectures = [p for p in files if not exam_src or p.resolve() != exam_src.resolve()]
    if not lectures:
        raise StudyError(f"PDF나 PPTX 강의자료를 찾지 못했습니다: {src}")
    course = new_course(name or (src.stem if src.is_file() else src.name), bool(exam_src))
    base = COURSES / course["id"]
    for p in lectures:
        shutil.copy2(p, base / "lectures" / p.name)
    exam_path = None
    if exam_src:
        (base / "exam").mkdir()
        exam_path = Path(shutil.copy2(exam_src, base / "exam" / exam_src.name))
    return start(course, exam_path, fresh, wait, style)


def _analyze(course: dict, exam_path: Path | None, fresh: bool) -> None:
    cid = course["id"]
    base = COURSES / cid
    with RUN:
        llm.FRESH = fresh
        llm.stats.update(live=0, cached=0, fallback=0)
        llm.used_models.clear()
        try:
            def progress(done: int, total: int, message: str) -> None:
                course["progress"] = {"done": done, "total": total, "message": message}
                _save(course)  # 다른 프로세스(웹, MCP)에서도 진행 상황이 보이게

            data = pipeline.run(base / "lectures", exam_path, progress, course["lectures"].append,
                                style=course.get("style", ""))
            (base / "texts.json").write_text(json.dumps(data.pop("texts"), ensure_ascii=False), "utf-8")
            if data["eval"]:
                report.build(data, base / "report.html")
            course.update(data, status="done", llm=dict(llm.stats))
        except Exception as e:  # 어떤 실패든 화면에 이유를 보여 준다
            course.update(status="error", error=str(e)[:500])
        finally:
            llm.FRESH = False
            _save(course)
            LIVE.pop(cid, None)


STEP = threading.Lock()


def _rework(cid: str, message: str, error_key: str, job, wait: bool) -> str:
    """분석이 끝난 과목의 일부만 뒤에서 다시 만든다. job(course, sources, step)이 실패해도 과목은 쓰던 그대로 남는다."""
    course = load(cid)
    if course["status"] != "done":
        raise Busy("분석이 끝난 과목만 다시 만들 수 있습니다.")
    texts_path = course_dir(cid) / "texts.json"
    if not texts_path.is_file():
        raise StudyError("이 과목은 원문이 남아 있지 않아 다시 만들 수 없습니다. 자료를 다시 올려 주세요.")
    if not RUN.acquire(blocking=False):
        raise Busy("다른 과목을 분석하는 중입니다. 끝난 뒤 다시 시도해 주세요.")
    total, finished = len(course["lectures"]), 0
    course.update(status="running", rework=error_key, progress={"done": 0, "total": total, "message": message})
    course[error_key] = None
    LIVE[cid] = course
    _save(course)

    def step(text: str) -> None:
        nonlocal finished
        with STEP:
            finished += 1
            course["progress"] = {"done": finished, "total": total, "message": text}
            _save(course)

    def work() -> None:
        try:
            llm.FRESH = True
            texts = json.loads(texts_path.read_text("utf-8"))
            sources = [{"id": lec["id"], "pages": [{"n": int(n), "text": t} for n, t in texts.get(lec["id"], {}).items()]}
                       for lec in course["lectures"]]
            job(course, sources, step)
        except Exception as e:
            course[error_key] = str(e)[:300]
        finally:
            llm.FRESH = False
            course.update(status="done", rework=None)
            _save(course)
            LIVE.pop(cid, None)
            RUN.release()

    worker = threading.Thread(target=work, daemon=not wait)
    worker.start()
    if wait:
        worker.join()
    return cid


def relink(lec: dict) -> None:
    """문제에 붙은 개념 이름이 정리에 없으면 같은 쪽, 없으면 가장 가까운 쪽의 개념으로 잇는다."""
    concepts = lec["analysis"]["concepts"]
    names = {c["name"] for c in concepts}
    for v in ("A", "B"):
        for q in lec.get(v) or []:
            if q.get("concept") not in names:
                near = concepts if isinstance(q.get("page"), int) else []
                q["concept"] = min(near, key=lambda c: abs(c["page"] - q["page"]))["name"] if near else "기타"


def restyle(cid: str, style: str, wait: bool = False) -> str:
    """개념 정리만 새 방식으로 다시 만든다. 문제와 풀이 기록은 그대로 둔다.

    강의마다 LLM을 한 번씩 부르고, 새 개념도 근거 대조를 다시 거친다. 문제에 붙은 개념 이름이
    새 목록에 없으면 같은 쪽의 개념으로 다시 잇는다. 실패한 강의는 원래 정리를 그대로 둔다.
    """
    style = generate.clean_style(style)

    def job(course: dict, sources: list[dict], step) -> None:
        failed = []

        def one(source: dict) -> dict | None:
            try:
                analysis = generate.summarize(source, style)
                if not analysis["concepts"]:
                    raise StudyError("개념을 만들지 못했습니다.")
            except Exception as e:
                llm.log.warning("다시 정리 실패 [%s] %s", source["id"], e)
                failed.append(source["id"])
                step(f"다시 정리 실패: {source['id']}")
                return None
            step(f"다시 정리 완료: {source['id']}")
            return analysis

        with ThreadPoolExecutor(max_workers=3) as pool:
            fresh = list(pool.map(one, sources))
        if not any(fresh):
            raise StudyError("AI 서버가 응답하지 않습니다. 잠시 뒤 다시 시도해 주세요.")
        for lec, analysis in zip(course["lectures"], fresh):
            if not analysis:  # 실패한 강의는 이전 정리를 그대로 둔다
                continue
            lec["analysis"] = analysis
            relink(lec)
        if failed:
            course["restyle_error"] = f"강의 {len(failed)}개는 AI 응답을 받지 못해 이전 정리를 두었습니다: {', '.join(failed)}"
        every = [c for lec in course["lectures"] for c in lec["analysis"]["concepts"]]
        course["style"] = style
        course.setdefault("meta", {}).update(concepts=len(every), concepts_passed=sum(not c["fail"] for c in every))

    return _rework(cid, "개념 정리를 다시 만드는 중", "restyle_error", job, wait)


def make_choices(cid: str, wait: bool = False) -> str:
    """보기가 없는 문제에 4지선다 보기를 만들어 붙인다. 문제, 정답, 풀이 기록은 바꾸지 않는다."""
    def job(course: dict, sources: list[dict], step) -> None:
        def one(lec: dict, source: dict) -> None:
            generate.add_choices(source, [q for q in lec[lec["shown"]]
                                          if not q["fail"] and not q["doubt"] and not q.get("choices")])
            step(f"객관식 보기 완료: {source['id']}")

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(one, course["lectures"], sources))

    return _rework(cid, "객관식 보기를 만드는 중", "choices_error", job, wait)


def rename_course(cid: str, name: str) -> str:
    """과목 이름을 바꾼다. 바꾼 이름을 돌려준다."""
    name = " ".join(str(name).split())[:60]
    if not name:
        raise StudyError("과목 이름을 입력해 주세요.")
    if cid in LIVE:
        raise Busy("분석 중인 과목은 이름을 바꿀 수 없습니다. 끝난 뒤 바꿔 주세요.")
    course = load(cid)
    course["name"] = name
    _save(course)
    return name


def delete_course(cid: str) -> None:
    """올린 파일, 분석 결과, 풀이 기록을 모두 지운다."""
    folder = course_dir(cid)
    if cid in LIVE:
        raise Busy("분석 중인 과목은 지울 수 없습니다. 끝난 뒤 지워 주세요.")
    if not folder.is_dir():
        raise NotFound("없는 과목입니다.")
    shutil.rmtree(folder)


def reset_attempts(cid: str) -> int:
    """풀이 기록만 지운다. 올린 파일과 분석 결과는 그대로 둔다. 지운 기록 수를 돌려준다."""
    load(cid)
    path = course_dir(cid) / "attempts.jsonl"
    with WRITE:
        if not path.is_file():
            return 0
        n = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
        path.unlink()
    return n


# ---------- 문제와 풀이 ----------

def usable(course: dict) -> list[dict]:
    """사용자에게 보여 주는 문제: 근거 대조와 교차 풀이를 모두 통과한 것."""
    return [q for lec in course.get("lectures", []) for q in lec[lec["shown"]]
            if not q["fail"] and not q["doubt"]]


def attempts(cid: str) -> dict[str, dict]:
    """문제별 가장 최근 풀이."""
    path = course_dir(cid) / "attempts.jsonl"
    latest = {}
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                a = json.loads(line)
                latest[a["qid"]] = a
    return latest


def questions(cid: str, mode: str = "new", count: int = 5, lecture: str = "", concept: str = "",
              level: str = "", form: str = "short") -> list[dict]:
    """풀 문제를 고른다. mode: new(안 푼 문제), wrong(틀린 문제), all. 정답은 포함하지 않는다.

    level: basic(개념 위주), advanced(심화), 빈 값이면 가리지 않는다.
    form: short(짧은 주관식), choice(4지선다). choice는 보기가 있는 문제만 고르고 choices를 함께 준다.
    """
    if form not in ("short", "choice"):
        raise StudyError("form은 short, choice 중 하나입니다.")
    if mode not in ("new", "wrong", "all"):
        raise StudyError("mode는 new, wrong, all 중 하나입니다.")
    if level not in ("", "basic", "advanced"):
        raise StudyError("level은 basic, advanced 중 하나이거나 비워 둡니다.")
    done = attempts(cid)
    picked = []
    for q in usable(load(cid)):
        a = done.get(q["qid"])
        if lecture and lecture not in q["lecture"] or concept and concept not in q["concept"]:
            continue
        if mode == "new" and a or mode == "wrong" and (not a or a["correct"]):
            continue
        if level and generate.level_of(q) != level or form == "choice" and not q.get("choices"):
            continue
        picked.append({"question_id": q["qid"], "type": q["type"], "level": generate.level_of(q), "lecture": q["lecture"],
                       "concept": q["concept"], "question": q["stem"],
                       **({"choices": q["choices"]} if form == "choice" else {})})
    return picked[:max(1, min(int(count), 30))]


def submit(cid: str, qid: str, answer: str = "", override: bool = False) -> dict:
    """답을 채점하고 기록한다. override는 표기 차이로 틀렸을 때 사용자가 정답으로 고치는 것."""
    q = next((q for q in usable(load(cid)) if q["qid"] == qid), None)
    if not q:
        raise NotFound("없는 문제입니다.")
    answer = str(answer).strip()[:200]
    correct = override or (bool(norm(answer)) and norm(answer) in
                           {norm(a) for a in [q["answer"], *(q.get("aliases") or [])]})
    record = {"qid": qid, "answer": answer, "correct": correct, "override": override,
              "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    with WRITE, (course_dir(cid) / "attempts.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record | {"correct_answer": q["answer"], "also_accepted": q.get("aliases") or [],
                     "concept": q["concept"], "source": f"{q['lecture']} p.{q['page']}", "evidence": q["evidence"]}


def weakness(cid: str) -> dict:
    """틀린 문제를 개념별로 모은다. 다시 볼 쪽 번호는 근거 대조를 통과한 것만 싣는다."""
    course, latest = load(cid), attempts(cid)
    groups: dict[tuple, dict] = {}
    for lec in course.get("lectures", []):
        info = {c["name"]: c for c in lec["analysis"]["concepts"]}
        for q in lec[lec["shown"]]:
            a = latest.get(q["qid"])
            if not a or q["fail"] or q["doubt"]:
                continue
            c = info.get(q["concept"], {})
            g = groups.setdefault((lec["id"], q["concept"]), {
                "lecture": lec["id"], "concept": q["concept"], "explanation": c.get("explanation", ""),
                "page": c.get("page") if not c.get("fail") else None, "tried": 0, "wrong": 0, "missed": []})
            g["tried"] += 1
            if not a["correct"]:
                g["wrong"] += 1
                g["missed"].append({"qid": q["qid"], "stem": q["stem"], "answer": q["answer"], "mine": a["answer"],
                                    "page": q["page"], "evidence": q["evidence"]})
    weak = sorted((g for g in groups.values() if g["wrong"]), key=lambda g: (-g["wrong"], g["tried"]))
    tried = sum(g["tried"] for g in groups.values())
    return {"tried": tried, "correct": tried - sum(g["wrong"] for g in groups.values()),
            "total": len(usable(course)), "weak": weak,
            "strong": [g["concept"] for g in groups.values() if not g["wrong"]]}


def diagnose(cid: str) -> dict:
    """틀린 문제와 그 근거 쪽을 LLM에 주고 학습 조언을 받는다. 조언 문장은 검증하지 않는다."""
    weak = weakness(cid)["weak"][:5]
    if not weak:
        raise StudyError("틀린 문제가 없습니다.")
    texts = json.loads((course_dir(cid) / "texts.json").read_text("utf-8"))
    payload = []
    for g in weak:
        pages = sorted({m["page"] for m in g["missed"]} | ({g["page"]} if g["page"] else set()))[:3]
        payload.append({
            "concept": g["concept"], "설명": g["explanation"],
            "틀린 문제": [{"문제": m["stem"], "정답": m["answer"], "학생의 답": m["mine"] or "(비워 둠)"}
                      for m in g["missed"]],
            "강의자료 발췌": "\n".join(f"[p.{n}] {texts[g['lecture']].get(str(n), '')[:1200]}" for n in pages)})
    try:
        return generate.diagnose(payload)
    except RuntimeError as e:
        raise StudyError(f"AI 조언을 받지 못했습니다. 잠시 뒤 다시 시도해 주세요. ({e})") from e


# ---------- 요약 (MCP와 명령줄용) ----------

def concepts(cid: str, lecture: str = "") -> list[dict]:
    return [{"lecture": lec["id"], "title": lec["analysis"].get("title"), "summary": lec["analysis"].get("summary"),
             "concepts": [{"name": c["name"], "importance": c.get("importance"),
                           "explanation": " ".join([c["explanation"], *(c.get("details") or [])]),
                           "example": c.get("example") or None,
                           "source": None if c["fail"] else f"p.{c['page']}"} for c in lec["analysis"]["concepts"]]}
            for lec in load(cid).get("lectures", []) if lecture in lec["id"]]


def status(cid: str) -> dict:
    c = load(cid)
    return {"id": cid, "name": c["name"], "status": c["status"], "progress": c.get("progress"),
            "error": c.get("error"), "lectures_ready": [lec["id"] for lec in c["lectures"]]}


def verification(cid: str) -> dict:
    """검증 결과 숫자. 기출이 없는 과목은 exam_hit_rate가 None이다."""
    c = get_course(cid)
    cs = [x for lec in c["lectures"] for x in lec["analysis"]["concepts"]]
    qs = [q for lec in c["lectures"] for q in lec[lec["shown"]]]
    grounded = [q for q in qs if not q["fail"]]
    out = {"status": c["status"],
           "concepts_with_source_confirmed": f"{sum(not x['fail'] for x in cs)}/{len(cs)}",
           "questions_with_source_confirmed": f"{len(grounded)}/{len(qs)}",
           "questions_resolved_same_answer": f"{sum(not q['doubt'] for q in grounded)}/{len(grounded)}",
           "questions_shown_to_user": len(usable(c)),
           "advanced_questions_shown": sum(generate.level_of(q) == "advanced" for q in usable(c)), "exam_hit_rate": None, "ab_comparison": None,
           "llm_calls": c.get("llm"), "models": (c.get("meta") or {}).get("models")}
    if c.get("eval"):
        e = c["eval"]
        out["exam_hit_rate"] = {v: {"confirmed_hits": e[v]["held"]["hits"], "held_out_blanks": e[v]["held"]["total"],
                                    "hits_claimed_by_llm_judge": e[v]["held"]["judge_hits"]} for v in "AB"}
        out["ab_comparison"] = c["compare"]
    return out
