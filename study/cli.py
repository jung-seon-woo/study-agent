"""명령줄 도구. 웹 화면과 같은 data/ 폴더를 쓴다.

  uv run study list                          과목 목록
  uv run study analyze <폴더> [--exam 파일]   자료를 분석해 과목 만들기
  uv run study quiz <과목 id> [-n 5]          터미널에서 문제 풀기
  uv run study weak <과목 id>                 약한 개념 보기
  uv run study verify <과목 id>               검증 결과 보기
  uv run study delete <과목 id>               과목 지우기
  uv run study report --lectures <폴더> --exam <파일>   서버 없이 열리는 기출 검증 보고서(report.html)
"""
import argparse
import json
import sys
import time
from pathlib import Path

from . import pipeline, report, service

ROOT = Path(__file__).resolve().parent.parent


def cmd_list(args) -> None:
    rows = service.list_courses()
    if not rows:
        print("과목이 없습니다. study analyze <폴더> 로 만드세요.")
    for c in rows:
        m = c.get("meta") or {}
        print(f"{c['id']}  {c['status']:8} {c['name']}  (강의 {m.get('lectures', '-')}개, 문제 {m.get('usable', '-')}개"
              f"{', 기출 있음' if c.get('has_exam') else ''})")


def cmd_analyze(args) -> None:
    cid = service.add_from_folder(args.folder, args.name, args.exam, fresh=not args.reuse, style=args.style)
    print(f"과목 id: {cid}")
    last = None
    while True:
        s = service.status(cid)
        if s["progress"] != last:
            last = s["progress"]
            print(f"[{last['done']}/{last['total']}] {last['message']}")
        if s["status"] != "running":
            break
        time.sleep(1)
    if s["status"] == "error":
        sys.exit(f"분석 실패: {s['error']}")
    cmd_verify(argparse.Namespace(course=cid))


def cmd_quiz(args) -> None:
    items = service.questions(args.course, "wrong" if args.wrong else "new", args.n, args.lecture,
                              form="choice" if args.choice else "short")
    if not items:
        print("풀 문제가 없습니다.")
        return
    right = 0
    for i, q in enumerate(items, 1):
        print(f"\n[{i}/{len(items)}] ({q['concept']})\n{q['question']}")
        for n, c in enumerate(q.get("choices", []), 1):
            print(f"  {n}. {c}")
        try:
            answer = input("답> ")
        except (EOFError, KeyboardInterrupt):
            print("\n중단했습니다.")
            break
        if q.get("choices") and answer.strip() in ("1", "2", "3", "4"):
            answer = q["choices"][int(answer) - 1]
        r = service.submit(args.course, q["question_id"], answer)
        right += r["correct"]
        print(("정답" if r["correct"] else f"오답. 정답: {r['correct_answer']}") + f"   근거: {r['source']} “{r['evidence']}”")
    print(f"\n{right}/{len(items)} 정답. 약한 개념은 study weak {args.course} 로 확인하세요.")


def cmd_weak(args) -> None:
    w = service.weakness(args.course)
    print(f"푼 문제 {w['tried']}/{w['total']}, 정답 {w['correct']}개")
    for g in w["weak"]:
        pages = sorted({p for p in [g["page"], *(m["page"] for m in g["missed"])] if p})
        print(f"\n■ {g['concept']}  ({g['tried']}문제 중 {g['wrong']}개 틀림)\n  {g['explanation']}"
              f"\n  다시 볼 곳: {g['lecture']} " + ", ".join(f"p.{p}" for p in pages))
        for m in g["missed"]:
            print(f"  - {m['stem']}\n    내 답: {m['mine'] or '(비움)'} / 정답: {m['answer']}")


