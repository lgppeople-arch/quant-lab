# data_pipeline — 데이터 수집·밸류에이션 엔진

한국·미국 주식 분석과 퀀트 모델이 함께 쓰는 기반 코드입니다.

| 하는 일 | 자료 | 파일 |
|---|---|---|
| 기업 고유번호, 재무제표(연간·분기, 연결·별도), 유통주식 수, 주요계정(대조용) | OpenDART | `qdata/dart.py` |
| 연도별 핵심 숫자, 최근 4개 분기 합계 | — | `qdata/financials.py` |
| 주가·시가총액·상장주식수·PER·PBR 일별 | KRX (pykrx) | `qdata/krx.py` |
| 기준금리, 국고채 3년·10년, 원/달러 | 한국은행 ECOS | `qdata/ecos.py` |
| DGS10, DFII10, T10YIE, BAMLH0A0HYM2, VIXCLS, WALCL, DTWEXBGS | FRED | `qdata/fred.py` |
| DCF(FCFF) + WACC×영구성장률 민감도 | — | `qdata/dcf.py` |
| PER·PBR·EV/EBITDA 과거 밴드 대비 현재 위치 | — | `qdata/relative.py` |
| 회사 코드 → 요약 표 | — | `qdata/valuation.py`, `qdata/cli.py` |

모든 수집 모듈은 공통으로
- API 키를 `.env` 에서 읽고 (코드에 키를 쓰지 않음)
- 실패하면 자동으로 다시 시도하고(최대 4회, 1·2·4초 간격), 호출 사이에 간격을 둡니다
- 받은 자료를 `data/cache/` 에 parquet 파일로 저장하고, **이미 받은 기간은 다시 받지 않습니다**
- 각 시계열에 **실제 발표일·공시일 컬럼**을 함께 저장합니다(백테스트가 미래 정보를 쓰지 않도록)

| 자료 | 발표일 컬럼 | 어떻게 정했나 |
|---|---|---|
| DART 재무제표 | `disclosed_at` | 접수번호(rcept_no) 앞 8자리 = 공시 접수일 |
| KRX 일별 | `available_date` | 장 마감 후 확정 → 당일 (t일 값은 t+1일 체결에 사용) |
| ECOS 일별 | `available_date` | ECOS 는 발표일을 주지 않음 → **다음 영업일로 가정** (`release_date_source=estimated_next_bday`) |
| FRED | `release_date` | ALFRED 빈티지의 **최초 발표일**(`alfred`). 빈티지 기록 이전 자료는 시리즈별 통상 시차로 추정(`estimated`) |

---

## Mac 에서 처음부터 실행하기

### 1단계. uv 설치 (처음 한 번)
uv 는 파이썬과 패키지를 한 번에 관리해 주는 도구입니다. 터미널(응용 프로그램 → 유틸리티 → 터미널)에서:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```
설치 후 터미널을 껐다 켜고 `uv --version` 이 숫자를 보여주면 됩니다. (Homebrew 를 쓰면 `brew install uv` 도 됩니다.)

### 2단계. 코드 받기
```bash
cd ~
git clone https://github.com/lgppeople-arch/quant-lab.git
cd quant-lab/data_pipeline
```

### 3단계. 필요한 패키지 설치
```bash
uv sync
```
`.venv` 폴더가 생기고 파이썬·패키지가 그 안에 설치됩니다(컴퓨터 전체에는 영향 없음).

### 4단계. 네트워크 없이 동작 확인
```bash
uv run pytest
uv run qdata value --sample
```
- `pytest`: 마지막 줄에 `28 passed` 처럼 실패 없이 나오면 정상입니다.
- `value --sample`: 가상 회사 '가상전자(예시)'의 DCF 요약 표가 나옵니다. **합성 데이터라 숫자는 의미가 없습니다.**

### 5단계. API 키 발급
| 키 | 발급 방법 | 비용 |
|---|---|---|
| `DART_API_KEY` | [opendart.fss.or.kr](https://opendart.fss.or.kr) → 회원가입 → 상단 **인증키 신청/관리 → 인증키 신청** → 이메일 인증 후 **오픈API 이용현황**에서 키 확인 | 무료(일 20,000건) |
| `ECOS_API_KEY` | [ecos.bok.or.kr/api](https://ecos.bok.or.kr/api) → 회원가입·로그인 → **인증키 신청** → 마이페이지에서 키 확인 | 무료 |
| `FRED_API_KEY` | [fredaccount.stlouisfed.org](https://fredaccount.stlouisfed.org) → 계정 만들기 → **My Account → API Keys → Request API Key** (용도 한 줄 작성) | 무료 |
| `KRX_ID`, `KRX_PW` | [data.krx.co.kr](https://data.krx.co.kr) 회원가입. KRX 정보데이터시스템이 로그인을 요구하게 바뀌어 pykrx 가 이 계정으로 로그인합니다 | 무료 |

메뉴 이름은 사이트 개편으로 조금 다를 수 있습니다.

### 6단계. `.env` 파일 만들기
`.env` 는 비밀번호 같은 값을 코드 밖에 두는 파일입니다. git 에 올라가지 않습니다.

```bash
cp .env.example .env
open -e .env
```
텍스트편집기가 열리면 `=` 뒤에 키를 붙여넣고 저장합니다.
```
DART_API_KEY=발급받은키
ECOS_API_KEY=발급받은키
FRED_API_KEY=발급받은키
KRX_ID=아이디
KRX_PW=비밀번호
```
키를 채팅·메일·코드에 붙여넣지 마세요. 실수로 올렸다면 해당 사이트에서 키를 재발급하세요.

### 7단계. 실제 데이터 수집
```bash
# 미국 매크로 7개 (2000년부터)
uv run qdata collect fred --start 2000-01-01

