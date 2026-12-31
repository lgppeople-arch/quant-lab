# 한국 수출 지도

관세청 월별 수출 통계를 HTML 파일 하나로 보여 줍니다. 더블클릭하면 브라우저에서 열립니다.

- **세계 화면:** 지구본에서 나라별 수출액과 전년 대비 증감을 봅니다. 드래그로 돌리고 휠로 확대합니다.
- **한국 화면:** 어느 시군구 공장에서 만든 수출품인지 봅니다. 수도권은 따로 확대해서 보여 줍니다.
- 업종, 품목, 나라, 지역, 달을 누르면 숫자와 지도가 함께 바뀝니다.
- 파란 점은 작년 금액, 금색 점은 늘어난 금액, 회색 점은 줄어든 금액입니다.

## 화면만 먼저 보기 (인증키 필요 없음)

```bash
cd ~/quant-lab/export_map
uv run exportmap sample
open out/export_map_sample.html
```

숫자는 모양을 보기 위해 만든 **가짜 값**이고, 화면에도 "예시 데이터"라고 표시됩니다.

## 실제 자료로 만들기

### 1. 인증키 받기 (처음 한 번, 무료)

1. [공공데이터포털](https://www.data.go.kr)에 가입하고 로그인합니다.
2. 아래 세 페이지에서 각각 **활용신청**을 누릅니다. 개발 단계는 자동 승인이고, 인증키는 세 곳 모두 같습니다.
   - [품목별 수출입실적](https://www.data.go.kr/data/15101609/openapi.do)
   - [품목별 국가별 수출입실적](https://www.data.go.kr/data/15100475/openapi.do)
   - [시군구별 품목별 수출입실적](https://www.data.go.kr/data/15134343/openapi.do)
3. 마이페이지에서 **일반 인증키**를 복사합니다.

### 2. 인증키 넣기

```bash
cd ~/quant-lab/export_map
cp .env.example .env
open -e .env
```

`DATA_GO_KR_KEY=` 뒤에 붙여넣고 저장합니다. `.env`는 비밀번호 같은 값을 코드 밖에 두는 파일이고 git에 올라가지 않습니다.
`.env` 대신 환경변수 `DATA_GO_KR_KEY`로 넣어도 됩니다.

### 3. 받기

```bash
uv run exportmap update
open out/export_map.html
```

- 약 10,800번 호출합니다. 하루 한도는 API마다 10,000번입니다.
- 중간에 멈추면 같은 명령을 다시 실행하세요. 이미 받은 자료는 건너뜁니다.
- 관세청은 매월 15일경 전월 자료를 올립니다. 그 뒤에 다시 실행하면 새 달이 추가됩니다.

## 숫자를 읽을 때 주의할 점

- **"전체"는 고른 품목 83개의 합계입니다.** 우리나라 전체 수출액이 아닙니다.
- 지역은 수출신고서에 적힌 **제조장소 우편번호** 기준입니다. 본사 위치가 아닙니다.
- 최근 달은 나중에 조금씩 정정됩니다.
- 2026년 7월 행정구역 개편 전후를 비교하려고 인천 중구·동구·제물포구·영종구를 "중·동구권", 서구·서해구·검단구를 "서구권"으로 묶었습니다.
- 받은 뒤에 나라별·지역별 합계를 전체와 비교합니다. 크게 어긋나면(단위가 바뀐 경우 등) 화면을 만들지 않고 멈춥니다.

## 품목이나 나라 바꾸기

`exportmap/config/industries.json`과 `countries.json`만 고치면 됩니다. 시군구 API가 6자리 코드만 받으므로 품목은 HS 6자리로 적습니다.

## 테스트

```bash
uv run pytest
```

네트워크와 인증키 없이 돌아갑니다.

## 출처

- 수출 통계: 관세청 (공공데이터포털)
- 시군구 경계: 통계청 SGIS(공공누리 1유형)를 가공한 [vuski/admdongkor](https://github.com/vuski/admdongkor) 2026-10-01판(CC BY 4.0)을 시군구로 합치고 단순화
- 세계 지도: Natural Earth, [world-atlas](https://github.com/topojson/world-atlas)
- 그리기: [d3-geo·d3-array](https://github.com/d3), [topojson-client](https://github.com/topojson/topojson-client) (ISC)
