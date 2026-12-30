"""'내 투자': 계산, 조회 창구, 저장, 서버 문단속. 네트워크 없이 돈다."""

import http.client
import json
import re
import threading
import time
from pathlib import Path

import pandas as pd
import pytest

from investsite import cli
from investsite.mine import board, macro
from investsite.mine import indicators as ind
from investsite.mine.account import Account, history, portfolio
from investsite.mine.fundamentals import PARENT_INCOME, fundamentals, tag_parent_income
from investsite.mine.sample import SampleClient, sample_account, sample_fred, walk
from investsite.mine.strategies import Strategies, clean
from investsite.mine.toss import TossClient, TossError
from investsite.server import make_server
from investsite.stocks_sample import sample_stocks

PKG = Path(cli.__file__).parent
CLOSE = [c["close"] for c in walk("시험", 300, 100.0, 0.0)]


# ---------------------------------------------------------------- 지표: pandas 로 따로 계산한 값과 비교
def test_moving_average_and_bollinger_match_pandas():
    s = pd.Series(CLOSE)
    assert ind.sma(CLOSE, 20)[-1] == pytest.approx(s.rolling(20).mean().iloc[-1])
    sd = s.rolling(20).std(ddof=0).iloc[-1]
    assert ind.bollinger(CLOSE)["lower"][-1] == pytest.approx(s.rolling(20).mean().iloc[-1] - 2 * sd)


def test_rsi_matches_pandas_wilder():
    d = pd.Series(CLOSE).diff().dropna()
    up, down = d.clip(lower=0), -d.clip(upper=0)

    def wilder(x):
        seeded = pd.concat([pd.Series([x.iloc[:14].mean()]), x.iloc[14:]], ignore_index=True)
        return seeded.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
    assert ind.rsi(CLOSE)[-1] == pytest.approx(100 - 100 / (1 + wilder(up) / wilder(down)))


def test_indicators_do_not_use_future_prices():
    full, part = ind.rsi(CLOSE), ind.rsi(CLOSE[:200])
    assert part[-1] == pytest.approx(full[199])
    assert ind.macd(CLOSE[:200])["hist"][-1] == pytest.approx(ind.macd(CLOSE)["hist"][199])


# ---------------------------------------------------------------- 규칙
def stats(**kw):
    return {"last": 60.0, "fromHigh52": -0.4, "rsi": 30, "vsMa200": -0.2, "percentB": 0.1, "divergence": None, **kw}


def test_board_actions():
    falling, rising = {"macdHist": [-1, -2, -3], "ma20": [70]}, {"macdHist": [-3, -2, -1], "ma20": [70]}
    ev = lambda s, series: board.evaluate(s, series, None, None, {"weight": 0.1}, None)
    assert (ev(stats(), falling)["action"]["code"], ev(stats(), falling)["dipScore"]) == ("wait", 5)
    assert ev(stats(), rising)["action"]["code"] == "buy"
    assert ev(stats(rsi=75), rising)["action"]["code"] == "hot"
    assert ev(stats(fromHigh52=-0.05, rsi=50, vsMa200=0.1, percentB=0.5), falling)["action"]["code"] == "hold"
    assert board.evaluate(stats(), rising, None, None, {"weight": 0.3}, None)["overWeight"]


def test_missing_numbers_are_not_counted_as_pass_or_fail():
    e = board.evaluate(stats(fromHigh52=None, rsi=None, vsMa200=None, percentB=None), {}, None, None, None, None)
    assert e["dipScore"] == 0 and all(c["ok"] is None for c in e["dips"])
    assert macro.evaluate({}, {}, None)["regime"]["code"] == "na"


# ---------------------------------------------------------------- 금액
def test_portfolio_converts_dollars_and_adds_up():
    p = portfolio(SampleClient().holdings(), 1_400.0)
    assert sum(i["valueKrw"] for i in p["items"]) == pytest.approx(p["totals"]["value"])
    assert sum(i["plKrw"] for i in p["items"]) == pytest.approx(p["totals"]["pl"])
    assert sum(i["weight"] for i in p["items"]) == pytest.approx(1)
    us = next(i for i in p["items"] if i["symbol"] == "XAJA")
    assert us["valueKrw"] == pytest.approx(us["quantity"] * us["lastPrice"] * 1_400)


def test_total_rates_match_the_amounts_shown():
    t = portfolio(SampleClient().holdings(), 1_480.0)["totals"]      # 토스가 비율에 쓴 환율과 다른 환율
    assert t["plRate"] == pytest.approx(t["pl"] / t["purchase"])
    assert t["dailyRate"] == pytest.approx(t["daily"] / (t["value"] - t["daily"]))


