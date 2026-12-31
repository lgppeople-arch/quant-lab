import pytest
import requests

from exportmap.customs import ApiError, Client, monthly_by_item, monthly_by_region, parse_items


def xml(rows, code="00", msg="OK"):
    items = "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in r.items()) + "</item>" for r in rows)
    return f"<response><header><resultCode>{code}</resultCode><resultMsg>{msg}</resultMsg></header><body><items>{items}</items></body></response>"


class FakeSession:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        res = requests.Response()
        res.status_code, res._content = a if isinstance(a, tuple) else (200, a.encode())
        return res


def test_parse_items_skips_total_row_and_converts_to_thousand_dollars():
    rows = parse_items(xml([
        {"year": "총계", "hsCd": "-", "expDlr": "999999999"},
        {"year": "2026.11", "hsCd": "854232", "expDlr": "1,500,000"},
        {"year": "2026.10", "hsCd": "854232", "expDlr": " 2000000 "},
    ]))  # fmt: skip
    assert monthly_by_item(rows, "854232") == {"2026-11": 1500, "2026-10": 2000}


def test_parent_and_child_codes_are_not_added_twice():
    child = [{"year": "2026.11", "hsCode": f"85423210{i}0", "expDlr": "1000000"} for i in (1, 3)]
    parent = {"year": "2026.11", "hsCode": "854232", "expDlr": "2000000"}
    assert monthly_by_item(child, "854232") == {"2026-11": 2000}
    assert monthly_by_item([*child, parent], "854232") == {"2026-11": 2000}


def test_regions_are_merged_and_unknown_names_are_reported():
    rows = [
        {"priodTitle": "2026.11", "sggNm": "경기도 수원시 영통구", "expUsdAmt": "10"},
        {"priodTitle": "2026.11", "sggNm": "경기도 수원시 권선구", "expUsdAmt": "1,005"},
        {"priodTitle": "2026.11", "sggNm": "이상한 곳", "expUsdAmt": "7"},
        {"priodTitle": "총계", "sggNm": "경기도 수원시", "expUsdAmt": "99999"},
    ]
    assert monthly_by_region(rows) == ({("경기 수원시", "2026-11"): 1015}, {"이상한 곳": 7})


def test_no_data_is_empty_and_errors_raise():
    assert parse_items(xml([], "03", "NODATA")) == []
    with pytest.raises(ApiError) as e:
        parse_items("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
    assert e.value.code == "30"
    with pytest.raises(ApiError):
        parse_items("Unexpected errors")


def test_encoded_key_is_decoded_once_and_params_follow_each_api():
    s = FakeSession(xml([]), xml([]))
    c = Client("ab%2Fcd%3D%3D", min_interval=0, session=s)
    c.fetch("country", "202512", "202611", "854232", "US")
    c.fetch("sgg", "202512", "202611", "854232", "41")
    assert s.calls[0][1] == {"serviceKey": "ab/cd==", "strtYymm": "202512", "endYymm": "202611", "hsSgn": "854232", "cntyCd": "US"}
    assert s.calls[1][1]["HsSgn"] == "854232" and s.calls[1][1]["sidoCd"] == "41"


def test_retries_then_succeeds():
    s = FakeSession(requests.ConnectTimeout("x"), xml([], "23", "TOO FAST"), xml([{"year": "2026.11"}]))
    assert Client("k", min_interval=0, session=s).fetch("world", "202611", "202611", "854232") == [{"year": "2026.11"}]


@pytest.mark.parametrize("answer", [requests.ConnectionError("https://x/?serviceKey=SECRETKEY"), (401, b"Unauthorized"), (500, b"oops")])
def test_key_never_appears_in_error(answer):
    with pytest.raises(ApiError) as e:
        Client("SECRETKEY", min_interval=0, session=FakeSession(*[answer] * 4)).fetch("world", "202611", "202611", "1")
    chain = str(e.value) + str(e.value.__cause__)
    assert "SECRETKEY" not in chain


def test_quota_message_is_not_retried():
    s = FakeSession(xml([], "22", "LIMIT"))
    with pytest.raises(ApiError, match="내일"):
        Client("k", min_interval=0, session=s).fetch("world", "202611", "202611", "1")
    assert len(s.calls) == 1
