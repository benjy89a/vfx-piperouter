"""실제 API로 뜻 검사를 확인한다. 기본 pytest에서는 건너뛴다.

    RUN_LIVE=1 pytest tests/test_live.py        (PowerShell: $env:RUN_LIVE = "1"; pytest tests/test_live.py)
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from piperouter.config import CONTRADICTION_THRESHOLD
from piperouter.handlers import contradiction, ungrounded

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="RUN_LIVE=1일 때만 API를 부른다")
CASES = json.loads((Path(__file__).parent.parent / "data" / "grounding_check.json").read_text(encoding="utf-8"))


def test_grounding_check():
    """정상 답변은 통과하고, 매뉴얼과 반대로 안내한 답변은 걸려야 한다."""
    with ThreadPoolExecutor(8) as ex:
        scores = list(ex.map(lambda c: contradiction(c["result"], c["route"], c["text"]), CASES))
    wrong = {c["id"]: round(s, 2) for c, s in zip(CASES, scores)
             if (s >= CONTRADICTION_THRESHOLD or bool(ungrounded(c["result"], c["route"], c["text"]))) != c["conflict"]}
    assert not wrong
