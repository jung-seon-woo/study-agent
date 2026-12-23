"""다른 컴퓨터로 옮길 수 있는 폴더 하나를 만든다.

    uv run python make_portable.py [만들 폴더]      (기본: 바탕화면\\study-agent-portable)

그 폴더에는 Python 자체, 필요한 부품, 프로그램, 분석해 둔 과목, LLM 키가 모두 들어간다.
옮겨 간 컴퓨터(Windows 64비트)에는 아무것도 설치하지 않아도 되고, "시작.bat"을 더블클릭하면 열린다.
코드를 고친 뒤에는 이 스크립트를 다시 실행해 새로 만든다.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from study import paths  # noqa: E402

CODE = ["study", "skills", ".claude-plugin", ".mcp.json", "pyproject.toml", "README.md"]
KEYS = ("GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_RPM", "OPENROUTER_API_KEY", "OPENROUTER_MODEL")

START = """@echo off
chcp 65001 >nul
title 강의자료 학습 에이전트
cd /d "%~dp0"
set "STUDY_HOME=%~dp0userdata"
set PYTHONUTF8=1
set PYTHONNOUSERSITE=1
set PYTHONPATH=
if not exist "%~dp0python\\python.exe" (
  echo [오류] python 폴더가 없습니다. 압축을 전부 풀었는지, 폴더를 통째로 복사했는지 확인하세요.
  pause
  exit /b 1
)
echo.
echo  강의자료 학습 에이전트를 시작합니다.
echo  브라우저가 자동으로 열립니다. 안 열리면 주소창에 http://127.0.0.1:8010 을 입력하세요.
echo  끝낼 때는 이 검은 창을 닫으세요.
echo.
"%~dp0python\\python.exe" -c "from study.web import main; main()" %*
echo.
echo  프로그램이 멈췄습니다. 위에 오류가 보이면 그 내용을 확인하세요.
echo  "10048" 또는 "address already in use"가 보이면 이미 실행 중인 창이 있는 것입니다.
pause
"""

GUIDE = """강의자료 학습 에이전트 - 옮겨 쓰는 폴더

[실행]
  1. 이 폴더를 통째로 복사합니다(압축 파일이면 먼저 전부 풉니다).
  2. "시작.bat"을 더블클릭합니다. 브라우저가 열립니다.
  3. 끝낼 때는 검은 창을 닫습니다.

  아무것도 설치하지 않아도 됩니다. Windows 64비트에서 동작합니다.
  "Windows의 PC 보호" 창이 뜨면 "추가 정보" - "실행"을 누릅니다.

[인터넷]
  - 이미 분석해 둔 과목을 보고 문제를 푸는 것은 인터넷 없이 됩니다.
  - 새 자료 분석과 "AI 학습 조언"은 인터넷이 필요합니다(Gemini 호출).
  - 같은 자료를 다시 올릴 때 "저장된 AI 응답 재사용"을 체크하면 인터넷 없이 몇 초 만에 끝납니다.

[이 폴더에 든 것]
  시작.bat    실행 파일
  python\\     Python과 필요한 부품(건드리지 않습니다)
  study\\      프로그램
  userdata\\   내 과목, 풀이 기록, AI 응답 저장본, 그리고 LLM 키(.env)

[주의]
  - userdata\\.env 에 AI 서비스 키가 들어 있습니다. 이 폴더를 남에게 주거나 공용 컴퓨터에
    남겨 두지 마세요. 남에게 줄 때는 userdata\\.env 를 지우고 줍니다(받은 사람이 자기 키를 넣습니다).
  - 공용 컴퓨터에서 썼으면 끝난 뒤 폴더를 지웁니다.
  - 이 폴더에서 푼 기록은 이 폴더의 userdata 에만 남습니다. 원래 컴퓨터의 기록과 합쳐지지 않습니다.
"""


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "Desktop" / "study-agent-portable").resolve()
    if out.exists():
        if not (out / "study").is_dir() or not (out / "python").is_dir():
            sys.exit(f"이미 있는 폴더인데 이 스크립트가 만든 것이 아닙니다: {out}")
        keep = out / "userdata"
        for item in out.iterdir():  # 다시 만들 때 그 폴더에서 쌓은 과목과 풀이 기록은 지우지 않는다
            if item != keep:
                shutil.rmtree(item) if item.is_dir() else item.unlink()
    out.mkdir(parents=True, exist_ok=True)

    print("1/4 Python을 넣는 중")
    with tempfile.TemporaryDirectory() as tmp:
        run("uv", "python", "install", "3.13", "--install-dir", tmp, "--no-bin", "--no-registry")
        found = [p for p in Path(tmp).iterdir() if p.is_dir() and (p / "python.exe").is_file()]
        if not found:
            sys.exit("내려받은 Python을 찾지 못했습니다.")
        shutil.copytree(found[0], out / "python", symlinks=False)
        req = Path(tmp) / "requirements.txt"
        print("2/4 필요한 부품을 넣는 중")
        run("uv", "export", "--project", str(ROOT), "--no-dev", "--no-emit-project", "--no-hashes",
            "--format", "requirements-txt", "-o", str(req), "--quiet")
        run("uv", "pip", "install", "--python", str(out / "python" / "python.exe"), "--break-system-packages",
            "--link-mode", "copy", "--quiet", "-r", str(req))

    print("3/4 프로그램을 넣는 중")
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    for name in CODE:
        src = ROOT / name
        shutil.copytree(src, out / name, ignore=skip) if src.is_dir() else shutil.copy2(src, out / name)
    (out / "시작.bat").write_text(START, encoding="utf-8", newline="\r\n")
    (out / "읽어보세요.txt").write_text(GUIDE, encoding="utf-8-sig", newline="\r\n")

    print("4/4 내 과목과 설정을 넣는 중")
    user = out / "userdata"
    if user.exists():
        print("    이미 있는 userdata는 그대로 둡니다.")
    else:
        user.mkdir()
        if paths.DATA.is_dir():
            shutil.copytree(paths.DATA, user / "data", ignore=shutil.ignore_patterns("attempts.jsonl"))
        lines = []
        for env_file in (paths.HOME / ".env", ROOT / ".env", ROOT.parent / "agent-service" / ".env"):
            if env_file.is_file():
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    key = line.split("=", 1)[0].strip()
                    if key in KEYS and not any(x.startswith(key + "=") for x in lines):
                        lines.append(line.strip())
        (user / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"    설정 {len(lines)}줄을 넣었습니다(값은 표시하지 않습니다).")

    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"\n완성: {out}  ({size:.0f} MB)\n다른 컴퓨터에 폴더째 복사한 뒤 '시작.bat'을 더블클릭하세요.")


if __name__ == "__main__":
    main()
