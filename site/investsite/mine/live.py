"""실제 자료: FRED(매크로)와 DART(국내 보유 종목 재무). 인터넷과 인증키가 필요하다."""

from __future__ import annotations

import os
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from dotenv import load_dotenv
from qdata import dart
from qdata.config import MissingApiKeyError

from .account import Account
from .fundamentals import fundamentals
from .macro import FRED_IDS
from .strategies import Strategies
from .toss import TossClient

SITE = Path(__file__).resolve().parent.parent.parent
KEYS = [SITE / ".env", SITE.parent / "taq_backtest" / ".env"]   # 토스 키는 site/.env, FRED·DART 키는 taq_backtest/.env


class Fred:
    """12시간마다 한 번만 받는다. 실패한 시리즈는 지난 값을 쓰고, 그것도 없으면 비워 둔다."""

    def __init__(self, get=requests.get):
        self.get, self.rows, self.until = get, {}, 0.0

    def __call__(self) -> dict:
        key = os.environ.get("FRED_API_KEY", "").strip()
        if not key or time.time() < self.until:
            return self.rows
        start, failed = f"{datetime.now(ZoneInfo('America/New_York')) - timedelta(days=800):%Y-%m-%d}", 0
        for sid in FRED_IDS:
            try:
                r = self.get("https://api.stlouisfed.org/fred/series/observations", timeout=30,
                             params={"series_id": sid, "api_key": key, "file_type": "json", "observation_start": start})
                r.raise_for_status()
                self.rows[sid] = [{"date": o["date"], "value": float(o["value"])} for o in r.json()["observations"] if o["value"] != "."]
            except (requests.RequestException, ValueError, KeyError) as e:   # 오류 글에 키가 든 주소가 있어 종류만 적는다
                failed += 1
                print(f"[매크로] {sid} 를 받지 못했습니다({type(e).__name__}).")
        self.until = time.time() + (600 if failed else 12 * 3600)
        return self.rows


class Dart:
    """보유 종목의 최근 재무제표. 받은 보고서는 data_pipeline 저장소에 남아 다음부터는 새 보고서만 받는다."""

    def __init__(self):
        self.jobs: dict[str, Future] = {}
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="dart")

    def pending(self) -> bool:
        return any(not j.done() for j in self.jobs.values())

    def _load(self, code: str) -> tuple | None:
        from ..stocks_live import fetch_all_reports, last_closed_day, load_kind, load_prices

        now = datetime.now(ZoneInfo("Asia/Seoul"))
        corps = dart.load_corp_codes()
        corp = corps.loc[corps["stock_code"] == code, "corp_code"]
        if corp.empty and code[-1] != "0":   # 우선주는 같은 회사의 보통주 코드로 찾는다
            corp = corps.loc[corps["stock_code"] == code[:5] + "0", "corp_code"]
        if corp.empty:                       # ETF 처럼 재무제표가 없는 종목
            return None
        years = range(now.year - 4, now.year + 1)
        fin = fetch_all_reports(corp.iloc[0], years, now.date())
        have = {(int(y), r) for y, r in fin[["bsns_year", "report"]].drop_duplicates().itertuples(index=False)}
        counts = [f for f in (dart.fetch_shares(corp.iloc[0], y, r) for y, r in sorted(have) if r in ("H1", "FY")) if not f.empty]
        if not counts:
            return None
        kind = load_kind().set_index("code")
        _, splits = load_prices(code, kind["market"].get(code, ""), f"{years[0]}-01-01", last_closed_day(now))
        return fin, pd.concat(counts, ignore_index=True), splits

    def __call__(self, code: str, price: float) -> dict | None:
        """처음에는 몇 분 걸릴 수 있어 뒤에서 받고, 다 받기 전에는 None 을 준다."""
        job = self.jobs.get(code)
        if job is None:
            self.jobs[code] = self.pool.submit(self._load, code)
            return None
        if not job.done():
            return None
        try:
            got = job.result()
        except (MissingApiKeyError, dart.DartError, requests.RequestException, RuntimeError, ValueError, KeyError) as e:
            print(f"[재무] 한 종목의 재무제표를 받지 못했습니다({type(e).__name__}).")
            self.jobs[code] = Future()          # 이번에 켠 동안은 다시 묻지 않는다
            self.jobs[code].set_result(None)
            return None
        return None if got is None else fundamentals(*got, price)


def live_account(strategies: Strategies) -> Account | None:
    """토스 키가 없으면 None."""
    for f in KEYS:
        load_dotenv(f, override=False)
    cid, secret = os.environ.get("TOSS_CLIENT_ID", "").strip(), os.environ.get("TOSS_CLIENT_SECRET", "").strip()
    if not (cid and secret):
        return None
    return Account(TossClient(cid, secret, os.environ.get("TOSS_ACCOUNT_SEQ", "").strip()), strategies.all, Dart(), Fred())
