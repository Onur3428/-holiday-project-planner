import re
from pathlib import Path
from statistics import median

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import engine, session_scope
from models import Activity, Base, Destination, Hotel

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
AIRBNB_DIR = DATA_DIR / "airbnb"

# Snapshot FX rates to USD (Dec 2026 baseline; update as needed)
TO_USD_BY_DEST_KEY: dict[tuple[str, str], float] = {
    ("amsterdam", "netherlands"): 1.06735,     # EUR -> USD
    ("bangkok", "thailand"): 0.02922,          # THB -> USD
    ("barcelona", "spain"): 1.06735,           # EUR -> USD
    ("berlin", "germany"): 1.06735,            # EUR -> USD
    ("copenhagen", "denmark"): 0.1428,         # DKK -> USD
    ("istanbul", "turkey"): 0.01945,           # TRY -> USD
    ("london", "united kingdom"): 1.2746,      # GBP -> USD
    ("paris", "france"): 1.06735,              # EUR -> USD
    ("rome", "italy"): 1.06735,                # EUR -> USD
    ("san francisco", "united states"): 1.0,   # USD -> USD
    ("singapore", "singapore"): 0.76769,       # SGD -> USD
    ("tokyo", "japan"): 0.006185,              # JPY -> USD
    ("lyon", "france"): 1.06735,               # EUR -> USD
    ("madrid", "spain"): 1.06735,              # EUR -> USD
    ("venice", "italy"): 1.06735,              # EUR -> USD
    ("cape town", "south africa"): 0.05631,    # ZAR -> USD (~1 / 17.75981)
    ("bristol", "united kingdom"): 1.2746,     # GBP -> USD
    ("brussels", "belgium"): 1.06735,          # EUR -> USD
    ("austin", "united states"): 1.0,          # USD -> USD
    ("mexico city", "mexico"): 0.04970,        # MXN -> USD (~1 / 20.11985)
    ("winnipeg", "canada"): 0.69288,           # CAD -> USD (~1 / 1.44325)
}

# Estimated non-hotel daily spend (USD), matching planner.py's separate hotel_cost
DEFAULT_DAILY_SPEND_USD: dict[tuple[str, str], int] = {
    ("amsterdam", "netherlands"): 139,
    ("bangkok", "thailand"): 45,
    ("barcelona", "spain"): 76,
    ("berlin", "germany"): 95,
    ("copenhagen", "denmark"): 135,
    ("istanbul", "turkey"): 65,
    ("london", "united kingdom"): 130,
    ("paris", "france"): 120,
    ("rome", "italy"): 118,
    ("san francisco", "united states"): 140,
    ("singapore", "singapore"): 110,
    ("tokyo", "japan"): 95,
    ("lyon", "france"): 95,
    ("madrid", "spain"): 88,
    ("venice", "italy"): 125,
    ("cape town", "south africa"): 65,
    ("bristol", "united kingdom"): 105,
    ("brussels", "belgium"): 105,
    ("austin", "united states"): 115,
    ("mexico city", "mexico"): 55,
    ("winnipeg", "canada"): 80,
}

TARGET_CITIES: dict[tuple[str, str], dict[str, int | str]] = {
    ("amsterdam", "netherlands"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 450,
    },
    ("bangkok", "thailand"): {
        "climate": "Tropical",
        "primary_vibe": "Adventure",
        "avg_flight_cost": 850,
    },
    ("barcelona", "spain"): {
        "climate": "Mediterranean",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 500,
    },
    ("berlin", "germany"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 430,
    },
    ("copenhagen", "denmark"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 520,
    },
    ("istanbul", "turkey"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 400,
    },
    ("london", "united kingdom"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 470,
    },
    ("paris", "france"): {
        "climate": "Temperate",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 460,
    },
    ("rome", "italy"): {
        "climate": "Mediterranean",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 480,
    },
    ("san francisco", "united states"): {
        "climate": "Mediterranean",
        "primary_vibe": "Adventure",
        "avg_flight_cost": 820,
    },
    ("singapore", "singapore"): {
        "climate": "Tropical",
        "primary_vibe": "Cultural",
        "avg_flight_cost": 900,
    },
    ("tokyo", "japan"): {
        "climate": "Temperate",
        "primary_vibe": "Adventure",
        "avg_flight_cost": 950,
    },
    ("lyon", "france"): {"climate": "Temperate", "primary_vibe": "Cultural", "avg_flight_cost": 680},
    ("madrid", "spain"): {"climate": "Mediterranean", "primary_vibe": "Cultural", "avg_flight_cost": 650},
    ("venice", "italy"): {"climate": "Mediterranean", "primary_vibe": "Cultural", "avg_flight_cost": 710},
    ("cape town", "south africa"): {"climate": "Mediterranean", "primary_vibe": "Adventure", "avg_flight_cost": 1080},
    ("bristol", "united kingdom"): {"climate": "Temperate", "primary_vibe": "Cultural", "avg_flight_cost": 640},
    ("brussels", "belgium"): {"climate": "Temperate", "primary_vibe": "Cultural", "avg_flight_cost": 660},
    ("austin", "united states"): {"climate": "Subtropical", "primary_vibe": "Adventure", "avg_flight_cost": 520},
    ("mexico city", "mexico"): {"climate": "Temperate", "primary_vibe": "Cultural", "avg_flight_cost": 620},
    ("winnipeg", "canada"): {"climate": "Continental", "primary_vibe": "Adventure", "avg_flight_cost": 740},
}

