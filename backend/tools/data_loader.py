from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[2]


def _load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f'Expected data file at {path}')
    with path.open(encoding='utf-8') as fh:
        return json.load(fh)


@lru_cache
def load_doctor_schedule() -> dict[str, Any]:
    return _load_json(BASE_DIR / 'data' / 'doctor_schedule.json')


@lru_cache
def load_clinic_info() -> list[dict[str, Any]]:
    return _load_json(BASE_DIR / 'data' / 'clinic_info.json')
