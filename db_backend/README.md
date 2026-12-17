# Travel Planner Backend (`db_backend`)

FastAPI + SQLAlchemy 2.0 backend serving destination, hotel, and activity data backed by SQLite (`travel_planner.db`).

## Project Structure

- `db.py` — SQLite database engine and SQLAlchemy session dependency
- `models.py` — `Destination`, `Hotel`, and `Activity` ORM models
- `seed.py` — Populates `travel_planner.db` from raw CSV datasets
- `main.py` — FastAPI application, CORS middleware, and REST endpoints
- `requirements.txt` — Python package dependencies

## Quick Setup

1. **Create and activate a virtual environment** (from the repo root or `db_backend/`):
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r db_backend/requirements.txt
   ```

3. **Provide the database (`travel_planner.db`):**
   - **Recommended:** Copy the shared `travel_planner.db` file directly into `db_backend/travel_planner.db`.
   - **Or generate from CSVs:** Place the raw CSV files inside `db_backend/data/` and run:
     ```bash
     cd db_backend
     python seed.py
     ```

4. **Start the API server:**
   ```bash
   cd db_backend
   uvicorn main:app --reload
   ```
   The API will be available at `http://127.0.0.1:8000` and interactive Swagger docs at `http://127.0.0.1:8000/docs`.

## Available Endpoints

- `GET /health` — Health check
- `GET /destinations` — List destinations (optional filters: `climate`, `vibe`, `max_flight_cost`)
- `GET /destinations/{destination_id}` — Get a single destination with its hotels and activities
- `GET /hotels` — List hotels (optional filters: `destination_id`, `max_price`, `min_stars`, `property_type`, `limit`, `offset`)
- `GET /activities` — List activities (optional filters: `destination_id`, `max_cost`, `max_duration`, `limit`, `offset`)