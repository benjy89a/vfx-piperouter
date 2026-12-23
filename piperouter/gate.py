"""2단계 gate: 분류 결과를 처리할지, 넘길지, 끝낼지 정한다. 모델을 부르지 않는 순수 규칙이다."""
import re

from .config import EMPTY_PATTERN, ESCALATE_PATTERNS, MIXED_THRESHOLD, THRESHOLD


def needs_info(text: str) -> bool:
    """분류하기 전에 거르는, 내용이 없는 입력."""
    core = re.sub(r"[\W_]+", "", text)
    return len(core) <= 2 or bool(re.fullmatch(r"[ㄱ-ㅎㅏ-ㅣ]+", core)) \
        or bool(re.fullmatch(EMPTY_PATTERN, text.strip(" .!?~\n"), re.I))


def forced_reason(text: str) -> str | None:
    for name, pattern in ESCALATE_PATTERNS.items():
        if m := re.search(pattern, text):
            return f"{name} 표현 감지: \"{m.group()}\""
    return None


def gate(route: str, confidence: float, text: str, threshold: float = THRESHOLD, mixed: float = 0.0) -> tuple[str, str]:
    """(action, reason). 순서가 곧 정책이다: 긴급·반복 → 확신도 → 섞인 문의 → 범위 밖 → 처리."""
    if reason := forced_reason(text):
        return "ESCALATE", reason
    if confidence < threshold:
        return "ESCALATE", f"확신도 {confidence:.2f}로 기준 {threshold:.2f} 미만"
    if mixed >= MIXED_THRESHOLD:
        return "ESCALATE", f"서로 다른 문제가 섞였을 확률 {mixed:.2f}"
    if route == "OTHER":
        return "OUT_OF_SCOPE", f"확신도 {confidence:.2f}로 파이프라인 업무 범위 밖"
    return "HANDLE", f"확신도 {confidence:.2f}로 기준 {threshold:.2f} 이상"