def cmd_verify(args) -> None:
    v = service.verification(args.course)
    print(f"개념 근거 확인 {v['concepts_with_source_confirmed']}, 문제 근거 확인 {v['questions_with_source_confirmed']}, "
          f"교차 풀이 통과 {v['questions_resolved_same_answer']}, 최종 {v['questions_shown_to_user']}문항(심화 {v['advanced_questions_shown']})")
    if v["ab_comparison"]:
        c = v["ab_comparison"]
        print(f"기출 적중률 A {c['a']:.0%}, B {c['b']:.0%} (숨긴 {c['n']}칸). 차이 {c['diff'] * 100:+.0f}%p, "
              f"95% 신뢰구간 {c['low'] * 100:+.0f} ~ {c['high'] * 100:+.0f}%p → {c['verdict']}")
        print(f"이 표본으로 감지할 수 있는 최소 차이는 약 {c['mde'] * 100:.0f}%p입니다.")


def cmd_delete(args) -> None:
    name = service.load(args.course)["name"]
    if not args.yes and input(f'"{name}" 과목을 지울까요? 되돌릴 수 없습니다. (y/N) ').strip().lower() != "y":
        print("취소했습니다.")
        return
    service.delete_course(args.course)
    print("지웠습니다.")


def cmd_report(args) -> None:
    exam = args.exam or next(args.lectures.glob("*시험*.pdf"))
    notes_file = service.DATA / "notes.json"  # 사람이 검토하며 남긴 기록 (문자열 목록), 없어도 됨
    notes = json.loads(notes_file.read_text("utf-8")) if notes_file.exists() else []
    data = pipeline.run(args.lectures, exam, lambda d, t, m: print(f"[{d}/{t}] {m}"), notes=notes)
    data.pop("texts")
    print(f"저장: {report.build(data, ROOT / 'report.html')}")


def cmd_export(args) -> None:
    from pathlib import Path

    from . import export
    out = Path(args.out)
    out.write_text(export.build(args.courses), "utf-8")
    print(f"저장: {out.resolve()} ({out.stat().st_size / 1e6:.1f}MB)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="study", description="강의자료 학습 에이전트")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="과목 목록").set_defaults(fn=cmd_list)
    p = sub.add_parser("analyze", help="폴더의 PDF/PPTX를 분석해 과목 만들기")
    p.add_argument("folder")
    p.add_argument("--exam", help="기출 시험지 PDF (없으면 파일 이름으로 자동 인식)")
    p.add_argument("--name", default="")
    p.add_argument("--reuse", action="store_true", help="저장된 AI 응답 재사용")
    p.add_argument("--style", default="", help='개념 정리 방식 (예: "용어 위주로 짧게")')
    p.set_defaults(fn=cmd_analyze)
    p = sub.add_parser("export", help="서버 없이 열리는 HTML 파일 하나로 내보내기")
    p.add_argument("courses", nargs="*", help="과목 id (비우면 전부)")
    p.add_argument("-o", "--out", default="study-agent.html")
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("quiz", help="터미널에서 문제 풀기")
    p.add_argument("course")
    p.add_argument("-n", type=int, default=5)
    p.add_argument("--wrong", action="store_true", help="틀린 문제만")
    p.add_argument("--choice", action="store_true", help="4지선다 객관식으로 풀기")
    p.add_argument("--lecture", default="")
    p.set_defaults(fn=cmd_quiz)
    for name, fn, text in (("weak", cmd_weak, "약한 개념"), ("verify", cmd_verify, "검증 결과")):
        p = sub.add_parser(name, help=text)
        p.add_argument("course")
        p.set_defaults(fn=fn)
    p = sub.add_parser("delete", help="과목 지우기")
    p.add_argument("course")
    p.add_argument("-y", "--yes", action="store_true")
    p.set_defaults(fn=cmd_delete)
    p = sub.add_parser("report", help="서버 없이 열리는 기출 검증 보고서 만들기")
    p.add_argument("--lectures", type=Path, default=ROOT.parent)
    p.add_argument("--exam", type=Path)
    p.set_defaults(fn=cmd_report)
    args = ap.parse_args()
    try:
        args.fn(args)
    except service.StudyError as e:
        sys.exit(str(e))
