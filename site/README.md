# 투자 분석 화면 (1단계: 시장 신호등, 성적표)

TAQ 백테스트(`taq_backtest`) 결과를 HTML 파일 하나로 보여 줍니다. 더블클릭하면 브라우저에서 열리고, 서버는 필요 없습니다.

- **시장(신호등):** 지금 추세 국면, 모델이 정한 QQQ 비중, 켜진 경고와 이유. 지수 차트 위에 과거 비중이 색 띠로 나옵니다.
- **성적표:** TAQ 보완·기존과 QQQ의 누적수익과 낙폭, 위기 때 성적, 신호 전체 이력(맞은 것과 틀린 것 모두), 실제 기록.
- 오늘, 산업, 종목, 내 투자 메뉴는 자리만 있고 다음 단계에서 만듭니다.

주문 기능은 없습니다. 매매 지시가 아니라 판단 자료입니다.

## 화면만 먼저 보기 (인증키 필요 없음)

```bash
cd ~/quant-lab/site
uv run investsite sample
open out/site_sample.html
```

숫자는 **가짜 시장**으로 계산한 값이고, 화면 위에 "예시 데이터" 띠가 붙습니다.

## 실제 데이터로 보기

`taq_backtest/.env` 에 `FRED_API_KEY` 가 있어야 합니다(이미 TAQ 리포트를 돌렸다면 그대로 씁니다).
`uv` 가 없다면 먼저 `curl -LsSf https://astral.sh/uv/install.sh | sh` 를 실행하고 터미널을 다시 여세요.

```bash
cd ~/quant-lab/site
uv run --extra live investsite update
open out/site.html
```

- 실행할 때마다 가장 최근 거래일의 신호가 `data/signal_log.csv` 에 한 줄 쌓입니다. 이 파일이 **실제 기록**입니다.
  한 번 적힌 줄은 다시 계산해도 바뀌지 않습니다. git 에 올라가지 않으니 지우지 말고 가끔 복사해 두세요.
- 뉴욕 장이 열려 있을 때 실행하면 오늘 값은 종가가 아니므로 어제까지만 씁니다.

### TAQ 리포트와 숫자 대조하기

```bash
uv run --extra live investsite update --end 2026-12-05   # 12월 4일까지만 계산, 신호는 기록하지 않음
open out/site_check.html
```

## 숫자를 읽을 때 주의할 점

- **비중은 VIX 하나가 아니라 TAQ 보완 버전의 점수 전체로 정합니다.** 백테스트한 모델과 화면의 비중이 같아야 성적표가 의미가 있기 때문입니다.
- **추세 국면은 참고용입니다.** 200일 평균과 20일 평균 위인지 아래인지로 나눈 것이고, 비중 계산에 들어가지 않습니다.
- **방어 성공 / 수익 놓침:** 비중이 100% 미만인 기간에 TAQ가 QQQ보다 나았으면 방어 성공, 아니면 수익 놓침입니다.
- 풋/콜 비율은 무료 공개 자료가 없어 CSV를 넣지 않으면 계산에서 빠집니다.
- QQQ 가격은 배당을 반영해 조정한 값이라 과거 가격이 당시 시세와 다릅니다.

## 테스트

```bash
uv run pytest
```

네트워크 없이 돌아갑니다. 화면 숫자와 TAQ 리포트 글자 대조, 이력의 합이 전체 수익률과 같은지, 미래정보를 쓰지 않는지를 확인합니다.

## 폴더 구조

```
site/
├── investsite/
│   ├── signals.py   신호별 현재 숫자와 기준, 추세 국면, 신호 뒤 결과
│   ├── record.py    실제 기록 저장과 성과 계산
│   ├── payload.py   TAQ 결과 → 화면 데이터(JSON)
│   ├── build.py     화면 데이터 + 틀 → HTML 하나
│   ├── cli.py       sample, update 명령
│   └── web/         template.html, app.js, vendor.js(차트 라이브러리)
└── tests/
```

## 출처

- 가격과 VIX: Yahoo Finance(yfinance), 금리·스프레드·연준 자산: FRED
- 차트: [TradingView Lightweight Charts™](https://www.tradingview.com/) 5.4.0 (Apache License 2.0), Copyright (c) 2026 TradingView, Inc.
