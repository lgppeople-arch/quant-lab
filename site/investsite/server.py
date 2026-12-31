"""이 PC 안에서만 열리는 작은 서버. 만들어 둔 화면에 '내 투자' 자료를 그때그때 넣어 준다.

127.0.0.1 에만 열고, 주소가 이 PC 가 아니거나 다른 사이트에서 온 요청은 거절한다.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .mine.account import Account
from .mine.strategies import Strategies
from .mine.toss import TossError

NO_KEY = "토스 키가 없습니다. site/.env.example 을 site/.env 로 복사하고 키를 적은 뒤 다시 열어 주세요."


def make_server(page: Path, account: Account | None, strategies: Strategies, port: int) -> ThreadingHTTPServer:
    heavy = threading.Lock()   # 전체 계산은 한 번에 하나만

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):   # 접속 기록(종목 코드가 들어간다)을 남기지 않는다
            pass

        def send(self, status: int, body: bytes, kind: str = "application/json; charset=utf-8"):
            self.send_response(status)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def answer(self, make):
            try:
                self.send(200, json.dumps(make(), ensure_ascii=False, allow_nan=False).encode())
            except TossError as e:
                self.send(502, json.dumps({"error": str(e)}, ensure_ascii=False).encode())
            except (ValueError, KeyError, TypeError) as e:
                print(f"[내 투자] 계산하지 못했습니다({type(e).__name__}).")
                self.send(500, json.dumps({"error": f"자료를 계산하지 못했습니다({type(e).__name__})."}, ensure_ascii=False).encode())

        def allowed(self) -> bool:
            here = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in here and (origin is None or origin.removeprefix("http://") in here) and self.headers.get("Sec-Fetch-Site") != "cross-site":
                return True
            self.send(403, b"{}")
            return False

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/" and self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost"):
                return self.send(200, page.read_bytes(), "text/html; charset=utf-8")
            if not self.allowed():
                return None
            if path not in ("/api/summary", "/api/mine"):
                return self.send(404, b"{}")
            if account is None:
                return self.send(503, json.dumps({"error": NO_KEY}, ensure_ascii=False).encode())
            if path == "/api/summary":
                return self.answer(account.summary)
            with heavy:
                return self.answer(account.full)

        def do_PUT(self):
            if not self.allowed():
                return None
            size = self.headers.get("Content-Length", "")
            if not self.path.startswith("/api/strategy/") or self.headers.get("Content-Type") != "application/json" or not size.isdigit() or int(size) > 100_000:
                return self.send(400, b"{}")
            try:
                row = strategies.save(unquote(self.path.removeprefix("/api/strategy/")), json.loads(self.rfile.read(int(size))))
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                text = str(e) if type(e) is ValueError else "입력한 값을 읽지 못했습니다."
                return self.send(400, json.dumps({"error": text}, ensure_ascii=False).encode())
            return self.send(200, json.dumps(row, ensure_ascii=False).encode())

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
