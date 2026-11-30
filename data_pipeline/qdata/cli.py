"""명령줄 도구.

    uv run qdata value 005930              # 회사 요약 표 (DART·KRX 키 필요)
    uv run qdata value --sample            # 합성 샘플로 (네트워크 불필요)
    uv run qdata collect dart 005930 --years 2019-2024 --reports FY,Q1,H1,Q3
    uv run qdata collect krx 005930 --start 2015-01-01
    uv run qdata collect ecos --start 2010-01-01
    uv run qdata collect fred --start 2000-01-01
"""

from __future__ import annotations

import argparse
import sys

import pandas as pd

from . import dart, ecos, fred, krx
from .valuation import ValuationReport, value_company

EOK = 1e8  # 1억


def _won_eok(x: float) -> str:
    return "-" if pd.isna(x) else f"{x / EOK:,.0f}"


def _pct(x: float) -> str:
    return "-" if pd.isna(x) else f"{x:.1%}"


def _num(x: float, digits: int = 1) -> str:
    return "-" if pd.isna(x) else f"{x:,.{digits}f}"


def format_report(rep: ValuationReport) -> str:
    out: list[str] = []
    line = "=" * 72
    out.append(line)
    out.append(f" {rep.corp_name} ({rep.stock_code})  밸류에이션 요약   기준일 {rep.as_of:%Y-%m-%d}")
    if rep.sample:
        out.append(" ※ 합성 샘플 데이터입니다. 실제 회사·실제 숫자가 아닙니다.")
    out.append(line)

    out.append("\n[1] DCF 가정")
    a = rep.assumptions.copy()
    a["값"] = [
        _won_eok(v) + " 억원" if "(원)" in k else (f"{v:,.0f}" if k == "주식수" else _pct(v))
        for k, v in zip(a["항목"], a["값"])
    ]
    out.append(a.to_string(index=False))

    out.append("\n[2] 추정 현금흐름 (단위: 억원)")
    p = rep.dcf.projection.copy()
    show = pd.DataFrame(index=p.index)
    for col in ["매출", "EBIT", "NOPAT", "감가상각", "Capex", "순운전자본증가", "FCFF", "PV(FCFF)"]:
        show[col] = p[col].map(_won_eok)
    show.insert(1, "성장률", p["성장률"].map(_pct))
    out.append(show.to_string())

    out.append("\n[3] DCF 결과")
    d = rep.dcf
    rows = [
        ("PV(FCFF 합계)", _won_eok(d.pv_fcff) + " 억원"),
        ("PV(잔존가치)", _won_eok(d.pv_terminal) + f" 억원  (EV 대비 {_pct(d.terminal_share)})"),
        ("기업가치(EV)", _won_eok(d.enterprise_value) + " 억원"),
        ("(-) 순차입금", _won_eok(d.net_debt) + " 억원"),
        ("주주가치", _won_eok(d.equity_value) + " 억원"),
        ("주당가치", f"{d.per_share:,.0f} 원"),
        ("현재 주가", f"{rep.price:,.0f} 원"),
        ("상승여력", _pct(rep.upside)),
    ]
    out.append(pd.DataFrame(rows, columns=["항목", "값"]).to_string(index=False))

    out.append("\n[4] 주당가치 민감도 (원)  행=WACC, 열=영구성장률")
    s = rep.sensitivity.copy()
    s.index = [_pct(w) for w in s.index]
    s.columns = [_pct(g) for g in s.columns]
    out.append(s.map(lambda v: _num(v, 0)).to_string())

    out.append("\n[5] 상대가치 밴드 (최근 5년, 적자 등 음수 구간 제외)")
    b = rep.bands.copy()
    for col in ["최저", "중앙", "최고", "현재"]:
        b[col] = b[col].map(lambda v: _num(v, 2))
    b["백분위"] = b["백분위"].map(_pct)
    b["밴드위치"] = b["밴드위치"].map(_pct)
    b["관측수"] = b["관측수"].astype(int)
    out.append(b.to_string())
    out.append("  백분위 = 과거 중 현재 이하였던 날의 비율, 밴드위치 = (현재-최저)/(최고-최저)")
    out.append(line)
    return "\n".join(out)