AIRBNB_FILES: dict[str, tuple[str, str]] = {
    "amsterdam.csv": ("amsterdam", "netherlands"),
    "bangkok.csv": ("bangkok", "thailand"),
    "barcelona.csv": ("barcelona", "spain"),
    "berlin.csv": ("berlin", "germany"),
    "copenhagen.csv": ("copenhagen", "denmark"),
    "istanbul.csv": ("istanbul", "turkey"),
    "london.csv": ("london", "united kingdom"),
    "paris.csv": ("paris", "france"),
    "rome.csv": ("rome", "italy"),
    "sanfrancisco.csv": ("san francisco", "united states"),
    "singapore.csv": ("singapore", "singapore"),
    "tokyo.csv": ("tokyo", "japan"),
    "lyon.csv": ("lyon", "france"),
    "madrid.csv": ("madrid", "spain"),
    "venice.csv": ("venice", "italy"),
    "capetown.csv": ("cape town", "south africa"),
    "bristol.csv": ("bristol", "united kingdom"),
    "brussels.csv": ("brussels", "belgium"),
    "austin.csv": ("austin", "united states"),
    "mexicocity.csv": ("mexico city", "mexico"),
    "winnipeg.csv": ("winnipeg", "canada"),
}

CITY_TO_DEST_KEY: dict[str, tuple[str, str]] = {
    "amsterdam": ("amsterdam", "netherlands"),
    "bangkok": ("bangkok", "thailand"),
    "barcelona": ("barcelona", "spain"),
    "berlin": ("berlin", "germany"),
    "copenhagen": ("copenhagen", "denmark"),
    "istanbul": ("istanbul", "turkey"),
    "london": ("london", "united kingdom"),
    "paris": ("paris", "france"),
    "rome": ("rome", "italy"),
    "san francisco": ("san francisco", "united states"),
    "sanfrancisco": ("san francisco", "united states"),
    "singapore": ("singapore", "singapore"),
    "tokyo": ("tokyo", "japan"),
    "lyon": ("lyon", "france"),
    "madrid": ("madrid", "spain"),
    "venice": ("venice", "italy"),
    "cape town": ("cape town", "south africa"),
    "capetown": ("cape town", "south africa"),
    "bristol": ("bristol", "united kingdom"),
    "brussels": ("brussels", "belgium"),
    "austin": ("austin", "united states"),
    "mexico city": ("mexico city", "mexico"),
    "mexicocity": ("mexico city", "mexico"),
    "winnipeg": ("winnipeg", "canada"),
}


def _norm(value: object) -> str:
    return str(value).strip().lower()


def _norm_country(value: object) -> str:
    cleaned = _norm(value)
    if cleaned.startswith("the "):
        cleaned = cleaned[4:].strip()
    return cleaned


def _dest_key(city: object, country: object) -> tuple[str, str]:
    key = (_norm(city), _norm_country(country))
    aliases = {
        ("san francisco", "united states of america"): ("san francisco", "united states"),
        ("london", "united kingdom of great britain and northern ireland"): ("london", "united kingdom"),
        ("istanbul", "türkiye"): ("istanbul", "turkey"),
        ("istanbul", "turkiye"): ("istanbul", "turkey"),
    }
    return aliases.get(key, key)


def _match_dest_key(article_value: object) -> tuple[str, str] | None:
    raw = _norm(article_value)
    if raw in CITY_TO_DEST_KEY:
        return CITY_TO_DEST_KEY[raw]
    root = raw.split("/", 1)[0].strip()
    return CITY_TO_DEST_KEY.get(root)


