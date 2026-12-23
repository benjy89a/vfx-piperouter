"""분류와 게이트 평가. 기본은 dev이고, holdout은 라우터를 다 고친 뒤 한 번만 연다.

    python evaluate.py                          # 현재 라우터를 dev로 채점
    python evaluate.py --router rule v1 v2      # 여러 라우터 비교
    python evaluate.py --split holdout
    python evaluate.py --split dev2 --full      # 답변 생성과 근거 검사까지 실제 경로 전체를 채점
"""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from piperouter.agent import run
from piperouter.config import ACTIVE_ROUTER, ROUTE_NAMES, ROUTERS, THRESHOLD
from piperouter.gate import gate
from piperouter.router import classify

ROOT = Path(__file__).parent
LABELS = list(ROUTE_NAMES)
ACTIONS = ["HANDLE", "ESCALATE", "OUT_OF_SCOPE", "NEED_INFO"]
SPLITS = {"dev": "evalset.csv", "holdout": "evalset.csv", "dev2": "evalset2.csv", "holdout2": "evalset2.csv",
          "dev3": "evalset3.csv", "holdout3": "evalset3.csv",
          "dev4": "evalset4.csv", "holdout4": "evalset4.csv",
          "dev5": "evalset5.csv", "holdout5": "evalset5.csv",
          "dev6": "evalset6.csv", "holdout6": "evalset6.csv"}

# 비교용 규칙 라우터: 먼저 걸리는 키워드의 범주로 보낸다
RULES = [
    ("DCC_TOOL_BUG", r"에러|Error|Traceback|플러그인|스크립트|툴|버튼"),
    ("RENDER_FARM", r"렌더|팜|샘플|AOV|EXR|합성"),
    ("PIPELINE_GUIDE", r"규칙|규정|네이밍|폴더|퍼블리시|샷그리드|버전"),
    ("ASSET_DATA", r"어셋|모델|텍스처|UV|리그|캐시|USD|알렘빅"),
]


def rule_classify(text):
    route = next((r for r, p in RULES if re.search(p, text)), "OTHER")
    return {"route": route, "confidence": 1.0, "probs": {route: 1.0}, "mixed": 0.0, "urgent": None, "unclear": 0.0, "damage": 0.0}


def load(split):
    df = pd.read_csv(ROOT / "data" / SPLITS[split], dtype=str, keep_default_na=False, encoding="utf-8-sig")
    problems = []
    checks = [("label", LABELS), ("split", list(SPLITS))]
    if "difficulty" in df:
        checks.append(("difficulty", ["easy", "ambiguous", "out_of_scope"]))
    problems += [f"{r.id}: expected_action={r.expected_action!r}" for r in df.itertuples() if not set(r.expected_action.split("|")) <= set(ACTIONS)]
    for col, allowed in checks:
        problems += [f"{r.id}: {col}={getattr(r, col)!r}" for r in df[~df[col].isin(allowed)].itertuples()]
    problems += [f"{i}: 문의가 비어 있음" for i in df.loc[df["text"].str.strip() == "", "id"]]
    problems += [f"{i}: 중복" for i in df.loc[df["text"].duplicated() | df["id"].duplicated(), "id"]]
    if problems:
        raise SystemExit("평가셋 오류\n" + "\n".join(problems))
    return df[df["split"] == split].reset_index(drop=True)


def predict(df, router):
    fn = rule_classify if router == "rule" else lambda t: classify(t, router)
    with ThreadPoolExecutor(8) as ex:
        out = pd.DataFrame(list(ex.map(fn, df["text"])))
    return pd.concat([df, out.rename(columns={"route": "pred"})], axis=1)


def decide(r, threshold=THRESHOLD):
    return gate(r.pred, r.confidence, r.text, threshold, r.mixed, None if pd.isna(r.urgent) else r.urgent, r.unclear, r.damage)[0]


def correct(action, expected):
    """기대 행동이 "ESCALATE|NEED_INFO"처럼 둘이면 어느 쪽이든 맞다."""
    return pd.Series([a in e.split("|") for a, e in zip(action, expected)], index=expected.index)


def missed(action, expected):
    """사람이 보거나 되물어야 하는데 처리하거나 끝낸 문의."""
    return action.isin(["HANDLE", "OUT_OF_SCOPE"]) & ~expected.str.contains("HANDLE|OUT_OF_SCOPE")


