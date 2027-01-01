"""명령줄 도구.

    uv run investsite sample                 # 가짜 데이터로 화면만 보기 (네트워크 불필요)
    uv run --extra live investsite update    # 실제 데이터로 오늘 화면 만들기 (Mac 에서)
    uv run --extra live investsite screen    # 전체 종목의 재무 숫자 받기 (분기에 한 번, 처음에는 30분쯤)
    uv run --extra live investsite serve     # 화면을 열고 '내 투자'까지 보기 (Mac 에서, 토스 키 필요)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from taq.analysis import run_version
from taq.config import load_config

from .build import build_html
from .industry import industry_note, industry_payload, load_industry
from .payload import build_payload
from .record import append_signal
from .stocks import load_stock_config, stocks_payload

PROJECT_DIR = Path(__file__).resolve().parent.parent
LOG = PROJECT_DIR / "data" / "signal_log.csv"
PLANS = PROJECT_DIR / "data" / "strategies.json"


def last_closed_end(now: datetime) -> str:
    """받을 마지막 날의 다음 날(yfinance 의 end 는 그날을 포함하지 않는다).
    뉴욕이 아직 장중이면 오늘 값은 종가가 아니므로 어제까지만 받는다."""
    ny = now.astimezone(ZoneInfo("America/New_York"))
    closed = ny.hour >= 17
    return f"{(ny + timedelta(days=1 if closed else 0)):%Y-%m-%d}"


def build_stocks(now: datetime) -> dict:
    """종목 화면 데이터. 실패해도 시장 화면은 나와야 하므로 이유만 남기고 넘어간다.
    오류 글에 인증키가 든 주소가 섞일 수 있어 종류만 출력한다."""
    import requests
    from qdata.config import MissingApiKeyError
    from qdata.dart import DartError

    from .stocks_live import load_stocks

    cfg = load_stock_config()
    try:
        return stocks_payload(load_stocks(cfg, now), cfg, sample=False)
    except MissingApiKeyError:
        why = "DART_API_KEY 가 없습니다. taq_backtest/.env 에 적어 주세요."
    except (requests.RequestException, DartError, RuntimeError, ValueError) as e:
        why = f"종목 자료를 받지 못했습니다({type(e).__name__}). 잠시 뒤 다시 실행해 주세요."
    print(f"[주의] {why}")
    return {"error": why}


def print_stocks(stocks: dict) -> None:
    pct = lambda v: "계산 안 함" if v is None else f"{v:+.1%}"
    for s in stocks.get("items", []):
        if "error" in s:
            print(f"  {s['name']}: {s['error']}")
            continue
        same = sum(c["same"] for c in s["checks"])
        print(f"  {s['name']}: {s['price']:,.0f}원, 주가에 담긴 성장률 {pct(s['implied']['ttm'])}(최근 4분기 기준) / {pct(s['implied']['avg'])}(3년 평균 기준), "
              f"체력 {'없음' if s['health'] is None else s['health']['total']}, DART 대조 {same}/{len(s['checks'])}")


def write_outputs(payload: dict, name: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    page = out_dir / f"{name}.html"
    page.write_text(build_html(payload), encoding="utf-8")
    return page


def serve(out_dir: Path, port: int, browser: bool) -> int:
    """오늘 화면이 없으면 먼저 만들고, 이 PC 안에서만 열리는 서버로 보여 준다. 계좌 값은 파일로 쓰지 않는다."""
    import webbrowser

    from .mine.live import live_account
    from .mine.strategies import Strategies
    from .server import make_server

    page = out_dir / "site.html"
    today = datetime.now().astimezone().date()
    code = max(f.stat().st_mtime for f in Path(__file__).parent.rglob("*") if f.suffix in (".py", ".js", ".html"))
    made = page.stat().st_mtime if page.exists() else 0
    if made < code or datetime.fromtimestamp(made).astimezone().date() != today:   # 오늘 것이 아니거나 그 뒤에 코드가 바뀌었으면
        print("[준비] 화면을 새로 만듭니다. 1분쯤 걸립니다.")
        try:
            main(["--out", str(out_dir), "update"])
        except (Exception, SystemExit) as e:  # 새로 못 만들면 지난 화면이라도 연다
            if not page.exists():
                raise
            print(f"[주의] 새 화면을 만들지 못해 지난번 화면을 엽니다({type(e).__name__}).")
    plans = Strategies(PLANS)
    server = make_server(page, live_account(plans), plans, port)
    url = f"http://127.0.0.1:{server.server_port}/#mine"
    print(f"[열림] {url}  (이 창을 닫으면 꺼집니다)")
    if browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[닫힘]")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="investsite", description="시장 신호등과 성적표 화면 만들기")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("sample", help="가짜 데이터로 화면만 만든다")
    u = sub.add_parser("update", help="실제 데이터를 받아 화면을 만들고 오늘 신호를 기록한다")
    u.add_argument("--end", default=None, help="이 날짜 전날까지만 계산(리포트와 대조할 때). 신호는 기록하지 않는다")
    sub.add_parser("screen", help="종목 찾기에 쓸 전체 상장사의 재무와 업종을 받는다. 분기 실적이 나온 뒤 한 번")
    v = sub.add_parser("serve", help="화면을 열고 토스 계좌로 '내 투자'를 채운다. 이 PC 안에서만 열린다")
    v.add_argument("--port", type=int, default=8787)
    v.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않는다")
    p.add_argument("--out", type=Path, default=PROJECT_DIR / "out", help="저장 폴더")
    args = p.parse_args(argv)

    if args.command == "serve":
        return serve(args.out, args.port, not args.no_browser)

    now = datetime.now().astimezone()
    if args.command == "screen":
        from .screen_live import collect

        collect(now)
        return 0

    cfg = load_config()
    mine = {"local": True}   # 실제 계좌 값은 화면 파일에 넣지 않는다. serve 로 열었을 때만 그 자리에서 받아 온다
    if args.command == "sample":
        from taq.data import synthetic_market

        from exportmap.sample import make_sample

        from .mine.sample import sample_account
        from .screen_sample import sample_screen
        from .stocks_sample import sample_stocks

        data, log, name = synthetic_market(), None, "site_sample"
        stocks, mine = stocks_payload(sample_stocks(), load_stock_config(), sample=True), sample_account()
        industry = industry_payload(make_sample(), sample=True, made_on=f"{now:%Y-%m-%d}")
        screen = sample_screen()
    else:
        from taq.live import load_live

        from .screen_live import load_screen

        data = load_live("2005-01-01", args.end or last_closed_end(now))
        log, name = None, "site_check" if args.end else "site"
        if not args.end:
            taq = run_version(data, cfg, "improved")
            log = append_signal(LOG, taq.target, taq.diag["score"], now)
        stocks = {"error": "대조용 화면에는 종목을 넣지 않습니다."} if args.end else build_stocks(now)
        industry = load_industry()
        screen = {"error": "대조용 화면에는 종목 찾기를 넣지 않습니다."} if args.end else load_screen(now)

    payload = build_payload(data, cfg, f"{now:%Y-%m-%d %H:%M}", log)
    payload["stocks"], payload["mine"] = stocks, mine
    payload["industry"], payload["screen"] = industry, screen
    note = industry_note(industry, now) if args.command != "sample" else None
    if note:
        industry["note"] = note
    page = write_outputs(payload, name, args.out)
    print(f"[데이터] {payload['source']}  {payload['start']} ~ {payload['end']}")
    for k, m in payload["summary"].items():
        print(f"  {k:8s} 연수익률 {m['CAGR']:.1%}  최대낙폭 {m['MDD']:.1%}")
    print(f"[신호] {payload['end']} 종가 기준 QQQ 비중 {payload['weight'][-1]:.0%}, 경고 {payload['score'][-1]:g}점")
    for gap in payload["gaps"]:
        print(f"[주의] {gap}")
    print(f"[수출] {industry.get('error') or industry['months'][-1] + ' 까지' + (', ' + note if note else '')}")
    print(f"[종목 찾기] {screen.get('error') or str(len(screen['rows'])) + '곳'}")
    print("[종목 요약]")
    print_stocks(stocks)
    print(f"[화면] {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
