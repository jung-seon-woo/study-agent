"""MCP 서버를 실제로 띄워서(stdio) 도구를 불러 보는 시험. LLM은 부르지 않는다.

임시 폴더(STUDY_DATA)에 작은 가짜 과목을 만들어 쓰므로 실제 data/ 는 건드리지 않는다.
"""
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]
CID = "aaaaaaaaaaaa"


def question(i, stem, answer, concept, **extra):
    return {"qid": f"0-A-{i}", "lecture": "1주차", "type": "개념 빈칸", "concept": concept, "stem": stem,
            "answer": answer, "aliases": [], "page": 1, "evidence": "원문 구절", "fail": None, "doubt": None} | extra


def make_course(data: Path) -> None:
    folder = data / "courses" / CID
    folder.mkdir(parents=True)
    course = {
        "id": CID, "name": "시험용 과목", "created": "2026-01-01 00:00:00", "status": "done", "has_exam": False,
        "eval": None, "meta": {"lectures": 1, "usable": 2},
        "lectures": [{"id": "1주차", "pages": 2, "shown": "A", "B": None,
                      "analysis": {"title": "신경망 기초", "summary": ["요약"], "concepts": [
                          {"name": "정규화", "explanation": "입력 크기를 맞춘다", "page": 1, "evidence": "e", "fail": None},
                          {"name": "Flatten", "explanation": "펼친다", "page": 2, "evidence": "e", "fail": "근거 없음"}]},
                      "A": [question(0, "입력값은 ____ 로 맞춘다", "정규화", "정규화",
                                     choices=["평균화", "정규화", "이진화", "증강"]),
                            question(1, "layers.____() 로 펼친다", "Flatten", "Flatten", aliases=["플랫튼"],
                                     type="코드·명령어 빈칸"),
                            question(2, "모호한 ____", "x", "정규화", doubt="다시 풀었을 때 다른 답이 나옴"),
                            question(3, "지어낸 ____", "y", "정규화", fail="근거 구절이 그 쪽 원문에 없음")]}]}
    (folder / "course.json").write_text(json.dumps(course, ensure_ascii=False), "utf-8")


async def call(session, tool, **args):
    r = await session.call_tool(tool, args)
    text = r.content[0].text if r.content else ""
    if r.is_error:
        return None, text
    data = r.structured_content
    if isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    return (json.loads(text) if data is None else data), text


async def scenario(data: Path) -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "--directory", str(ROOT), "study-mcp"],
                                   env=os.environ | {"STUDY_DATA": str(data)})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
        await s.initialize()
        names = {t.name for t in (await s.list_tools()).tools}
        assert names == {"list_courses", "analyze_materials", "get_status", "get_concepts", "get_questions",
                         "submit_answer", "mark_correct", "get_weakness", "get_study_advice", "get_verification",
                         "delete_course"}

        courses, _ = await call(s, "list_courses")
        assert [c["id"] for c in courses] == [CID]

        concepts, _ = await call(s, "get_concepts", course_id=CID)
        by_name = {c["name"]: c for c in concepts[0]["concepts"]}
        assert by_name["정규화"]["source"] == "p.1" and by_name["Flatten"]["source"] is None  # 미확인 개념은 쪽을 싣지 않는다

        qs, text = await call(s, "get_questions", course_id=CID, mode="new", count=10)
        assert [q["question_id"] for q in qs] == ["0-A-0", "0-A-1"]  # 검증에서 탈락한 두 문제는 안 나온다
        assert "answer" not in qs[0] and "정규화" not in json.dumps([q["question"] for q in qs], ensure_ascii=False)

        # 수준별로 골라 받기: 개념 문제는 basic, 코드·계산은 advanced
        assert [q["level"] for q in qs] == ["basic", "advanced"]
        basic, _ = await call(s, "get_questions", course_id=CID, level="basic")
        hard, _ = await call(s, "get_questions", course_id=CID, level="advanced")
        assert [q["question_id"] for q in basic] == ["0-A-0"] and [q["question_id"] for q in hard] == ["0-A-1"]
        none, _ = await call(s, "get_questions", course_id=CID, level="advanced", concept="정규화")
        assert none == []  # 조건에 맞는 문제가 없으면 빈 목록
        _, err = await call(s, "get_questions", course_id=CID, level="hard")
        assert "level" in err
        assert "choices" not in qs[0]  # 주관식이 기본
        mc, _ = await call(s, "get_questions", course_id=CID, form="choice")
        assert [q["question_id"] for q in mc] == ["0-A-0"] and len(mc[0]["choices"]) == 4  # 보기가 있는 문제만

        r, _ = await call(s, "submit_answer", course_id=CID, question_id="0-A-0", answer="표준화")
        assert r["correct"] is False and r["correct_answer"] == "정규화" and r["source"] == "1주차 p.1"
        r, _ = await call(s, "submit_answer", course_id=CID, question_id="0-A-1", answer=" 플랫튼 ")
        assert r["correct"] is True  # 함께 인정하는 표기
        _, err = await call(s, "submit_answer", course_id=CID, question_id="0-A-2", answer="x")
        assert "없는 문제" in err  # 탈락한 문제에는 답할 수 없다

        w, _ = await call(s, "get_weakness", course_id=CID)
        assert (w["tried"], w["correct"]) == (2, 1) and [g["concept"] for g in w["weak"]] == ["정규화"]
        assert w["weak"][0]["missed"][0]["mine"] == "표준화" and w["weak"][0]["page"] == 1

        wrong, _ = await call(s, "get_questions", course_id=CID, mode="wrong")
        assert [q["question_id"] for q in wrong] == ["0-A-0"]
        r, _ = await call(s, "mark_correct", course_id=CID, question_id="0-A-0", answer="표준화")
        assert r["correct"] is True
        w, _ = await call(s, "get_weakness", course_id=CID)
        assert w["weak"] == [] and w["correct"] == 2

        v, _ = await call(s, "get_verification", course_id=CID)
        assert v["concepts_with_source_confirmed"] == "1/2" and v["questions_with_source_confirmed"] == "3/4"
        assert v["questions_resolved_same_answer"] == "2/3" and v["questions_shown_to_user"] == 2
        assert v["exam_hit_rate"] is None

        for bad in ("zzzz", "../../etc", "bbbbbbbbbbbb"):
            _, err = await call(s, "get_concepts", course_id=bad)
            assert "없는 과목" in err
        _, err = await call(s, "get_questions", course_id=CID, mode="nope")
        assert "mode" in err
        _, err = await call(s, "analyze_materials", folder=str(data / "없는폴더"))
        assert "찾을 수 없습니다" in err

        r, _ = await call(s, "delete_course", course_id=CID)
        assert r == {"deleted": CID} and not (data / "courses" / CID).exists()
        courses, _ = await call(s, "list_courses")
        assert courses == []


def test_mcp_tools(tmp_path):
    make_course(tmp_path)
    asyncio.run(scenario(tmp_path))
