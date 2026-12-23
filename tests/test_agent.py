"""API를 부르지 않는 테스트. 모델 응답은 가짜로 바꾼다."""
import pytest

from piperouter import agent
from piperouter.gate import gate, needs_info
from piperouter.handlers import HANDLERS, manual_items, ungrounded

WIKI = {"answer": "1001 프레임에서 시작합니다.", "example": None, "not_covered": None, "evidence": ["P-6"]}


def fake(monkeypatch, route="PIPELINE_GUIDE", conf=0.9, results=(WIKI,)):
    calls = iter(results)
    monkeypatch.setattr(agent, "classify", lambda t, v: {"route": route, "confidence": conf, "probs": {route: conf}, "mixed": 0.0})
    monkeypatch.setattr(agent, "handle", lambda r, t: next(calls))


@pytest.mark.parametrize("text", ["", "ㅇㅇ", "ㅋㅋㅋㅋ", "네", "도와주세요", "도와주세요!!", "..."])
def test_needs_info(text):
    assert agent.run(text)["action"] == "NEED_INFO"


def test_short_but_meaningful():
    assert not needs_info("마야 퍼블리시 툴 에러남")
    assert not needs_info("도와주세요 마야가 안 켜져요")


@pytest.mark.parametrize("text", ["오늘 납품 당일인데요", "마감 1시간 전이에요", "마감 30분 전", "세 번째 문의입니다", "3번째 문의", "지난번에도 물어봤는데"])
def test_forced_escalation(text):
    assert gate("RENDER_FARM", 0.99, text)[0] == "ESCALATE"


def test_plain_deadline_is_not_forced():
    assert gate("PIPELINE_GUIDE", 0.99, "납품 파일 이름은 어떻게 지어요?")[0] == "HANDLE"


def test_gate_order():
    assert gate("OTHER", 0.3, "글쎄요")[0] == "ESCALATE"       # 확신도 검사가 OTHER보다 먼저
    assert gate("OTHER", 0.9, "연차 문의")[0] == "OUT_OF_SCOPE"
    assert gate("ASSET_DATA", 0.5, "x", 0.5)[0] == "HANDLE"    # 기준과 같으면 처리


def test_mixed_escalates():
    assert gate("ASSET_DATA", 0.9, "x", mixed=0.8)[0] == "ESCALATE"
    assert gate("ASSET_DATA", 0.9, "x", mixed=0.2)[0] == "HANDLE"


def test_handle(monkeypatch):
    fake(monkeypatch)
    r = agent.run("샷 시작 프레임이 몇 번이에요?")
    assert r["action"] == "HANDLE" and "1001" in r["evidence"]["P-6"]


def test_no_handler_when_escalated(monkeypatch):
    fake(monkeypatch, conf=0.2, results=())                    # handler를 부르면 StopIteration
    r = agent.run("렌더랑 어셋이 다 이상해요")
    assert r["action"] == "ESCALATE" and r["error"] is None


def test_classify_failure(monkeypatch):
    monkeypatch.setattr(agent, "classify", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    r = agent.run("렌더가 안 돼요")
    assert r["action"] == "ESCALATE" and "TimeoutError" in r["error"]


def test_ungrounded_retries_then_escalates(monkeypatch):
    bad = {**WIKI, "answer": "/show/secret/path 에 저장하세요."}
    fake(monkeypatch, results=(bad, WIKI))
    assert agent.run("시작 프레임이 몇 번이죠?")["action"] == "HANDLE"
    fake(monkeypatch, results=(bad, bad))
    assert agent.run("시작 프레임이 몇 번이죠?")["action"] == "ESCALATE"


def test_ungrounded_values():
    assert ungrounded({**WIKI, "evidence": ["P-99"]}, "PIPELINE_GUIDE", "") == ["P-99"]
    assert ungrounded({**WIKI, "evidence": []}, "PIPELINE_GUIDE", "")
    assert not ungrounded({**WIKI, "answer": "ABC_0010 샷이요"}, "PIPELINE_GUIDE", "ABC_0010 이름이 맞나요")


def test_every_route_has_manual():
    for route in HANDLERS:
        assert len(manual_items(route)) >= 5
