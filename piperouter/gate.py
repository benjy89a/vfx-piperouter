"""2단계 gate: 분류 결과를 처리할지, 넘길지, 끝낼지 정한다. 모델을 부르지 않는 순수 규칙이다."""
import re

from .config import DAMAGE_THRESHOLD, EMPTY_PATTERN, ESCALATE_PATTERNS, MIXED_THRESHOLD, THRESHOLD, UNCLEAR_THRESHOLD, URGENT_THRESHOLD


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


def gate(route: str, confidence: float, text: str, threshold: float = THRESHOLD, mixed: float = 0.0,
         urgent: float | None = None, unclear: float = 0.0, damage: float = 0.0) -> tuple[str, str]:
    """(action, reason). 순서가 곧 정책이다: 긴급·반복 → 데이터 손실 → 내용 부족 → 확신도 → 섞인 문의 → 범위 밖 → 처리."""
    if urgent is None:                # 물어보지 않았거나 답을 받지 못했다
        if reason := forced_reason(text):
            return "ESCALATE", reason
    elif urgent >= URGENT_THRESHOLD:
        return "ESCALATE", f"급하거나 반복된 문의일 확률 {urgent:.2f}"
    if damage >= DAMAGE_THRESHOLD:
        return "ESCALATE", f"파일이 지워지거나 덮어써진 사고일 확률 {damage:.2f}"
    if unclear >= UNCLEAR_THRESHOLD:
        return "NEED_INFO", f"무엇에 관한 문의인지 드러나지 않을 확률 {unclear:.2f}"
    if confidence < threshold:
        return "ESCALATE", f"확신도 {confidence:.2f}로 기준 {threshold:.2f} 미만"
    if mixed >= MIXED_THRESHOLD:
        return "ESCALATE", f"서로 다른 문제가 섞였을 확률 {mixed:.2f}"
    if route == "OTHER":
        return "OUT_OF_SCOPE", f"확신도 {confidence:.2f}로 파이프라인 업무 범위 밖"
    return "HANDLE", f"확신도 {confidence:.2f}로 기준 {threshold:.2f} 이상"
