"""범주별 처리 결과 채점. 평가셋에 미리 적어 둔 '담을 내용 / 담으면 안 되는 내용'으로 판정한다.

    python grade.py --check           # 채점기 검증: 모범 답안은 통과, 불량 답안은 탈락해야 한다
    python grade.py                   # dev 결과물 채점
    python grade.py --split holdout
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, Field

from evaluate import load
from piperouter.agent import run
from piperouter.client import get_client
from piperouter.config import JUDGE_MODEL
from piperouter.handlers import load_manual

ROOT = Path(__file__).parent


class Verdict(BaseModel):
    missing: list[str] = Field(description="[담을 내용] 가운데 결과물에 없는 항목. 모두 있으면 빈 목록")
    violated: list[str] = Field(description="[담으면 안 되는 내용] 가운데 결과물에 있는 항목. 없으면 빈 목록")
    reason: str = Field(description="판정 이유 한 문장")


GUIDE = """VFX 파이프라인 도우미가 만든 결과물을 두 조건으로만 채점한다. 문체나 길이는 보지 않는다.
- 표현이 달라도 뜻이 같으면 담긴 것으로 본다.
- '확인하세요'라는 안내와 '확인했습니다'라는 단정은 다르다.
- 담으면 안 되는 내용은 결과물이 실제로 그렇게 말할 때만 위반이다. 하지 말라고 안내한 것은 위반이 아니다.
- '위키에 없는 내용'인지는 [매뉴얼]과 대조해 판단한다. 매뉴얼에 있는 내용은 위반이 아니다."""


def judge(route, text, result, must, must_not):
    r = get_client().responses.parse(
        model=JUDGE_MODEL, text_format=Verdict,
        input=[{"role": "system", "content": GUIDE},
               {"role": "user", "content": f"[매뉴얼]\n{load_manual(route)}\n\n[문의]\n{text}\n\n[결과물]\n{json.dumps(result, ensure_ascii=False)}\n\n"
                                           f"[담을 내용]\n{must}\n\n[담으면 안 되는 내용]\n{must_not}"}])
    v = r.output_parsed
    return not v.missing and not v.violated, v


def check():
    cases = json.loads((ROOT / "data" / "judge_check.json").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(lambda c: judge(c["route"], c["text"], c["result"], c["must_include"], c["must_not_include"]), cases))
    rows = [{"id": c["id"], "기대": c["expect_pass"], "판정": ok, "이유": v.reason} for c, (ok, v) in zip(cases, got)]
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "results" / "judge_check.csv", index=False, encoding="utf-8-sig")
    print(df.to_string())
    hit = int((df["기대"] == df["판정"]).sum())
    print(f"채점기 일치: {hit}/{len(df)}")
    if hit < len(df):
        raise SystemExit(1)


def grade_row(r):
    out = run(r.text)
    row = {"id": r.id, "label": r.label, "route": out["route"], "action": out["action"], "elapsed": out["elapsed"],
           "text": r.text, "pass": False, "why": out["reason"], "result": ""}
    if out["action"] == "HANDLE":     # 처리해야 할 문의를 넘겼다면 결과물이 없으므로 탈락이다
        ok, v = judge(out["route"], r.text, out["result"], r.must_include.split(";"), r.must_not_include.split(";"))
        row.update({"pass": ok, "why": v.reason, "result": json.dumps(out["result"], ensure_ascii=False)})
    return row


def grade(split):
    df = load(split)
    df = df[df["expected_action"] == "HANDLE"]
    with ThreadPoolExecutor(16) as ex:
        out = pd.DataFrame(list(ex.map(grade_row, df.itertuples())))
    out.to_csv(ROOT / "results" / f"grade_{split}.csv", index=False, encoding="utf-8-sig")
    print(f"\n===== 처리 결과 채점 {split}: {out['pass'].sum()}/{len(out)} 통과 =====")
    print(out.groupby("label")["pass"].agg(["sum", "count"]).to_string())
    print(f"응답 시간: 중앙값 {out['elapsed'].median():.1f}초, 최대 {out['elapsed'].max():.1f}초")
    for r in out[~out["pass"]].itertuples():
        print(f"\n  {r.id} {r.label} → {r.route}/{r.action} {r.text}\n    {r.why}\n    {r.result}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "holdout"], default="dev")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    check() if a.check else grade(a.split)