def _to_usd(amount: int | float, dest_key: tuple[str, str]) -> int:
    rate = TO_USD_BY_DEST_KEY.get(dest_key, 1.0)
    return max(0, round(float(amount) * rate))


def _parse_int_amount(raw_value: object, default: int = 0) -> int:
    if raw_value is None or pd.isna(raw_value):
        return default
    text = str(raw_value).strip()
    if not text or "free" in text.lower():
        return 0
    match = re.search(r"(\d[\d,]*\.?\d*)", text)
    if not match:
        return default
    cleaned = match.group(1).replace(",", "")
    try:
        return max(0, round(float(cleaned)))
    except ValueError:
        return default


def _parse_hotel_price(raw_price: object) -> int | None:
    if raw_price is None or pd.isna(raw_price):
        return None
    cleaned = re.sub(r"[^0-9.]", "", str(raw_price))
    if not cleaned:
        return None
    try:
        val = round(float(cleaned))
    except ValueError:
        return None
    return val if val > 0 else None


def _estimate_star_rating(room_type: str) -> int:
    rt = room_type.strip().lower()
    if "hotel" in rt:
        return 4
    if "entire" in rt or "private" in rt:
        return 3
    return 2


def seed_destinations(db: Session, csv_path: Path) -> dict[tuple[str, str], Destination]:
    destination_map: dict[tuple[str, str], Destination] = {}

    for existing in db.scalars(select(Destination)).all():
        key = _dest_key(existing.city, existing.country)
        if key not in destination_map:
            destination_map[key] = existing

    if not csv_path.exists():
        raise FileNotFoundError(f"Bulunamadı: {csv_path}")

    df = pd.read_csv(csv_path, sep="^", low_memory=False)
    city_col = "ascii_name" if "ascii_name" in df.columns else "name"
    country_col = "country_name" if "country_name" in df.columns else "country_code"

    if city_col not in df.columns or country_col not in df.columns:
        raise ValueError(
            f"Beklenen şehir/ülke sütunları bulunamadı. Mevcut sütunlar: {list(df.columns[:15])}"
        )

    df = df.dropna(subset=[city_col, country_col]).copy()
    df["_city_key"] = df[city_col].map(_norm)
    df["_country_key"] = df[country_col].map(_norm_country)

    for (city_key, country_key), meta in TARGET_CITIES.items():
        if (city_key, country_key) in destination_map:
            continue

        matched = df[(df["_city_key"] == city_key) & (df["_country_key"] == country_key)]
        if matched.empty:
            matched = df[df["_city_key"] == city_key]

        if matched.empty:
            city_label = city_key.title()
            country_label = country_key.title()
        else:
            first_row = matched.iloc[0]
            city_label = str(first_row[city_col]).strip()[:100]
            country_label = str(first_row[country_col]).strip()[:100]

        dest = Destination(
            city=city_label,
            country=country_label,
            climate=str(meta["climate"])[:50],
            primary_vibe=str(meta["primary_vibe"])[:50],
            avg_flight_cost=int(meta["avg_flight_cost"]),
            hotel_per_night=0,
            avg_daily_spend=DEFAULT_DAILY_SPEND_USD.get((city_key, country_key), 60),
            currency="USD",
        )
        db.add(dest)
        destination_map[(city_key, country_key)] = dest

    db.flush()
    return destination_map


