# VFX PipeRouter

VFX 아티스트의 파이프라인 문의를 OpenAI Decisions API로 분류하고, 범주마다 다른 결과물을 만드는 라우팅 에이전트입니다. 애매하거나 급하거나 여러 문제가 섞인 문의는 답하지 않고 담당 TD에게 넘깁니다.

설계 이유, 측정 결과, 실패 분석은 [REPORT.md](REPORT.md)에 있습니다. 매뉴얼과 문의는 모두 가상 스튜디오를 가정해 만든 것입니다.

## 실행

Python 3.12와 OpenAI API 키가 필요합니다. `.env.example`을 `.env`로 복사하고 키를 넣습니다.

```
pip install -r requirements-dev.txt
uvicorn app:app --reload        # http://localhost:8000
```

## 평가

```
pytest                                   # API를 부르지 않는 테스트
python evaluate.py --router v10          # 분류·게이트 평가 (기본 dev). 기준값은 현재 config 값을 쓴다
python evaluate.py --split holdout
python evaluate.py --split dev2 --full   # 답변 생성과 근거 검사까지 전체 경로 평가
python grade.py --check                  # 채점기 검증
python grade.py --split holdout          # 범주별 처리 결과 채점
```

근거 검사를 실제 API로 확인하는 테스트는 따로 켭니다(PowerShell 기준).

```
$env:RUN_LIVE = "1"; pytest tests/test_live.py
```

## 구조

| 파일 | 역할 |
|---|---|
| `piperouter/config.py` | 범주 설명, 커트라인, 긴급 키워드, 모델. 튜닝은 여기서 한다 |
| `piperouter/router.py` | classify: Decisions API 호출 |
| `piperouter/gate.py` | gate: 처리·이관·종료 판정 |
| `piperouter/handlers.py` | handler: 범주별 매뉴얼과 출력 형식, 근거 검사 |
| `piperouter/agent.py` | 세 단계를 잇는 실행 경로 |
| `manuals/*.md` | 범주별 매뉴얼. 파일만 고치면 답변에 반영된다 |
| `data/evalset.csv` | 평가셋 60건 (dev 30 / holdout 30) |
| `data/evalset2.csv` | 급한 말투, 내용 부족, 근거 검사를 겨냥한 80건 (dev2 40 / holdout2 40) |
| `data/evalset3.csv` | 분류와 이관 판정이 헷갈리기 쉬운 문의 100건 (dev3 50 / holdout3 50) |
| `data/evalset4.csv` | Gemini가 쓰고 다른 Gemini 모델이 라벨을 확인한 문의 200건 (dev4 80 / holdout4 120) |
| `data/evalset5.csv` | 돌려 말한 긴급과 원인을 못 정한 문의를 겨냥해 Gemini가 쓴 174건 (dev5 69 / holdout5 105) |
| `data/evalset6.csv` | 파일을 잃은 사고와, 비슷하지만 답해야 하는 문의 40건 (dev6 20 / holdout6 20) |
| `data/grounding_check.json` | 근거 검사용 정상 답변과 불량 답변 37건 |
| `evaluate.py`, `grade.py` | 분류 평가, 처리 결과 채점 |
| `app.py`, `web/index.html` | FastAPI 서버와 데모 화면 |

## Vercel 배포

1. Vercel에서 이 저장소를 Import한다. FastAPI로 인식되며 따로 바꿀 설정은 없다.
2. Environment Variables에 `OPENAI_API_KEY`를 넣고 배포한다.
3. 공개 데모이므로 OpenAI 프로젝트에 월 사용 한도를 걸어 둔다. 코드에도 IP당 분 10회, 하루 100회 제한이 있지만 서버 인스턴스마다 따로 세므로 완전한 차단은 아니다.