def threshold_report(df):
    """커트라인마다 자동 처리 비율, 자동 처리한 것 중 맞힌 비율, 행동 정확도를 잰다."""
    rows = []
    for t in [x / 100 for x in range(30, 100, 5)]:
        act = pd.Series([decide(r, t) for r in df.itertuples()])
        auto = act.isin(["HANDLE", "OUT_OF_SCOPE"])
        should = ~df["expected_action"].str.contains("HANDLE|OUT_OF_SCOPE")
        rows.append({"threshold": t, "자동 처리율": auto.mean(),
                     "자동 처리 정확도": (df["pred"] == df["label"])[auto].mean(),
                     "놓친 이관": int(missed(act, df["expected_action"]).sum()), "불필요한 이관": int((~auto & ~should).sum()),
                     "행동 정확도": correct(act, df["expected_action"]).mean()})
    return pd.DataFrame(rows).round(3)


def report(df, name):
    df["action"] = [decide(r) for r in df.itertuples()]
    ok = correct(df["action"], df["expected_action"])
    s = {"accuracy": accuracy_score(df["label"], df["pred"]),
         "macro_f1": f1_score(df["label"], df["pred"], labels=LABELS, average="macro", zero_division=0),
         "action_accuracy": ok.mean()}
    s = {k: round(float(v), 3) for k, v in s.items()}
    cm = pd.DataFrame(confusion_matrix(df["label"], df["pred"], labels=LABELS), LABELS, LABELS)
    tr = threshold_report(df)
    print(f"\n===== {name} ({len(df)}건, 커트라인 {THRESHOLD}) =====\n{s}")
    print("\n[혼동 행렬] 행=정답, 열=예측\n" + cm.to_string())
    for title, bad in [("분류 오답", df[df["pred"] != df["label"]]),
                       ("행동 오답", df[~ok])]:
        print(f"\n[{title}] {len(bad)}건")
        for r in bad.itertuples():
            print(f"  {r.id} {r.label}/{r.expected_action} → {r.pred}/{r.action} (확신도 {r.confidence:.2f}, 섞임 {r.mixed:.2f}) {r.text}")
    if name.split("_")[0] != "rule":
        print("\n[threshold_report]\n" + tr.to_string(index=False))
        print("\n기대 행동별 확신도\n" + df.groupby("expected_action")["confidence"].describe()[["min", "50%", "max"]].to_string())
    (ROOT / "results").mkdir(exist_ok=True)
    df.to_csv(ROOT / "results" / f"{name}.csv", index=False, encoding="utf-8-sig")
    (ROOT / "results" / f"{name}.json").write_text(json.dumps(
        {**s, "threshold": THRESHOLD, "confusion_matrix": cm.to_dict("index"),
         "threshold_report": tr.to_dict("records")}, ensure_ascii=False, indent=1), encoding="utf-8")


def full(df, split):
    with ThreadPoolExecutor(12) as ex:
        out = pd.DataFrame(list(ex.map(run, df["text"])))
    df = df.assign(pred=out["route"], **{c: out[c] for c in ["confidence", "mixed", "urgent", "unclear", "damage", "action", "reason", "elapsed", "error"]},
                   result=[json.dumps(x, ensure_ascii=False) if x else "" for x in out["result"]])
    ok, miss = correct(df["action"], df["expected_action"]), missed(df["action"], df["expected_action"])
    t = df.loc[df["action"] == "HANDLE", "elapsed"]
    print(f"\n===== 전체 경로 {split}: 행동 정확도 {ok.sum()}/{len(df)} ({ok.mean():.3f}), 놓친 이관 {miss.sum()}건 =====")
    print(f"처리 시간: 중앙값 {t.median():.1f}초, 최대 {t.max():.1f}초, 5초 초과 {(t > 5).sum()}/{len(t)}")
    if "group" in df:
        print(ok.groupby(df["group"]).agg(["sum", "count"]).to_string())
    for r in df[~ok].itertuples():
        print(f"  {r.id} {r.label}/{r.expected_action} → {r.pred}/{r.action} {r.text}\n    {r.reason} {r.error or ''}")
    df.to_csv(ROOT / "results" / f"full_{split}.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=list(SPLITS), default="dev")
    p.add_argument("--full", action="store_true")
    p.add_argument("--router", nargs="+", choices=["rule", *ROUTERS], default=[ACTIVE_ROUTER])
    a = p.parse_args()
    data = load(a.split)
    if a.full:
        full(data, a.split)
        raise SystemExit
    for router in a.router:
        report(predict(data, router), f"{router}_{a.split}")
