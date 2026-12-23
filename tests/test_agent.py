"""API를 부르지 않는 테스트. 모델 응답은 가짜로 바꾼다."""
from types import SimpleNamespace as NS

import pytest

from piperouter import agent, handlers
from piperouter import router
from piperouter.config import MIXED_THRESHOLD, ROUTERS, SIGNALS
from piperouter.gate import gate, needs_info
from piperouter.handlers import HANDLERS, manual_items, ungrounded

WIKI = {"answer": "1001 프레임에서 시작합니다.", "example": None, "not_covered": None, "evidence": ["P-6"]}


def fake(monkeypatch, route="PIPELINE_GUIDE", conf=0.9, results=(WIKI,), conflict=lambda r: 0.0):
    calls, seen = iter(results), []
    monkeypatch.setattr(agent, "classify", lambda t, v: {"route": route, "confidence": conf, "probs": {route: conf}, "mixed": 0.0, "urgent": 0.0, "unclear": 0.0, "damage": 0.0})
    monkeypatch.setattr(agent, "handle", lambda r, t, problem=None: seen.append(problem) or next(calls))
    monkeypatch.setattr(agent, "contradiction", lambda r, *a: conflict(r))
    return seen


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
    assert gate("ASSET_DATA", 0.9, "x", mixed=MIXED_THRESHOLD)[0] == "ESCALATE"
    assert gate("ASSET_DATA", 0.9, "x", mixed=MIXED_THRESHOLD - 0.01)[0] == "HANDLE"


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


def test_contradiction_retries_with_reason(monkeypatch):
    bad = {**WIKI, "answer": "같은 버전에 덮어써도 됩니다."}
    conflict = lambda r: 0.99 if "덮어써도" in r["answer"] else 0.0
    seen = fake(monkeypatch, results=(bad, WIKI), conflict=conflict)
    assert agent.run("덮어써도 되나요?")["action"] == "HANDLE"
    assert seen[0] is None and "어긋나는" in seen[1]          # 두 번째 요청에는 걸린 이유가 들어간다
    fake(monkeypatch, results=(bad, bad), conflict=conflict)
    r = agent.run("덮어써도 되나요?")
    assert r["action"] == "ESCALATE" and r["result"] is None


def test_contradiction_failure_escalates(monkeypatch):
    fake(monkeypatch, conflict=lambda r: (_ for _ in ()).throw(TimeoutError()))
    assert agent.run("덮어써도 되나요?")["action"] == "ESCALATE"     # 검사하지 못한 답은 내보내지 않는다


def test_manual_quote_is_not_rechecked(monkeypatch):
    monkeypatch.setattr(handlers, "get_client", lambda: pytest.fail("매뉴얼 인용은 API로 묻지 않는다"))
    assert handlers.contradiction({"answer": "`ABC_0010_anim_main_v001.ma`", "evidence": ["P-1"]}, "PIPELINE_GUIDE", "") == 0.0


def test_urgent_and_unclear_signals():
    assert gate("RENDER_FARM", 0.9, "30분 뒤 리뷰예요", urgent=0.9)[0] == "ESCALATE"
    assert gate("PIPELINE_GUIDE", 0.9, "긴급 샷은 이름이 다른가요?", urgent=0.1)[0] == "HANDLE"
    assert gate("PIPELINE_GUIDE", 0.9, "긴급이에요", urgent=None)[0] == "ESCALATE"     # 답을 못 받으면 정규식
    assert gate("OTHER", 0.95, "어제부터 이상해요", urgent=0.0, unclear=0.8)[0] == "NEED_INFO"
    assert gate("OTHER", 0.95, "급해요", urgent=0.9, unclear=0.8)[0] == "ESCALATE"     # 급하면 되묻지 않고 넘긴다


def test_damage_escalates_before_other_checks():
    action, reason = gate("PIPELINE_GUIDE", 0.99, "퍼블리시된 파일을 실수로 지웠어요", urgent=0.0, damage=0.9)
    assert action == "ESCALATE" and "덮어써진 사고" in reason
    assert gate("OTHER", 0.9, "파일이 다 없어졌어요", urgent=0.0, unclear=0.9, damage=0.9)[0] == "ESCALATE"
    assert gate("PIPELINE_GUIDE", 0.99, "덮어써도 되나요?", urgent=0.0, damage=0.1)[0] == "HANDLE"


