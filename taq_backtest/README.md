# taq_backtest — TAQ 3+3 백테스트 엔진

나스닥100 비중 관리 모델 **TAQ 3+3 (Triple-Axis Quant Macro-Sensor Model)** 을 과거 데이터로 검증하는 코드입니다.
동료 리뷰에서 나온 약점 4개를 고친 **보완 버전**과 **기존 버전**, **QQQ 단순 보유**를 함께 비교합니다.

## 모델 한눈에 보기

| 축 | 신호 | 경고 조건(기본값, `config/default.yaml`) |
|---|---|---|
| FRONT-3 | 가격 이동평균 | 기존: 종가 < 20일선 하루 / 보완: 종가 < 20일선 × 0.99 가 3일 연속 |
| | 풋/콜 비율 | 5일 평균 > 1.0 |
| | VIX | 기존: VIX ≤ 12 또는 ≥ 25 / 보완: VIX ≥ 25, 또는 최근 1년 상위 20%, 또는 10일 +30% 급등 ([근거](docs/vix_threshold_note.md)) |
| BACK-3 | 금리 급등 | 기존: 10년 금리 20일 +50bp / 보완: 실질금리(DFII10) +40bp → 1점, 기대인플레(T10YIE) +50bp → 0.5점 |
| | 신용 스프레드(BAA10Y) | 20일 +25bp ([하이일드 대신 쓰는 이유](docs/data_replacement_note.md)) |
| | 연준 유동성 | 연준 총자산(WALCL) 13주 감소 |
| Short-Satellite | 인버스 | 점수 4 이상이면 PSQ 10% + 코스피 인버스2X 5% |

- **점수 → QQQ 비중**: 0점대 100%, 1점대 80%, 2점대 60%, 3점대 40%, 4점 이상 20%. 나머지는 SGOV(초단기 미국채).
- **인버스 청산**: 기존은 규칙 없음(경고가 모두 사라질 때까지 보유), 보완은 신호 소멸·최대 20영업일·손절 -8% 중 먼저 오는 것.
- 모든 숫자는 **가정값**입니다. 설정 파일만 고치면 바뀝니다.

## 백테스트 규칙
- t일 종가로 신호 계산 → **t+1일 종가에 체결** → 그 다음 날 수익부터 반영
- 매크로 지표는 **발표일 이후**에만 사용(예: 수요일 기준 연준 총자산은 목요일 발표)
- 거래비용 편도 2bp + 슬리피지 3bp
- 인버스 ETF는 일간 수익률을 매일 복리로 쌓아 **변동성 감가** 반영, 상장 전 구간은 일간 수익률로 합성
- 코스피 인버스는 원화 자산이라 **원화 수익과 환율 효과를 나눠** 보여줌
- 과적합 방지: 보완 버전 파라미터 8개 조합만 시험, **walk-forward**(직전 5년으로 고르고 다음 1년에 적용)
- 스트레스 구간: 2008 금융위기, 2020 코로나, 2022 금리 인상, **달러 약세 구간**(DTWEXBGS로 정의, 원화 투자자 관점 별도 표)
- 지표: CAGR, MDD, 샤프, 소르티노, 칼마, 회전율

---

## Mac 에서 처음부터 실행하기

### 1단계. uv 설치 (처음 한 번)
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```
터미널을 껐다 켠 뒤 `uv --version` 이 나오면 됩니다. (`brew install uv` 도 가능)

### 2단계. 코드 받기
```bash
cd ~
git clone https://github.com/lgppeople-arch/quant-lab.git
cd quant-lab/taq_backtest
```

### 3단계. 설치와 테스트 (네트워크 불필요)
```bash
uv sync
uv run pytest
```
마지막 줄이 `21 passed` 처럼 실패 없이 나오면 정상입니다. 미래 정보를 쓰지 않는지 확인하는 테스트(`tests/test_lookahead.py`)가 들어 있습니다.

### 4단계. 합성 데이터로 리포트 만들기
```bash
uv run taq report --synthetic
open reports/taq_report_synthetic.html
```
브라우저에 리포트가 열립니다. **합성 데이터라 숫자 자체에는 의미가 없고**, 엔진이 규칙대로 도는지 보는 용도입니다.

### 5단계. 실제 데이터로 돌리기
1. FRED API 키 발급: [fredaccount.stlouisfed.org](https://fredaccount.stlouisfed.org) → 계정 만들기 → My Account → API Keys → Request API Key (무료)
2. `.env` 만들기
   ```bash
   cp .env.example .env
   open -e .env          # FRED_API_KEY=발급받은키 저장
   ```
3. 실제 가격 도구(yfinance) 설치 후 실행
   ```bash
   uv sync --extra live
   uv run taq report --live --start 2005-01-01
   open reports/taq_report_live.html
   ```
- 가격: yfinance (QQQ, PSQ, SGOV, 252670.KS = KODEX 200선물인버스2X, 069500.KS·^KS11 = 코스피200 대용, KRW=X, ^VIX)
- 매크로: FRED (DGS10, DFII10, T10YIE, BAA10Y, WALCL, DTWEXBGS, DTB3)
- **풋/콜 비율**은 무료 공개 API가 없습니다. `date,value` 두 컬럼 CSV를 구해 `.env` 의 `PUTCALL_CSV=` 에 경로를 적으면 쓰고, 없으면 이 신호는 꺼진 채로 계산되며 리포트에 표시됩니다.

### 설정 바꾸기
`config/default.yaml` 을 복사해 고친 뒤:
```bash
uv run taq report --synthetic --config config/my.yaml
```

---

## data_pipeline 으로 바꾸기
엔진은 `taq.data.MarketData` 하나만 받습니다. 지금은 `taq/live.py`(yfinance·FRED)가 이것을 만들고,
나중에 `data_pipeline`(qdata)으로 바꿀 때는 `MarketData.from_frames(prices, vix, putcall, macro)` 에
같은 모양의 표를 넘기면 됩니다. qdata 의 `fred.fetch_series()` 는 이미 `date, value, release_date` 컬럼을
주므로 그대로 `macro` 에 넣을 수 있고, ALFRED 최초 발표일을 쓰므로 `live.py` 의 추정 시차보다 정확합니다.

## 폴더 구조
```
taq_backtest/
├── config/default.yaml   점수→비중 매핑, 신호 파라미터, 비용, walk-forward, 스트레스 구간
├── taq/
│   ├── data.py           데이터 인터페이스(MarketData), 인버스 합성, 합성 시장 데이터
│   ├── live.py           실제 데이터 로더(yfinance + FRED)
│   ├── signals.py        FRONT-3·BACK-3 신호, 점수, 인버스 청산 규칙, 목표 비중
│   ├── engine.py         체결·비용·비중 흐름·환율 분해 시뮬레이션
│   ├── metrics.py        CAGR·MDD·샤프·소르티노·칼마·회전율
│   ├── analysis.py       버전 비교, 스트레스·달러약세, walk-forward, 인버스 감가
│   ├── report.py         HTML 리포트(차트는 외부 라이브러리 없는 SVG)
│   └── cli.py            `taq report` 명령
└── tests/                pytest (미래정보 누설 검사 포함)
```
