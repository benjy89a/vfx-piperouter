"""1단계 classify: Decisions API가 다섯 범주 중 하나를 고른다."""
from .client import get_client
from .config import ACTIVE_ROUTER, DECISION_MODEL, ROUTERS, SIGNALS


def _question(name: str, spec: dict) -> dict:
    return {"type": "choice", "name": name, "instructions": spec["guide"],
            "choices": [{"value": k, "description": v} for k, v in spec["choices"].items()]}


def classify(text: str, version: str = ACTIVE_ROUTER) -> dict:
    spec = ROUTERS[version]
    asked, bank = spec.get("signals", []), spec.get("signal_bank", SIGNALS)
    questions = [_question("route", spec)] + [_question(s, bank[s][0]) for s in asked]
    r = get_client().decisions.create(model=DECISION_MODEL, input=text, questions=questions)
    answers = {a.name: a for a in r.answers if a.type == "choice"}   # 고르기를 거절한 답은 빠진다

    signals = {"mixed": 0.0, "urgent": None, "unclear": 0.0, "damage": 0.0}         # urgent가 None이면 gate가 정규식으로 본다
    for s in asked:
        if s in answers:
            _, value, *target = bank[s]
            name = target[0] if target else s
            p = next(p.probability for p in answers[s].probabilities if p.value == value)
            signals[name] = max(signals[name] or 0.0, p)

    a = answers.get("route")
    if a is None:
        return {"route": "OTHER", "confidence": 0.0, "probs": {}, **signals}
    return {"route": a.choice, "confidence": a.confidence,
            "probs": {p.value: p.probability for p in a.probabilities}, **signals}
