"""평가셋을 dev/holdout 절반씩 나눈다. 라우터를 만들기 전에 한 번만 실행했다.

범주만이 아니라 난이도와 기대 행동까지 묶어 층화하므로, 이관이 정답인 문의도 양쪽에 같은 수로 들어간다.
"""
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

PATH = Path(__file__).parent.parent / "data" / "evalset.csv"

if __name__ == "__main__":
    df = pd.read_csv(PATH, dtype=str, keep_default_na=False)
    key = df["label"] + "/" + df["difficulty"] + "/" + df["expected_action"]
    dev, holdout = train_test_split(df.index, test_size=0.5, stratify=key, random_state=42)
    df.loc[dev, "split"] = "dev"
    df.loc[holdout, "split"] = "holdout"
    df.to_csv(PATH, index=False, encoding="utf-8-sig")
    print(pd.crosstab([df["label"], df["expected_action"]], df["split"]))