def test_damage_asks_for_the_file(monkeypatch):
    monkeypatch.setattr(agent, "classify", lambda t, v: {"route": "ASSET_DATA", "confidence": 0.5, "probs": {}, "mixed": 0.0,
                                                         "urgent": 0.0, "unclear": 0.0, "damage": 0.9})
    r = agent.run("퍼블리시된 파일을 실수로 지웠어요")
    assert r["action"] == "ESCALATE" and "어떤 파일" in r["message"]


def wiki(answer, evidence="P-1", text=""):
    return ungrounded({**WIKI, "answer": answer, "evidence": [evidence]}, "PIPELINE_GUIDE", text)


@pytest.mark.parametrize("answer, text", [
    ("작업 파일은 `/work/light/`에 저장합니다.", ""),
    ("작업 파일은 /work/light/에 저장합니다.", ""),
    ("작업 파일은 /work/<부서>/ 아래에 둡니다.", ""),
    ("KTX_0230_anim_main_v003.ma", "샷은 KTX_0230이고 버전은 3이에요"),
    ("KTX_0230_anim_main_v004.ma", "v003을 고쳤어요. 샷은 KTX_0230입니다"),
    ("버전은 3자리 숫자로 씁니다.", ""),
    ("앞뒤로 핸들 8프레임을 둡니다. (P-6)", ""),
])
def test_grounded_values(answer, text):
    assert not wiki(answer, text=text)


@pytest.mark.parametrize("answer", [
    "핸들은 앞뒤로 10프레임입니다.", "핸들은 앞뒤로 5프레임입니다.", "작업 파일은 /work/fx/에 둡니다.",
    "KTX_0230_anim_main_v003.ma", "KTX_0230 샷은 1001에서 시작합니다.", "EXR 32bit로 냅니다.", "P-99를 보세요.",
])
def test_invented_values(answer):
    assert wiki(answer)


def test_ungrounded_values():
    assert ungrounded({**WIKI, "evidence": ["P-99"]}, "PIPELINE_GUIDE", "") == ["P-99"]
    assert ungrounded({**WIKI, "evidence": []}, "PIPELINE_GUIDE", "")
    assert not ungrounded({**WIKI, "answer": "ABC_0010 샷이요"}, "PIPELINE_GUIDE", "ABC_0010 이름이 맞나요")


def test_signal_questions_offer_the_value_we_read():
    for spec in ROUTERS.values():
        bank = spec.get("signal_bank", SIGNALS)
        for s in spec.get("signals", []):
            question, value = bank[s][:2]
            assert value in question["choices"]


def test_questions_for_one_signal_use_the_highest(monkeypatch):
    """v9는 섞임과 급함을 질문 두 개씩으로 묻는다. 하나만 높아도 이관해야 한다."""
    high = {"route": "ASSET_DATA", "torn": "CROSS_FIELD", "soon": "SOON"}

    class Fake:
        class decisions:
            @staticmethod
            def create(questions, **_):
                answers = []
                for q in questions:
                    values = [c["value"] for c in q["choices"]]
                    top = high.get(q["name"], values[0])
                    probs = [NS(value=v, probability=0.9 if v == top else 0.01) for v in values]
                    if q["name"] == "urgent":          # v8 질문의 첫 선택지는 PRESSING이라 낮춰 둔다
                        probs = [NS(value=v, probability=0.02) for v in values]
                    answers.append(NS(type="choice", name=q["name"], choice=top, confidence=0.9, probabilities=probs))
                return NS(answers=answers)

    monkeypatch.setattr(router, "get_client", lambda: Fake)
    r = router.classify("x", "v9")
    assert (r["mixed"], r["urgent"]) == (0.9, 0.9) and r["unclear"] < 0.1


def test_every_route_has_manual():
    for route in HANDLERS:
        assert len(manual_items(route)) >= 5