def _years(text: str) -> list[int]:
    if "-" in text:
        a, b = text.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(y) for y in text.split(",")]


def cmd_value(args: argparse.Namespace) -> int:
    overrides = {k: getattr(args, k) for k in ("wacc", "g", "growth", "margin", "tax", "capex", "da", "nwc")}
    overrides["years"] = args.years
    rep = value_company(args.code or "", sample=args.sample, overrides=overrides, as_of=args.as_of)
    print(format_report(rep))
    return 0


def cmd_collect(args: argparse.Namespace) -> int:
    if args.source == "dart":
        if not args.code:
            raise SystemExit("종목코드를 넣어 주세요. 예: qdata collect dart 005930")
        years = _years(args.years) if args.years else dart.default_years(5)
        df = dart.fetch_financials_range(args.code, years, args.reports.split(","), args.fs)
        print(f"DART {args.code}: {len(df):,}행, 보고서 {df[['bsns_year', 'report']].drop_duplicates().shape[0]}개")
    elif args.source == "krx":
        if not args.code:
            raise SystemExit("종목코드를 넣어 주세요. 예: qdata collect krx 005930")
        df = krx.fetch_daily(args.code, args.start, args.end)
        print(f"KRX {args.code}: {len(df):,}행 ({df['date'].min():%Y-%m-%d} ~ {df['date'].max():%Y-%m-%d})" if len(df) else "KRX: 데이터 없음")
    else:
        mod = ecos if args.source == "ecos" else fred
        for name, df in mod.fetch_all(args.start, args.end).items():
            span = f"{df['date'].min():%Y-%m-%d} ~ {df['date'].max():%Y-%m-%d}" if len(df) else "데이터 없음"
            print(f"{args.source.upper()} {name}: {len(df):,}행 ({span})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qdata", description="데이터 수집·밸류에이션")
    sub = p.add_subparsers(dest="command", required=True)

    v = sub.add_parser("value", help="회사 코드로 밸류에이션 요약 표 출력")
    v.add_argument("code", nargs="?", help="종목코드 6자리 (예: 005930)")
    v.add_argument("--sample", action="store_true", help="합성 샘플 데이터 사용(네트워크 불필요)")
    v.add_argument("--as-of", help="기준일 YYYY-MM-DD (기본: 마지막 거래일)")
    v.add_argument("--wacc", type=float, help="WACC (예: 0.085)")
    v.add_argument("--g", type=float, help="영구성장률 (예: 0.01)")
    v.add_argument("--growth", type=float, help="매출 성장률 (기본: 최근 3년 CAGR)")
    v.add_argument("--margin", type=float, help="영업이익률 (기본: 최근 3년 평균)")
    v.add_argument("--tax", type=float, help="법인세율 (기본: 최근 3년 유효세율)")
    v.add_argument("--capex", type=float, help="Capex/매출 (기본: 최근 3년 평균)")
    v.add_argument("--da", type=float, help="감가상각/매출 (기본: 최근 3년 평균)")
    v.add_argument("--nwc", type=float, help="순운전자본/매출 (기본: 최근 연도)")
    v.add_argument("--years", type=int, default=5, help="추정 기간(년)")
    v.set_defaults(func=cmd_value)

    c = sub.add_parser("collect", help="데이터 수집(캐시에 저장)")
    c.add_argument("source", choices=["dart", "krx", "ecos", "fred"])
    c.add_argument("code", nargs="?", help="종목코드 (dart, krx)")
    c.add_argument("--start", default="2010-01-01")
    c.add_argument("--end", default=None)
    c.add_argument("--years", help="DART 사업연도. 예: 2019-2024 또는 2022,2023")
    c.add_argument("--reports", default="FY", help="FY,Q1,H1,Q3 중 쉼표로")
    c.add_argument("--fs", default="CFS", choices=["CFS", "OFS"], help="CFS=연결, OFS=별도")
    c.set_defaults(func=cmd_collect)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "value" and not args.sample and not args.code:
        raise SystemExit("종목코드를 넣거나 --sample 을 붙여 주세요. 예: qdata value 005930")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
