# VFX PipeRouter

VFX 아티스트의 파이프라인 문의를 **OpenAI Decisions API**로 분류하고, 범주마다 다른 결과물을 만드는 라우팅 에이전트입니다. 애매하거나 급하거나 여러 문제가 섞인 문의에는 답하지 않고 담당 TD(파이프라인 기술 담당자)에게 넘깁니다.

- **데모:** https://vfx-piperouter.vercel.app
- **보고서:** [REPORT.md](REPORT.md) (설계 이유, 측정 결과, 실패 분석)

![문의를 넘긴 데모 화면](docs/demo-escalate.jpg)

데모에서 예시 버튼을 누르고 **분류하고 처리하기**를 누르면 됩니다. 같은 버튼을 다시 누르면 다른 문의가 나옵니다. 매뉴얼과 문의는 모두 가상 스튜디오를 가정해 만든 것입니다.

## 동작 방식

```mermaid
flowchart LR
    A[문의] --> B[classify<br>Decisions API]
    B --> C{gate}
    C -- HANDLE --> D[handler<br>고른 범주의 매뉴얼만 사용]
    D --> E{근거 검사}
    E -- 통과 --> F[결과물]
    E -- 두 번 실패 --> G[ESCALATE<br>TD에게 이관]
    C -- 급함·섞임·파일 사고·낮은 확신도 --> G
    C -- 범위 밖 --> H[OUT_OF_SCOPE<br>담당 부서 안내]
    C -- 내용 부족 --> I[NEED_INFO<br>되묻기]
```

| 범주 | 들어가는 문의 | 결과물 |
|---|---|---|
| `ASSET_DATA` | 받은 어셋·캐시의 이상 | 점검 체크리스트 |
| `DCC_TOOL_BUG` | 툴·스크립트 에러와 멈춤 | TD 전달용 버그 티켓 |
| `RENDER_FARM` | 렌더와 합성 결과의 이상 | 단계별 조치 가이드 |
| `PIPELINE_GUIDE` | 규칙과 사용법 질문 | 위키 근거 답변 |
| `OTHER` | PC, 총무, 잡담 | 담당 부서 안내 후 종료 |

## 측정 결과

라우터를 고치는 데 쓰지 않은 문의로 잰 값입니다. 버전별 과정과 한계는 보고서 4장에 있습니다.

| 항목 | 결과 |
|---|---|
| 분류 (holdout5, 105건, v9) | 정확도 0.962, macro F1 0.962 |
| 처리·이관·종료 판정 (holdout5, 105건, v9) | 95건 정답, 놓친 이관 0건 |
| 파일 사고 판정 (holdout6, 20건, v10) | 19건 정답, 놓친 이관 0건 |
| 처리 결과 채점 (v10) | dev 20/20, holdout 19/20 |
| 채점기 검증 (모범·불량 답안) | 10/10 일치 |

현재 버전은 v10입니다. 범주를 고르는 질문은 v9와 같고, 파일 사고를 묻는 질문만 더했습니다. 처리 결과 채점의 holdout은 이전 버전에서 이미 열어 본 문의입니다.

## 과제 평가 기준별 위치

| 기준 | 확인할 곳 |
|---|---|
| 엔드투엔드 구동 및 제출물의 완결성 | [데모](https://vfx-piperouter.vercel.app), 보고서 [5장](REPORT.md#5-전체-구조도)(처리·이관 예시)과 [6장](REPORT.md#6-데모-화면)(화면 캡처) |
| 범주 설계 및 범주별 처리의 타당성 | 보고서 [2장](REPORT.md#2-범주-설계), [`piperouter/handlers.py`](piperouter/handlers.py), [`manuals/`](manuals) |
| 성능 검증 및 실패 분석 | 보고서 [3장](REPORT.md#3-평가셋)과 [4장](REPORT.md#4-측정-결과), [`evaluate.py`](evaluate.py), [`grade.py`](grade.py), [`results/`](results) |

## 로컬 실행

Python 3.12와 OpenAI API 키가 필요합니다. `.env.example`을 `.env`로 복사하고 키를 넣습니다.

```
pip install -r requirements-dev.txt
uvicorn app:app --reload        # http://localhost:8000
```

## 테스트와 평가

`pytest`를 뺀 나머지는 API를 호출하므로 비용이 듭니다. 결과는 `results/`에 저장됩니다.

```
pytest                                   # API를 부르지 않는 테스트
python evaluate.py --split holdout       # 분류·게이트 평가 (정확도, macro F1, 혼동 행렬, 오답)
python evaluate.py --split dev2 --full   # 답변 생성과 근거 검사까지 전체 경로 평가
python grade.py --check                  # 채점기 검증
python grade.py --split holdout          # 범주별 처리 결과 채점
```

근거 검사를 실제 API로 확인하는 테스트는 따로 켭니다(PowerShell 기준).

```
$env:RUN_LIVE = "1"; pytest tests/test_live.py
```

## 저장소 구조

| 파일 | 역할 |
|---|---|
| `app.py`, `web/index.html` | FastAPI 서버와 데모 화면 |
| `piperouter/config.py` | 범주 설명, 기준값, 모델, 라우터 버전. 튜닝은 여기서 한다 |
| `piperouter/router.py` | classify: Decisions API 호출 |
| `piperouter/gate.py` | gate: 처리·이관·종료·되묻기 판정 |
| `piperouter/handlers.py` | handler: 범주별 매뉴얼과 출력 형식, 근거 검사 |
| `piperouter/agent.py` | 세 단계를 잇는 실행 경로 |
| `manuals/*.md` | 범주별 매뉴얼. 파일만 고치면 답변에 반영된다 |
| `data/evalset*.csv` | 평가셋 6개, 모두 654건 (보고서 3장) |
| `data/judge_check.json`, `data/grounding_check.json` | 채점기와 근거 검사를 확인하는 정상·불량 답안 |
| `evaluate.py`, `grade.py` | 분류·게이트 평가, 처리 결과 채점 |
| `results/` | 버전별 측정 결과와 문의마다의 판정 |

## 배포

Vercel에서 이 저장소를 Import하고 환경 변수 `OPENAI_API_KEY`를 넣으면 됩니다. `main`에 푸시하면 다시 배포됩니다.

API 키는 서버의 환경 변수에만 있고 저장소와 화면 코드에는 없습니다. 데모는 IP당 분 10회, 하루 100회로 제한하지만, 서버 인스턴스마다 따로 세므로 완전한 차단은 아닙니다. OpenAI 사용 한도를 함께 걸어 두는 것이 안전합니다.