def test_parent_income_is_found_without_the_standard_name():
    d = sample_stocks()[0]
    want, fin = fundamentals(d.fin, d.shares, d.splits, 100.0), d.fin.copy()
    hit = fin["account_id"] == PARENT_INCOME
    fin.loc[hit, ["account_id", "account_nm"]] = ["-표준계정코드 미사용-", "지배기업의 소유주"]
    wrong = fin[hit].assign(amount=lambda x: x["amount"] * 3, add_amount=lambda x: x["add_amount"] * 3)   # 이름이 같은 총포괄손익 줄
    minus = fin[hit].set_index(["bsns_year", "report"])
    total = d.fin[(d.fin["account_nm"] == "당기순이익") & d.fin["sj_div"].isin(["IS", "CIS"])].set_index(["bsns_year", "report"])
    rest = minus.assign(account_nm="비지배지분", amount=total["amount"] - minus["amount"]).reset_index()
    assert fundamentals(pd.concat([wrong, fin], ignore_index=True), d.shares, d.splits, 100.0)["eps_ttm"] is None   # 맞춰 볼 줄이 없으면 비워 둔다
    got = fundamentals(pd.concat([wrong, fin, rest], ignore_index=True), d.shares, d.splits, 100.0)
    assert want["eps_ttm"] and got["eps_hist"] == want["eps_hist"] and got["eps_ttm"] == want["eps_ttm"]


def test_net_income_is_used_only_when_there_is_no_minority_share():
    d = sample_stocks()[0]
    fin = d.fin[d.fin["account_id"] != PARENT_INCOME]
    get = lambda f: fundamentals(f, d.shares, d.splits, 100.0)["eps_ttm"]
    alone = fin[~fin["account_nm"].str.contains("지배기업 소유주지분")]          # 재무상태표에 지배·비지배 구분이 없는 회사
    minority = alone[alone["account_nm"] == "자본총계"].assign(account_nm="비지배지분", account_id="x", amount=5e9)
    marked = lambda f: (tag_parent_income(f)["account_id"] == PARENT_INCOME).sum()
    assert marked(alone) == len(alone.groupby(["bsns_year", "report"])) and get(alone) is not None
    assert marked(pd.concat([alone, minority], ignore_index=True)) == 0
    kept = tag_parent_income(alone)
    assert (kept["account_nm"] == "당기순이익").sum() == 2 * (alone["account_nm"] == "당기순이익").sum()   # 원래 줄이 남아 있다


def test_history_leaves_out_stocks_without_old_prices():
    days = [f"2026-01-{d:02d}" for d in range(1, 6)]
    row = lambda v: [{"date": d, "close": x} for d, x in zip(days, v, strict=False)]
    items = [{"symbol": "A", "name": "가", "quantity": 2, "currency": "KRW"}, {"symbol": "B", "name": "나", "quantity": 1, "currency": "USD"}]
    h = history(items, {"A": row([10, 11, 12, 13, 15]), "B": row([1, 1, 1, 1, 1])[2:]}, 1_000, {"KR": row([5] * 5), "US": row([4] * 5)})
    assert h["mine"][-1] == pytest.approx(150) and h["left"] == ["나"]


