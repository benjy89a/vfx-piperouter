"""OpenAI 연결. 키는 로컬에서는 .env, 배포 환경에서는 환경 변수에서 읽는다."""
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).parent.parent / ".env")


@lru_cache
def get_client() -> OpenAI:
    # 처음 호출할 때 만들어야 키가 없어도 화면이 열리고, 문의는 ESCALATE로 처리된다
    return OpenAI(timeout=20, max_retries=1)
