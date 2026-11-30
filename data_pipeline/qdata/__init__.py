"""qdata: 한국·미국 주식 데이터 수집과 밸류에이션 엔진.

자주 쓰는 함수:
    from qdata import dart, krx, ecos, fred
    dart.find_corp_code("005930")             # 종목코드 -> DART 고유번호
    dart.fetch_financials("00126380", 2024)   # 재무제표(긴 표)
    krx.fetch_daily("005930", "2020-01-01", "2024-12-31")
    ecos.fetch_series("ktb_10y", "2015-01-01")
    fred.fetch_series("DGS10", "2000-01-01")

    from qdata.dcf import DCFInputs, run_dcf, sensitivity
    from qdata.relative import band_table
"""

__version__ = "0.1.0"
