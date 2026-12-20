import sqlite3
import statistics
from pathlib import Path

def hotel_prices_for(connection,destination_id):
    """Return a list of all hotel prices per night for one destination."""
    rows = connection.execute(
        "SELECT price_per_night FROM hotels WHERE destination_id = ?",
        (destination_id,),
    )
    return [row["price_per_night"] for row in rows]


def load_destinations(db_path):
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Database not found: {db_path}")
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row

    destinations = []
    try:
        for row in connection.execute("SELECT * FROM destinations"):
            prices = hotel_prices_for(connection,row["id"])
            if not prices:
                continue

            dest = {
                "city": row["city"],
                "country": row["country"],
                "climate": row["climate"],
                "primary_vibe": row["primary_vibe"],
                "avg_flight_cost": row["avg_flight_cost"],
                # Median, not average: a few very expensive listings would
                # pull the average far above what a typical hotel costs.
                "hotel_per_night": statistics.median(prices),
            }

            if "avg_daily_spend" in row.keys():
                dest["avg_daily_spend"] = row["avg_daily_spend"]

            destinations.append(dest)


    finally:
        connection.close()

    return destinations


def load_activities(db_path, city):
    """
    Return the activities for one city, for the AI itinerary.

    Returns:
        A list of dicts with "name", "cost" and "duration_hours",
        or an empty list if the city isn't found.
    """
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT activities.name, activities.cost, activities.duration_hours
            FROM activities
            JOIN destinations ON activities.destination_id = destinations.id
            WHERE destinations.city = ?
            """,
            (city,),
        )
        return [dict(row) for row in rows]
    finally:
        connection.close()

if __name__ == "__main__":
    for dest in load_destinations("travel_planner.db"):
        print(dest)