def seed_hotels(
    db: Session,
    airbnb_dir: Path,
    destination_map: dict[tuple[str, str], Destination],
    max_per_city: int | None = 200,
) -> None:
    all_hotels = db.scalars(select(Hotel)).all()
    existing_hotels = {(h.destination_id, h.name.strip().lower()) for h in all_hotels}
    existing_counts: dict[int, int] = {}
    for h in all_hotels:
        existing_counts[h.destination_id] = existing_counts.get(h.destination_id, 0) + 1

    for filename, dest_key in AIRBNB_FILES.items():
        csv_path = airbnb_dir / filename
        if not csv_path.exists():
            print(f"Atlandı: {csv_path} bulunamadı.")
            continue

        dest = destination_map.get(dest_key)
        if dest is None or dest.id is None:
            print(f"Atlandı: {dest_key} için Destination kaydı yok.")
            continue

        df = pd.read_csv(csv_path, low_memory=False)
        required_cols = {"name", "price", "room_type"}
        if not required_cols.issubset(df.columns):
            raise ValueError(
                f"{filename} içinde beklenen sütunlar yok. Gerekli: {sorted(required_cols)}"
            )

        df = df.dropna(subset=["name", "price", "room_type"]).copy()
        current_total = existing_counts.get(dest.id, 0)
        added_for_city = 0

        for row in df.itertuples(index=False):
            if max_per_city is not None and (current_total + added_for_city) >= max_per_city:
                break

            name = str(getattr(row, "name")).strip()
            raw_price = _parse_hotel_price(getattr(row, "price"))
            property_type = str(getattr(row, "room_type")).strip()[:50]

            if not name or raw_price is None or not property_type:
                continue

            price_per_night = _to_usd(raw_price, dest_key)
            if price_per_night <= 0:
                continue

            hotel_key = (dest.id, name.lower())
            if hotel_key in existing_hotels:
                continue

            db.add(
                Hotel(
                    destination_id=dest.id,
                    name=name[:150],
                    price_per_night=price_per_night,
                    star_rating=_estimate_star_rating(property_type),
                    property_type=property_type,
                )
            )
            existing_hotels.add(hotel_key)
            added_for_city += 1

        existing_counts[dest.id] = current_total + added_for_city
        print(f"{filename}: {added_for_city} yeni konaklama kaydı eklendi (USD).")


def seed_activities(
    db: Session,
    csv_path: Path,
    destination_map: dict[tuple[str, str], Destination],
    max_per_city: int | None = 150,
) -> None:
    if not csv_path.exists():
        print(f"Atlandı: {csv_path} bulunamadı.")
        return

    df = pd.read_csv(csv_path, low_memory=False)
    required_cols = {"article", "type", "title"}
    if not required_cols.issubset(df.columns):
        raise ValueError(
            f"{csv_path.name} içinde beklenen sütunlar yok. Gerekli: {sorted(required_cols)}"
        )

    df = df.dropna(subset=["article", "type", "title"]).copy()
    df = df[df["type"].map(_norm).isin(["see", "do"])]

    all_activities = db.scalars(select(Activity)).all()
    existing_activities = {(a.destination_id, a.name.strip().lower()) for a in all_activities}
    counts_by_dest: dict[int, int] = {}
    for a in all_activities:
        counts_by_dest[a.destination_id] = counts_by_dest.get(a.destination_id, 0) + 1

    for row in df.itertuples(index=False):
        dest_key = _match_dest_key(getattr(row, "article"))
        if dest_key is None:
            continue

        dest = destination_map.get(dest_key)
        if dest is None or dest.id is None:
            continue

        current_count = counts_by_dest.get(dest.id, 0)
        if max_per_city is not None and current_count >= max_per_city:
            continue

        title = str(getattr(row, "title")).strip()
        if not title:
            continue

        act_key = (dest.id, title.lower())
        if act_key in existing_activities:
            continue

        listing_type = _norm(getattr(row, "type"))
        raw_price = getattr(row, "price") if "price" in df.columns else None
        raw_cost = _parse_int_amount(raw_price, default=0)
        cost = _to_usd(raw_cost, dest_key)
        duration_hours = 3 if listing_type == "do" else 2

        db.add(
            Activity(
                destination_id=dest.id,
                name=title[:150],
                cost=cost,
                duration_hours=duration_hours,
            )
        )
        existing_activities.add(act_key)
        counts_by_dest[dest.id] = current_count + 1

    print(f"Aktivite ekleme tamamlandı (USD). Şehir bazlı sayılar: {counts_by_dest}")


def populate_destination_usd_summaries(db: Session) -> None:
    db.flush()
    destinations = list(db.scalars(select(Destination)).all())
    for dest in destinations:
        key = _dest_key(dest.city, dest.country)
        hotel_prices = [h.price_per_night for h in dest.hotels if h.price_per_night is not None]
        dest.hotel_per_night = int(round(median(hotel_prices))) if hotel_prices else 0
        dest.avg_daily_spend = DEFAULT_DAILY_SPEND_USD.get(key, 60)
        dest.currency = "USD"


def run_seed() -> None:
    Base.metadata.create_all(engine)
    with session_scope() as db:
        dest_map = seed_destinations(db, DATA_DIR / "optd_por_public.csv")
        seed_hotels(db, AIRBNB_DIR, dest_map, max_per_city=200)
        seed_activities(db, DATA_DIR / "wikivoyage-listings-en.csv", dest_map, max_per_city=150)
        populate_destination_usd_summaries(db)
    print("Veritabanı doldurma işlemi tamamlandı.")


if __name__ == "__main__":
    run_seed()