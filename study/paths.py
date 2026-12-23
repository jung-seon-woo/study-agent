"""데이터와 설정의 위치.

플러그인으로 설치하면 Claude Code가 이 코드를 다른 폴더로 복사해 실행한다. 그래서 데이터와 키를
코드 옆에 두면 웹 화면과 MCP 서버가 서로 다른 폴더를 보게 된다. 사용자 폴더 한 곳을 함께 쓴다.

- STUDY_HOME: 기본 ~/.study-agent
- STUDY_DATA: 기본 <STUDY_HOME>/data
- 키는 <STUDY_HOME>/.env, 코드 폴더의 .env, 옆 폴더 agent-service/.env 순서로 찾는다.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("STUDY_HOME") or Path.home() / ".study-agent")
DATA = Path(os.environ.get("STUDY_DATA") or HOME / "data")

for env_file in (HOME / ".env", ROOT / ".env", ROOT.parent / "agent-service" / ".env"):
    load_dotenv(env_file)  # 먼저 읽은 값이 우선한다
