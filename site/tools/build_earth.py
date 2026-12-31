"""지구본 바탕 그림 만들기(처음 한 번만). 결과인 investsite/web/earth.webp 가 이미 저장소에 있어 다시 돌릴 일은 거의 없다.

    uv run --no-project --with pillow --with numpy python tools/build_earth.py 낮그림.jpg 밤그림.jpg

- 낮 그림: NASA Blue Marble (Land_ocean_ice_2048.jpg, NASA Goddard Space Flight Center, 저작권 없음)
- 밤 그림: NASA Black Marble (npm three-globe 패키지의 example/img/earth-night.jpg)
위쪽 절반에 땅의 밝기, 아래쪽 절반에 도시 불빛만 흑백으로 담는다. 색은 화면에서 입힌다.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 2048, 1024
load = lambda p: np.asarray(Image.open(p).convert("RGB").resize((W, H), Image.LANCZOS), dtype=float)
day, night = load(sys.argv[1]), load(sys.argv[2])
land = day @ [0.5, 0.4, 0.1]
ice = np.clip((day.min(axis=2) - 170) / 60, 0, 1)      # 눈과 얼음은 새하얗게 튀지 않게 누른다
land = land * (1 - ice) + 90 * ice
light = 255 * np.clip((night[..., 0] - 14 - night[..., 2] * 0.12) / 150, 0, 1) ** 0.6
out = Path(__file__).parent.parent / "investsite" / "web" / "earth.webp"
Image.fromarray(np.vstack([land, light]).clip(0, 255).astype("uint8")).convert("RGB").save(out, quality=58, method=6)
print(out, out.stat().st_size)
