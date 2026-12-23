"""분석이 끝난 과목을 HTML 파일 하나로 내보낸다.

서버, 파이썬, 인터넷, AI 키 없이 더블클릭으로 열린다. 화면은 static/index.html을 그대로 쓰고,
서버에 묻던 것은 파일 안에 넣은 자료로 답한다(static/index.html의 offline 함수). 풀이 기록은 그 브라우저에 남는다.
"""
import json
from datetime import datetime
from pathlib import Path

from . import service

PAGE = Path(__file__).parent / "static" / "index.html"


def slim(cid: str) -> dict:
    """화면에 필요한 것만 남긴다. 기출 원문(채점 내역, 출제 경향)과 풀이 기록은 넣지 않는다."""
    c = service.get_course(cid)
    out = {k: c.get(k) for k in ("id", "name", "created", "status", "has_exam", "meta", "llm", "compare", "style")}
    ev, exam = c.get("eval"), c.get("exam")
    out["eval"] = ev and {v: {"held": {k: x for k, x in ev[v]["held"].items() if k != "rows"}} for v in "AB"}
    out["exam"] = exam and {k: exam[k] for k in ("blanks", "held", "seen")}
    out["lectures"] = [{"id": lec["id"], "pages": lec["pages"], "shown": lec["shown"], "analysis": lec["analysis"],
                        lec["shown"]: lec[lec["shown"]]} for lec in c["lectures"]]
    return out


def build(cids: list[str] | None = None) -> str:
    done = [c["id"] for c in service.list_courses() if c["status"] == "done"]
    courses = [slim(cid) for cid in done if not cids or cid in cids]
    if not courses:
        raise service.StudyError("내보낼 과목이 없습니다. 분석이 끝난 과목이 있어야 합니다.")
    data = json.dumps({"made": datetime.now().strftime("%Y-%m-%d %H:%M"), "courses": courses}, ensure_ascii=False)
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    page = PAGE.read_text("utf-8")
    return page.replace("<script>", f"<script>window.OFFLINE = {data};</script>\n<script>", 1)
