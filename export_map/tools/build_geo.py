"""지도 경계 파일(exportmap/web/korea.json)을 다시 만든다. 평소에는 돌릴 필요가 없다.

행정구역이 또 바뀌면 https://github.com/vuski/admdongkor 의 최신 geojson 을 받아서:
    uv run python tools/build_geo.py 받은파일.geojson
Node.js 의 npx 로 mapshaper 를 실행한다.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from exportmap.regions import region_id

OUT = Path(__file__).parents[1] / "exportmap" / "web" / "korea.json"


def main(src: str) -> None:
    geo = json.loads(Path(src).read_text(encoding="utf-8"))
    for f in geo["features"]:
        p = f["properties"]
        rid = region_id(f"{p['sidonm']} {p['sggnm']}")
        if rid is None:
            raise SystemExit(f"지역 이름을 해석하지 못했습니다: {p}")
        f["properties"] = {"id": rid}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sgg.json"
        path.write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")
        mapshaper = os.environ.get("MAPSHAPER", "npx --yes mapshaper").split()
        subprocess.run(
            [*mapshaper, str(path), "-dissolve", "id", "-simplify", "2.5%", "keep-shapes",
             "-filter-islands", "min-area=4km2", "-o", str(OUT), "format=topojson", "quantization=8000", "force"],
            check=True,
        )  # fmt: skip


if __name__ == "__main__":
    main(sys.argv[1])
