"""웹 데모 서버. 로컬: uvicorn app:app --reload / Vercel: 이 파일의 app을 그대로 쓴다."""
import time
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from piperouter.agent import run
from piperouter.config import MAX_CHARS, ROUTE_NAMES, THRESHOLD

app = FastAPI(title="VFX PipeRouter")
INDEX = Path(__file__).parent / "web" / "index.html"

# 공개 데모의 비용 보호. 서버 인스턴스마다 따로 세므로 완전한 차단은 아니다. OpenAI 사용 한도를 함께 건다.
LIMITS = [(60, 10), (86400, 100)]     # (초, IP당 최대 호출 수)
_hits: dict[str, deque] = defaultdict(deque)
_lock = Lock()


def check_rate(ip: str):
    now = time.time()
    with _lock:
        if len(_hits) > 5000:         # 오래된 기록이 쌓이지 않게 비운다
            for k in [k for k, q in _hits.items() if now - q[-1] > 86400]:
                del _hits[k]
        q = _hits[ip]
        while q and now - q[0] > 86400:
            q.popleft()
        for seconds, limit in LIMITS:
            if sum(now - t < seconds for t in q) >= limit:
                wait = "1분 뒤" if seconds == 60 else "내일"
                raise HTTPException(429, f"데모 사용 횟수를 넘었습니다. {wait} 다시 시도해 주세요.")
        q.append(now)


class Inquiry(BaseModel):
    text: str = Field(max_length=MAX_CHARS)
    threshold: float = Field(THRESHOLD, ge=0, le=1)


@app.get("/")
def index():
    return FileResponse(INDEX)


@app.get("/api/config")
def config():
    return {"threshold": THRESHOLD, "max_chars": MAX_CHARS, "routes": ROUTE_NAMES}


@app.post("/api/route")
def route(q: Inquiry, request: Request):
    # x-real-ip는 Vercel이 직접 채우는 값이다
    check_rate(request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown"))
    return run(q.text, q.threshold)