# ---------------------------------------------------------------- 토스 창구
class Reply:
    def __init__(self, body=None, status=200, headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def json(self):
        return self.body


class Session:
    """받은 요청을 적어 두고 정해 둔 답을 차례로 준다."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return Reply({"access_token": f"t{len(self.calls)}", "expires_in": 3600}) if "oauth2" in url else self.replies.pop(0)


def candle(day):
    return {"timestamp": f"{day}T00:00:00+09:00", "openPrice": "1", "highPrice": "2", "lowPrice": "1", "closePrice": "2", "volume": "3"}


def test_candles_follow_pages_and_drop_repeats():
    s = Session(Reply({"result": {"candles": [candle("2026-01-03"), candle("2026-01-02")], "nextBefore": "x"}}),
                Reply({"result": {"candles": [candle("2026-01-02"), candle("2026-01-01")], "nextBefore": None}}))
    assert [c["date"] for c in TossClient("id", "비밀", session=s).candles("900001", 300)] == ["2026-01-01", "2026-01-02", "2026-01-03"]
    assert s.calls[2][2]["params"]["before"] == "x"


def test_expired_token_is_renewed_once_and_limit_is_waited():
    waits, rate = [], Reply({"result": {"midRate": "1400"}})
    s = Session(Reply(status=401), Reply(status=429, headers={"Retry-After": "3"}), rate)
    assert TossClient("id", "비밀", session=s, sleep=waits.append).usd_krw() == 1400
    assert waits == [3] and sum("oauth2" in c[1] for c in s.calls) == 2


def test_errors_do_not_contain_keys():
    with pytest.raises(TossError) as e:
        TossClient("my-id", "my-secret", "12345", session=Session(Reply(status=500))).holdings()
    assert not re.search("my-id|my-secret|12345", str(e.value))


def test_client_can_only_read():
    s = Session(*[Reply({"result": {"records": [], "candles": []}}) for _ in range(6)])
    c = TossClient("id", "비밀", session=s)
    for f in (c.flows, c.credit, c.short, c.market_flows):
        f("900001")
    assert {m for m, u, _ in s.calls if "oauth2" not in u} == {"get"}
    code = "".join(p.read_text(encoding="utf-8") for p in PKG.rglob("*.py"))
    assert "/orders" not in code and "/order" not in code


# ---------------------------------------------------------------- 전략 저장
def test_strategy_round_trip(tmp_path):
    s = Strategies(tmp_path / "data" / "strategies.json")
    s.save("900001", {"thesis": "가", "levels": [{"price": 1, "amount": 2}, {"price": 5, "amount": 1, "done": True}]})
    s.save("XAJA", {"thesis": "나"})
    again = Strategies(s.path).all()
    assert [lv["price"] for lv in again["900001"]["levels"]] == [5, 1] and again["XAJA"]["thesis"] == "나"


@pytest.mark.parametrize("body", [{"levels": [{"price": 0}]}, {"levels": [{"price": "nan"}]}, {"levels": [{"price": 1, "amount": -1}]}, {"levels": [{"price": 1}] * 11}, []])
def test_bad_strategy_is_rejected(body):
    with pytest.raises(ValueError):
        clean(body)


# ---------------------------------------------------------------- 서버
@pytest.fixture
def server(tmp_path):
    page = tmp_path / "site.html"
    page.write_text("<p>화면</p>", encoding="utf-8")
    plans = Strategies(tmp_path / "strategies.json")
    srv = make_server(page, Account(SampleClient(), plans.all, lambda *_: None, sample_fred), plans, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def ask(srv, path, method="GET", body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=60)
    c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
    r = c.getresponse()
    return r.status, r.read().decode()


def test_server_serves_and_saves(server):
    assert server.server_address[0] == "127.0.0.1"
    assert ask(server, "/")[0] == 200
    assert len(json.loads(ask(server, "/api/summary")[1])["items"]) == 7
    assert ask(server, "/api/strategy/900001", "PUT", json.dumps({"thesis": "가"}), Content_Type="application/json")[0] == 200
    assert json.loads(ask(server, "/api/mine")[1])["detail"]["900001"]["plan"]["thesis"] == "가"


def test_server_refuses_other_sites(server):
    assert ask(server, "/api/summary", Host="evil.example")[0] == 403
    assert ask(server, "/api/summary", Origin="https://evil.example")[0] == 403
    assert ask(server, "/api/summary", Sec_Fetch_Site="cross-site")[0] == 403
    put = json.dumps({"thesis": "x"})
    assert ask(server, "/api/strategy/900001", "PUT", put, Content_Type="application/json", Origin="https://evil.example")[0] == 403
    assert ask(server, "/api/strategy/900001", "PUT", put, Content_Type="text/plain")[0] == 400
    assert ask(server, "/api/strategy/..%2F..%2Fx", "PUT", put, Content_Type="application/json")[0] == 400


def test_server_without_key_says_so(tmp_path):
    page = tmp_path / "p.html"
    page.write_text("x")
    srv = make_server(page, None, Strategies(tmp_path / "s.json"), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    status, text = ask(srv, "/api/summary")
    srv.shutdown()
    srv.server_close()
    assert status == 503 and "토스 키" in text


# ---------------------------------------------------------------- 계좌 값이 파일에 남지 않는지
def test_real_page_has_no_account_values(tmp_path, monkeypatch):
    """실제 화면 파일(update)에는 '내 투자' 자리 표시만 있고 계좌를 부르지도 않는다."""
    import taq.live
    from taq.data import synthetic_market

    monkeypatch.setattr(taq.live, "load_live", lambda *a, **k: synthetic_market())
    monkeypatch.setattr(cli, "build_stocks", lambda now: {"error": "시험"})
    monkeypatch.setattr(cli, "LOG", tmp_path / "log.csv")
    monkeypatch.setattr("investsite.mine.live.live_account", lambda *_: pytest.fail("계좌를 부르면 안 된다"))
    cli.main(["--out", str(tmp_path), "update"])
    assert json.loads((tmp_path / "site.json").read_text(encoding="utf-8"))["mine"] == {"local": True}


def test_sample_account_is_fake_and_complete():
    t = time.time()
    d = sample_account()
    assert d["sample"] and {len(x["panel"]["items"]) for x in d["detail"].values()} == {17} and {len(x["gurus"]) for x in d["detail"].values()} == {9}
    assert all(re.fullmatch(r"9000\d\d|X[A-Z]{3}", i["symbol"]) for i in d["items"])
    json.dumps(d, allow_nan=False)
    assert time.time() - t < 60


def test_secrets_are_ignored_by_git():
    site = PKG.parent
    ignored = (site / ".gitignore").read_text().split()
    assert ".env" in ignored and "data/" in ignored
    for line in (site / ".env.example").read_text(encoding="utf-8").splitlines():
        assert line.startswith("#") or not line or line.endswith("=")
