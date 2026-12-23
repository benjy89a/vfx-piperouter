"""classify → gate → (HANDLE일 때만) handler → 근거 검사를 잇는다."""
import logging
import time

from .config import ACTIVE_ROUTER, ROUTE_NAMES, THRESHOLD
from .gate import gate, needs_info
from .handlers import handle, manual_items, ungrounded
from .router import classify

log = logging.getLogger("piperouter")

MESSAGES = {
    "NEED_INFO": "어떤 문제인지 조금 더 알려 주세요. 사용한 툴 이름, 증상, 에러 메시지를 적어 주시면 분류할 수 있습니다.",
    "ESCALATE": "담당 TD에게 넘겨야 하는 문의입니다. 확인을 위해 샷 코드와 에러 로그를 함께 첨부해 주세요.",
    "OUT_OF_SCOPE": "파이프라인 업무 범위 밖의 문의입니다. PC·네트워크 문제는 IT 인프라팀에, 휴가·복지·비품 문의는 총무팀에 문의해 주세요.",
}


def run(text: str, threshold: float = THRESHOLD, version: str = ACTIVE_ROUTER) -> dict:
    start = time.perf_counter()
    text = text.strip()
    out = {"route": None, "route_name": None, "confidence": None, "probs": {}, "mixed": None, "threshold": threshold,
           "action": None, "reason": "", "message": None, "result": None, "evidence": {}, "error": None}

    def finish(action, reason, error=None):
        out.update(action=action, reason=reason, message=MESSAGES.get(action), error=error,
                   elapsed=round(time.perf_counter() - start, 2))
        return out

    if needs_info(text):
        return finish("NEED_INFO", "내용이 너무 짧거나 증상이 없어 분류하지 않음")

    try:
        out.update(classify(text, version))
    except Exception as e:
        log.exception("classify 실패")
        return finish("ESCALATE", "자동 분류에 실패해 TD에게 넘김", f"분류 오류 ({type(e).__name__})")
    out["route_name"] = ROUTE_NAMES[out["route"]]

    action, reason = gate(out["route"], out["confidence"], text, threshold, out["mixed"])
    if action != "HANDLE":
        return finish(action, reason)

    try:
        for _ in range(2):            # 근거에 없는 값이 나오면 한 번만 다시 만든다
            result = handle(out["route"], text)
            bad = ungrounded(result, out["route"], text)
            if not bad:
                items = manual_items(out["route"])
                out.update(result=result, evidence={i: items[i] for i in result["evidence"]})
                return finish("HANDLE", reason)
    except Exception as e:
        log.exception("handler 실패")
        return finish("ESCALATE", "결과를 만들지 못해 TD에게 넘김", f"처리 오류 ({type(e).__name__})")
    return finish("ESCALATE", f"매뉴얼에 없는 내용이 섞여 TD에게 넘김: {', '.join(bad)}")
