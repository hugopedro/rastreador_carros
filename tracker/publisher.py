"""Export pipeline artifacts (data/raw_listings.json, data/cars.json) and sync index.html."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .models import RawListing, ScoredCar


def export_json(
    base_dir: Path,
    raw_listings: list[RawListing],
    scored_cars: list[ScoredCar],
    rejected: list[dict],
    max_price: int,
) -> tuple[Path, Path]:
    data_dir = base_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    raw_path = data_dir / "raw_listings.json"
    cars_path = data_dir / "cars.json"

    raw_payload = {
        "updated_at": now_iso,
        "max_price": max_price,
        "total_collected": len(raw_listings),
        "total_rejected": len(rejected),
        "rejected_sample": rejected[:40],
        "listings": [item.to_dict() for item in raw_listings],
    }
    raw_path.write_text(json.dumps(raw_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    cars_payload = {
        "updated_at": now_iso,
        "budget_cap": max_price,
        "total_ranked": len(scored_cars),
        "cars": [car.to_frontend_dict() for car in scored_cars],
    }
    cars_path.write_text(json.dumps(cars_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return raw_path, cars_path


def sync_embedded_html_data(html_path: Path, cars: list[dict]) -> bool:
    """Update the fallback CARS array inside index.html between data markers."""
    if not html_path.exists():
        return False

    content = html_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(/\* CARS_DATA_START \*/).*?(/\* CARS_DATA_END \*/)",
        re.S,
    )
    if not pattern.search(content):
        return False

    serialized = json.dumps(cars, ensure_ascii=False, indent=6)
    replacement = f"/* CARS_DATA_START */\n    const FALLBACK_CARS = {serialized};\n    /* CARS_DATA_END */"
    updated = pattern.sub(lambda _: replacement, content, count=1)
    html_path.write_text(updated, encoding="utf-8")
    return True
