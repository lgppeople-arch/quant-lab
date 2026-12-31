"""명령: exportmap sample | exportmap update"""

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .build import build_html
from .collect import CheckError, check, collect, latest_month
from .customs import ApiError, Client
from .sample import make_sample

ROOT = Path.cwd()


def _today() -> dt.date:
    return dt.datetime.now().astimezone().date()


def _write(data: dict, sample: bool, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(data, sample, _today().isoformat()), encoding="utf-8")
    print(f"완성: {out} ({out.stat().st_size / 1e6:.1f}MB). 더블클릭하면 브라우저에서 열립니다.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="exportmap", description="한국 수출 지도 만들기")
    ap.add_argument("command", choices=["sample", "update"], help="sample: 가짜 자료로 화면만, update: 실제 자료 받기")
    args = ap.parse_args(argv)
    if args.command == "sample":
        _write(make_sample(), True, ROOT / "out" / "export_map_sample.html")
        return 0
    load_dotenv(ROOT / ".env")
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        print("DATA_GO_KR_KEY 가 없습니다. README의 '인증키 받기'를 먼저 해 주세요.", file=sys.stderr)
        return 2
    client = Client(key)
    try:
        base = latest_month(client, _today())
        data = collect(client, base, ROOT / "data" / "cache")
        notes = check(data)
    except (ApiError, CheckError) as e:
        print(f"멈췄습니다: {e}", file=sys.stderr)
        return 1
    (ROOT / "data" / f"export_{base}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print("\n".join(["점검 결과", *(f"- {n}" for n in notes)]))
    _write(data, False, ROOT / "out" / "export_map.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