# 한국 금리·환율 4개 (2010년부터)
uv run qdata collect ecos --start 2010-01-01

# 삼성전자 일별 주가·시총·PER·PBR (2015년부터)
uv run qdata collect krx 005930 --start 2015-01-01

# 삼성전자 재무제표: 2019~2024 사업연도, 연간+분기, 연결
uv run qdata collect dart 005930 --years 2019-2024 --reports FY,Q1,H1,Q3 --fs CFS
```
정상이면 `FRED DGS10: (행 수)행 (시작일 ~ 마지막일)` 처럼 행 수와 기간이 나옵니다.
같은 명령을 다시 실행하면 새로 생긴 날짜만 받습니다. 처음부터 다시 받으려면 `data/cache` 폴더를 지우세요.

### 8단계. 실제 회사 밸류에이션
```bash
uv run qdata value 005930
uv run qdata value 005930 --wacc 0.085 --g 0.01 --growth 0.04
uv run qdata value 005930 --as-of 2024-06-28     # 그날까지 공시된 자료만 사용
```
출력: ① DCF 가정과 근거 ② 5년 추정 현금흐름 ③ 기업가치·주당가치·상승여력 ④ WACC×영구성장률 민감도 ⑤ PER·PBR·EV/EBITDA 5년 밴드.

DCF 입력값 기본 규칙(모두 옵션으로 바꿀 수 있음):
| 항목 | 기본값 | 옵션 |
|---|---|---|
| 매출 성장률 | 최근 3년 매출 연평균 성장률 | `--growth` |
| 영업이익률 | 최근 3년 평균 | `--margin` |
| 법인세율 | 최근 3년 유효세율 평균 (계산 불가 시 22% 가정) | `--tax` |
| Capex·감가상각 / 매출 | 최근 3년 평균 | `--capex`, `--da` |
| 순운전자본 / 매출 | 최근 연도 | `--nwc` |
| WACC | **8% 가정** — 회사별로 직접 정하세요 | `--wacc` |
| 영구성장률 | **1% 가정** | `--g` |

WACC 와 영구성장률은 자료로 계산하지 않은 가정값이므로, 출력 표의 '근거' 칸에 "가정"으로 표시됩니다.

---

## 다른 코드(AI 에이전트 등)에서 불러 쓰기

```python
from qdata import dart, krx, ecos, fred
from qdata.valuation import value_company

dart.find_corp_code("005930")                     # 8자리 고유번호 문자열
fin = dart.fetch_financials("00126380", 2024)     # 긴 표: 계정 한 줄 = 한 행, 단위 원
px  = krx.fetch_daily("005930", "2020-01-01")     # date, close, market_cap, per, pbr, …
r10 = ecos.fetch_series("ktb_10y", "2015-01-01")  # date, value, available_date
dgs = fred.fetch_series("DGS10", "2000-01-01")    # date, value, release_date

rep = value_company("005930")
rep.dcf.per_share, rep.sensitivity, rep.bands     # 숫자·표(DataFrame)
```

---

## 확인이 필요한 부분
- **ECOS 통계코드**: `qdata/ecos.py` 의 `SERIES` 에 적은 코드(기준금리 722Y001/0101000, 국고채 817Y002/010200000·010210000, 원/달러 731Y001/0000001)는 실제 키로 아직 호출해 보지 못했습니다. 결과가 비면 아래 주소로 항목코드를 확인해 고쳐 주세요.
  `https://ecos.bok.or.kr/api/StatisticItemList/내키/json/kr/1/100/817Y002`
- **계정 추출**: 회사마다 계정 이름이 달라, 못 찾은 항목은 빈칸(NaN)으로 남깁니다. 숫자를 채워 넣지 않습니다. 금융업(은행·보험)은 매출·영업이익 구조가 달라 DCF 에 맞지 않습니다.
- **순차입금**: 단기·장기차입금, 유동성장기부채, 사채 합계 − 현금. 리스부채와 단기금융상품은 넣지 않았습니다.

## 폴더 구조
```
data_pipeline/
├── qdata/            코드
│   └── sample_data/  테스트용 합성 데이터(실제 숫자 아님)
├── tests/            pytest (네트워크 없이 실행)
├── tools/make_sample_data.py   합성 데이터 생성기
├── .env.example      키 양식 (복사해서 .env 로)
└── data/cache/       수집 자료 저장 위치 (git 에 올라가지 않음)
```
