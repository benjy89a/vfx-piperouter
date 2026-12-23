"""1단계 classify: Decisions API가 다섯 범주 중 하나를 고른다."""
from .client import get_client
from .config import ACTIVE_ROUTER, DECISION_MODEL, MIXED_QUESTION, ROUTERS


def _question(name: str, spec: dict) -> dict:
    return {"type": "choice", "name": name, "instructions": spec["guide"],
            "choices": [{"value": k, "description": v} for k, v in spec["choices"].items()]}


def classify(text: str, version: str = ACTIVE_ROUTER) -> dict:
    spec = ROUTERS[version]
    questions = [_question("route", spec)]
    if spec.get("ask_mixed"):
        questions.append(_question("mixed", MIXED_QUESTION))
    r = get_client().decisions.create(model=DECISION_MODEL, input=text, questions=questions)
    answers = {a.name: a for a in r.answers if a.type == "choice"}   # 고르기를 거절한 답은 빠진다

    a = answers.get("route")
    if a is None:
        return {"route": "OTHER", "confidence": 0.0, "probs": {}, "mixed": 0.0}
    mixed = answers.get("mixed")
    return {"route": a.choice, "confidence": a.confidence,
            "probs": {p.value: p.probability for p in a.probabilities},
            "mixed": next(p.probability for p in mixed.probabilities if p.value == "MIXED") if mixed else 0.0}
