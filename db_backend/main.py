from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import engine, yield_session
from models import Activity, Base, Destination, Hotel

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Travel Planner API",
    description="Backend API for destinations, accommodations, and activities.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten to specific frontend URLs before production if desired
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Pydantic Response Schemas ---


class DestinationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    city: str
    country: str
    climate: str
    primary_vibe: str
    avg_flight_cost: int
    hotel_per_night: int
    avg_daily_spend: int
    currency: str


class HotelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    destination_id: int
    name: str
    price_per_night: int
    star_rating: int
    property_type: str


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    destination_id: int
    name: str
    cost: int
    duration_hours: int


class DestinationDetailOut(DestinationOut):
    hotels: list[HotelOut] = []
    activities: list[ActivityOut] = []


# --- Endpoints ---


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/destinations", response_model=list[DestinationOut], tags=["Destinations"])
def list_destinations(
    climate: str | None = Query(default=None, description="Filter by climate (e.g., Temperate, Mediterranean)"),
    vibe: str | None = Query(default=None, description="Filter by primary vibe (e.g., Cultural, Adventure)"),
    max_flight_cost: int | None = Query(default=None, ge=0, description="Maximum average flight cost"),
    db: Session = Depends(yield_session),
) -> list[Destination]:
    stmt = select(Destination)

    if climate:
        stmt = stmt.where(Destination.climate.ilike(climate.strip()))
    if vibe:
        stmt = stmt.where(Destination.primary_vibe.ilike(vibe.strip()))
    if max_flight_cost is not None:
        stmt = stmt.where(Destination.avg_flight_cost <= max_flight_cost)

    stmt = stmt.order_by(Destination.city.asc())
    return list(db.scalars(stmt).all())


@app.get("/destinations/{destination_id}", response_model=DestinationDetailOut, tags=["Destinations"])
def get_destination(
    destination_id: int,
    db: Session = Depends(yield_session),
) -> Destination:
    destination = db.get(Destination, destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


@app.get("/hotels", response_model=list[HotelOut], tags=["Hotels"])
def list_hotels(
    destination_id: int | None = Query(default=None, description="Filter by destination ID"),
    max_price: int | None = Query(default=None, ge=0, description="Maximum price per night"),
    min_stars: int | None = Query(default=None, ge=1, le=5, description="Minimum star rating"),
    property_type: str | None = Query(default=None, description="Filter by room/property type"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(yield_session),
) -> list[Hotel]:
    stmt = select(Hotel)

    if destination_id is not None:
        stmt = stmt.where(Hotel.destination_id == destination_id)
    if max_price is not None:
        stmt = stmt.where(Hotel.price_per_night <= max_price)
    if min_stars is not None:
        stmt = stmt.where(Hotel.star_rating >= min_stars)
    if property_type:
        stmt = stmt.where(Hotel.property_type.ilike(f"%{property_type.strip()}%"))

    stmt = stmt.order_by(Hotel.price_per_night.asc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


@app.get("/activities", response_model=list[ActivityOut], tags=["Activities"])
def list_activities(
    destination_id: int | None = Query(default=None, description="Filter by destination ID"),
    max_cost: int | None = Query(default=None, ge=0, description="Maximum activity cost"),
    max_duration: int | None = Query(default=None, ge=1, description="Maximum duration in hours"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(yield_session),
) -> list[Activity]:
    stmt = select(Activity)

    if destination_id is not None:
        stmt = stmt.where(Activity.destination_id == destination_id)
    if max_cost is not None:
        stmt = stmt.where(Activity.cost <= max_cost)
    if max_duration is not None:
        stmt = stmt.where(Activity.duration_hours <= max_duration)

    stmt = stmt.order_by(Activity.cost.asc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())