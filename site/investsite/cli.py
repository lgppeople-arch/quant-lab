"""명령줄 도구.

    uv run investsite sample                 # 가짜 데이터로 화면만 보기 (네트워크 불필요)
    uv run --extra live investsite update    # 실제 데이터로 오늘 화면 만들기 (Mac 에서)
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
from .payload import build_payload
from .record import append_signal

PROJECT_DIR = Path(__file__).resolve().parent.parent
LOG = PROJECT_DIR / "data" / "signal_log.csv"


def last_closed_end(now: datetime) -> str:
    """받을 마지막 날의 다음 날(yfinance 의 end 는 그날을 포함하지 않는다).
    뉴욕이 아직 장중이면 오늘 값은 종가가 아니므로 어제까지만 받는다."""
    ny = now.astimezone(ZoneInfo("America/New_York"))
    closed = ny.hour >= 17
    return f"{(ny + timedelta(days=1 if closed else 0)):%Y-%m-%d}"


def write_outputs(payload: dict, name: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    page = out_dir / f"{name}.html"
    page.write_text(build_html(payload), encoding="utf-8")
    return page


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="investsite", description="시장 신호등과 성적표 화면 만들기")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("sample", help="가짜 데이터로 화면만 만든다")
    u = sub.add_parser("update", help="실제 데이터를 받아 화면을 만들고 오늘 신호를 기록한다")
    u.add_argument("--end", default=None, help="이 날짜 전날까지만 계산(리포트와 대조할 때). 신호는 기록하지 않는다")
    p.add_argument("--out", type=Path, default=PROJECT_DIR / "out", help="저장 폴더")
    args = p.parse_args(argv)

    cfg = load_config()
    now = datetime.now().astimezone()
    if args.command == "sample":
        from taq.data import synthetic_market

        data, log, name = synthetic_market(), None, "site_sample"
    else:
        from taq.live import load_live

        data = load_live("2005-01-01", args.end or last_closed_end(now))
        log, name = None, "site_check" if args.end else "site"
        if not args.end:
            taq = run_version(data, cfg, "improved")
            log = append_signal(LOG, taq.target, taq.diag["score"], now)

    payload = build_payload(data, cfg, f"{now:%Y-%m-%d %H:%M}", log)
    page = write_outputs(payload, name, args.out)
    print(f"[데이터] {payload['source']}  {payload['start']} ~ {payload['end']}")
    for k, m in payload["summary"].items():
        print(f"  {k:8s} 연수익률 {m['CAGR']:.1%}  최대낙폭 {m['MDD']:.1%}")
    print(f"[신호] {payload['end']} 종가 기준 QQQ 비중 {payload['weight'][-1]:.0%}, 경고 {payload['score'][-1]:g}점")
    for sig in payload["signals"]:
        if sig["late"]:
            print(f"[주의] {sig['name']} 자료는 {sig['late']}부터 있습니다. 그 전에는 경고가 없던 것으로 계산됐습니다.")
    print(f"[화면] {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
