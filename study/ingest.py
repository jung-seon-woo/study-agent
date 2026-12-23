"""강의자료 PDF와 시험지 PDF를 읽어 구조화한다."""
import hashlib
import re
from pathlib import Path

from pypdf import PdfReader

BLANK = re.compile(r"_{2,}((?:[^_]|_(?!_))+?)_{2,}|(?<=\s)_([^_]+?)_{2,}")
BLOCK = re.compile(r"(?m)^(\d+(?:-\d+)?)\.\s")


def _clean(text: str) -> str:
    text = text.replace("\t", " ")
    text = re.sub(r"[ \u00a0]+", " ", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def norm(s: str) -> str:
    """비교용: 소문자, 공백과 문장부호 제거."""
    return re.sub(r"[\s_\-–—·•()\[\]{}'\"“”‘’`.,:;/*]+", "", str(s).lower().replace("×", "x"))


def _shape_text(shapes) -> list[str]:
    out = []
    for s in shapes:
        if s.shape_type == 6:  # 그룹
            out += _shape_text(s.shapes)
        elif getattr(s, "has_table", False) and s.has_table:
            out += [" | ".join(c.text for c in row.cells) for row in s.table.rows]
        elif s.has_text_frame:
            out.append(s.text_frame.text)
    return out


def read_pages(path: Path) -> list[str]:
    """PDF는 쪽 단위, PPTX는 슬라이드 단위 텍스트."""
    if path.suffix.lower() == ".pptx":
        from pptx import Presentation
        return [_clean("\n".join(_shape_text(slide.shapes))) for slide in Presentation(str(path)).slides]
    return [_clean(p.extract_text() or "") for p in PdfReader(str(path)).pages]


def load_lectures(folder: Path, exam: Path | None = None) -> tuple[list[dict], list[str]]:
    """강의 목록과 건너뛴 파일 설명을 돌려준다. 다른 파일과 대부분 겹치는 파일은 뺀다."""
    skip = exam.resolve() if exam else None
    files = [p for p in sorted(folder.iterdir())
             if p.suffix.lower() in (".pdf", ".pptx") and p.resolve() != skip]
    loaded = [(p, read_pages(p)) for p in files]
    loaded.sort(key=lambda x: -len(x[1]))
    seen, lectures, skipped = set(), [], []
    for path, pages in loaded:
        lines = {hashlib.md5(norm(line).encode()).hexdigest()
                 for t in pages for line in t.splitlines() if len(norm(line)) > 15}
        dup = len(lines & seen)
        if lines and dup / len(lines) >= 0.7:
            skipped.append(f"{path.name}: 내용의 {dup * 100 // len(lines)}%가 더 큰 파일과 같아 제외")
            continue
        seen |= lines
        lectures.append({"id": path.stem, "file": path.name,
                         "pages": [{"n": i + 1, "text": t} for i, t in enumerate(pages)]})
    lectures.sort(key=lambda x: x["id"])
    return lectures, skipped


def load_exam(path: Path) -> dict:
    """시험지를 문항 블록과 빈칸으로 나눈다. 정답은 ___정답___ 형태로 본문에 있어야 한다."""
    text = "\n".join(read_pages(path))
    text = re.sub(r"※[^※]*※", "", text)
    marks = list(BLOCK.finditer(text))
    blocks, blanks = [], []
    for i, m in enumerate(marks):
        body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
        answers = [re.sub(r"\s+", " ", re.sub(r"(?<=[가-힣])\n(?=[가-힣])", "", a or b)).strip()
                   for a, b in BLANK.findall(body)]
        block = {"no": m.group(1), "index": i, "stem": BLANK.sub("____", body), "answers": answers}
        blocks.append(block)
        for k, ans in enumerate(answers):
            count = iter(range(len(answers)))
            marked = BLANK.sub(lambda _: "【?】" if next(count) == k else "____", body)
            blanks.append({"id": f"b{len(blanks) + 1}", "block": i, "no": m.group(1),
                           "stem": marked, "answer": ans})
    return {"file": path.name, "blocks": blocks, "blanks": blanks}
