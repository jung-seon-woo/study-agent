"""웹 화면과 API. 규칙은 service.py에 있고 여기서는 HTTP로 옮기기만 한다.

실행: uv run study-web  (또는 start.bat)
혼자 쓰는 로컬 도구다. 로그인이 없으므로 인터넷에 공개하면 안 된다.
"""
import re
import shutil
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from . import export, generate, service

STATIC = Path(__file__).resolve().parent / "static"
MAX_FILE = 60 * 1024 * 1024
PORT = 8010

app = FastAPI(title="강의자료 학습 에이전트")


@app.exception_handler(service.StudyError)
def study_error(request: Request, e: service.StudyError) -> JSONResponse:
    code = 404 if isinstance(e, service.NotFound) else 409 if isinstance(e, service.Busy) else 400
    return JSONResponse({"detail": str(e)}, status_code=code)


def safe_name(name: str | None, fallback: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name or "").name).strip(" .")
    return name or fallback


async def store(upload: UploadFile, folder: Path, fallback: str) -> Path:
    name = safe_name(upload.filename, fallback)
    if Path(name).suffix.lower() not in service.SUFFIXES:
        raise HTTPException(400, f"PDF와 PPTX만 올릴 수 있습니다: {name}")
    body = await upload.read()
    if len(body) > MAX_FILE:
        raise HTTPException(400, f"파일이 너무 큽니다(60MB 초과): {name}")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(body)
    return path


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC / "index.html").read_text("utf-8")


@app.get("/api/courses")
def list_courses() -> list[dict]:
    return service.list_courses()


@app.post("/api/courses")
async def create_course(lectures: list[UploadFile] = File(...), exam: UploadFile | None = File(None),
                        name: str = Form(""), fresh: bool = Form(True), style: str = Form("")) -> dict:
    course = service.new_course(name, bool(exam))
    base = service.COURSES / course["id"]
    try:
        for i, f in enumerate(lectures):
            await store(f, base / "lectures", f"lecture{i}.pdf")
        exam_path = await store(exam, base / "exam", "exam.pdf") if exam else None
        if exam_path and exam_path.suffix.lower() != ".pdf":
            raise HTTPException(400, "시험지는 PDF만 됩니다.")
    except HTTPException:
        shutil.rmtree(base, ignore_errors=True)  # 거절한 업로드의 빈 폴더를 남기지 않는다
        raise
    return {"id": service.start(course, exam_path, fresh, style=style)}


@app.get("/api/courses/{cid}")
def get_course(cid: str) -> dict:
    return service.get_course(cid)


@app.get("/api/export")
def export_page() -> Response:
    """모든 과목을 담은 HTML 파일 하나. 서버 없이 열린다."""
    return Response(export.build(), media_type="text/html; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="study-agent.html"'})


@app.get("/api/presets")
def presets() -> dict:
    return generate.STYLE_PRESETS


@app.post("/api/courses/{cid}/restyle")
def restyle(cid: str, body: dict = Body(...)) -> dict:
    return {"id": service.restyle(cid, body.get("style", ""))}


@app.post("/api/courses/{cid}/choices")
def make_choices(cid: str) -> dict:
    return {"id": service.make_choices(cid)}


@app.patch("/api/courses/{cid}")
def rename_course(cid: str, body: dict = Body(...)) -> dict:
    return {"name": service.rename_course(cid, body.get("name", ""))}


@app.delete("/api/courses/{cid}/attempts")
def reset_attempts(cid: str) -> dict:
    return {"removed": service.reset_attempts(cid)}


@app.delete("/api/courses/{cid}")
def delete_course(cid: str) -> dict:
    service.delete_course(cid)
    return {"deleted": cid}


@app.get("/api/courses/{cid}/report")
def get_report(cid: str) -> FileResponse:
    path = service.course_dir(cid) / "report.html"
    if not path.exists():
        raise HTTPException(404, "기출을 함께 올린 과목만 상세 검증 보고서가 있습니다.")
    return FileResponse(path, media_type="text/html")


class Attempt(BaseModel):
    qid: str
    answer: str = ""
    override: bool = False


@app.post("/api/courses/{cid}/attempts")
def add_attempt(cid: str, body: Attempt) -> dict:
    return service.submit(cid, body.qid, body.answer, body.override)


@app.get("/api/courses/{cid}/weakness")
def get_weakness(cid: str) -> dict:
    return service.weakness(cid)


@app.post("/api/courses/{cid}/diagnose")
def diagnose(cid: str) -> dict:
    return service.diagnose(cid)


def main() -> None:
    """서버를 띄우고 브라우저를 연다. --no-browser 를 주면 열지 않는다."""
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{PORT}"]).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT)
