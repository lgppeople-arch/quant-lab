"""보여줄 품목과 나라 목록. 바꾸고 싶으면 같은 폴더의 JSON 파일만 고치면 된다."""

import json
from pathlib import Path

_HERE = Path(__file__).parent
INDUSTRIES = json.loads((_HERE / "industries.json").read_text(encoding="utf-8"))
COUNTRIES = json.loads((_HERE / "countries.json").read_text(encoding="utf-8"))
ITEMS = [code for ind in INDUSTRIES for code, _ in ind["items"]]

# 시도 코드. 이름이 바뀐 곳은 새 코드와 옛 코드를 모두 물어보고, 겹치면 먼저 받은 값만 쓴다.
SIDO_CODES = ["11", "26", "27", "28", "12", "29", "46", "30", "31", "36", "41", "51", "42", "43", "44", "52", "45",
              "47", "48", "50"]  # fmt: skip
SIDO_ALIASES = {"12", "29", "46", "51", "42", "52", "45"}
