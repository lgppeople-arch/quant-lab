"""설정 파일(YAML) 읽기. 'improved.ma.consecutive' 같은 점 표기로 값을 바꿀 수 있다."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_DIR / "config" / "default.yaml"


def load_config(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)


def set_path(cfg: dict, dotted: str, value: Any) -> dict:
    """복사본을 만들어 cfg['a']['b'] = value 처럼 바꾼다."""
    out = copy.deepcopy(cfg)
    node = out
    keys = dotted.split(".")
    for k in keys[:-1]:
        node = node[k]
    if keys[-1] not in node:
        raise KeyError(f"설정에 없는 항목: {dotted}")
    node[keys[-1]] = value
    return out


def version_params(cfg: dict, version: str) -> dict:
    """버전(legacy/improved) 신호 파라미터 + 공통 파라미터를 합친다."""
    if version not in ("legacy", "improved"):
        raise ValueError("version 은 legacy 또는 improved")
    return {**copy.deepcopy(cfg["common"]), **copy.deepcopy(cfg[version])}
