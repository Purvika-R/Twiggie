"""Idempotent seed script for Twiggy Genie dataset (R001-R120, D0001-D3000)."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import Dish, Restaurant


def resolve_dataset_dir(explicit: str | None = None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(Path(settings.dataset_dir))
    base = Path(__file__).resolve().parent.parent
    candidates.extend([
        base.parent / "twiggy_genie_v1" / "twiggy_genie_v1",
        base.parent / "twiggy_genie_v1",
        base / "twiggy_genie_v1",
    ])
    for path in candidates:
        if (path / "restaurants.json").exists() and (path / "dishes.json").exists():
            return path
    raise FileNotFoundError(
        f"Could not locate restaurants.json and dishes.json. Checked: {[str(c) for c in candidates]}"
    )


def seed_database(db: Session, dataset_dir: str | None = None) -> tuple[int, int]:
    ds_dir = resolve_dataset_dir(dataset_dir)
    restaurants_data = json.loads((ds_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((ds_dir / "dishes.json").read_text(encoding="utf-8"))

    existing_r = {r.id: r for r in db.query(Restaurant).all()}
    for item in restaurants_data:
        r = existing_r.get(item["id"])
        if r is None:
            db.add(Restaurant(
                id=item["id"],
                name=item["name"],
                city=item["city"],
                cuisine=item["cuisine"],
                description=item.get("description", ""),
                lat=float(item["lat"]),
                lng=float(item["lng"]),
                rating=float(item["rating"]),
                open_hours=item.get("open_hours", "10:00-23:00"),
                is_open=bool(item.get("is_open", True)),
                price_band=int(item.get("price_band", 2)),
            ))
        else:
            r.name = item["name"]
            r.city = item["city"]
            r.cuisine = item["cuisine"]
            r.description = item.get("description", "")
            r.lat = float(item["lat"])
            r.lng = float(item["lng"])
            r.rating = float(item["rating"])
            r.open_hours = item.get("open_hours", "10:00-23:00")
            r.is_open = bool(item.get("is_open", True))
            r.price_band = int(item.get("price_band", 2))
    db.flush()

    existing_d = {d.id: d for d in db.query(Dish).all()}
    for item in dishes_data:
        d = existing_d.get(item["id"])
        if d is None:
            db.add(Dish(
                id=item["id"],
                restaurant_id=item["restaurant_id"],
                name=item["name"],
                veg_type=item["veg_type"],
                jain_friendly=bool(item.get("jain_friendly", False)),
                spice_level=int(item.get("spice_level", 2)),
                allergens=list(item.get("allergens", [])),
                price=int(item["price"]),
                prep_minutes=int(item["prep_minutes"]),
                rating=float(item["rating"]),
            ))
        else:
            d.restaurant_id = item["restaurant_id"]
            d.name = item["name"]
            d.veg_type = item["veg_type"]
            d.jain_friendly = bool(item.get("jain_friendly", False))
            d.spice_level = int(item.get("spice_level", 2))
            d.allergens = list(item.get("allergens", []))
            d.price = int(item["price"])
            d.prep_minutes = int(item["prep_minutes"])
            d.rating = float(item["rating"])

    db.commit()
    return len(restaurants_data), len(dishes_data)


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        r_count, d_count = seed_database(db)
        print(f"Seeded {r_count} restaurants and {d_count} dishes successfully.")


if __name__ == "__main__":
    main()
