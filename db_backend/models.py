from sqlalchemy import ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Destination(Base):
    __tablename__ = "destinations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    climate: Mapped[str] = mapped_column(String(50), nullable=False)
    primary_vibe: Mapped[str] = mapped_column(String(50), nullable=False)
    avg_flight_cost: Mapped[int] = mapped_column(Integer, nullable=False)

    hotel_per_night: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_daily_spend: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")

    hotels: Mapped[list["Hotel"]] = relationship(
        back_populates="destination", cascade="all, delete-orphan"
    )
    activities: Mapped[list["Activity"]] = relationship(
        back_populates="destination", cascade="all, delete-orphan"
    )


class Hotel(Base):
    __tablename__ = "hotels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    destination_id: Mapped[int] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    price_per_night: Mapped[int] = mapped_column(Integer, nullable=False)
    star_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    property_type: Mapped[str] = mapped_column(String(50), nullable=False)

    destination: Mapped["Destination"] = relationship(back_populates="hotels")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    destination_id: Mapped[int] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    cost: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)

    destination: Mapped["Destination"] = relationship(back_populates="activities")


if __name__ == "__main__":
    # Uses local SQLite; swap the URL for PostgreSQL or MySQL when deploying
    engine = create_engine("sqlite:///travel_planner.db", echo=True)
    Base.metadata.create_all(engine)