#  holiday-project-planner
🚀 Features Interactive Questionnaire: A step-by-step, engaging survey to understand the user's budget, travel style (adventure vs. relaxation), and climate preferences.  Smart Destination Matching: A custom algorithm that matches user inputs to the most suitable travel destinations.  AI-Generated Itineraries: Integration with AI (OpenAI/Gemini) to create personalized, day-by-day vacation plans.  Responsive UI: A clean, modern interface that beautifully displays destination cards, hotel options, and travel routes.

## Running the project

The website is the Django app in `COMP303/`. It uses the team's backend code
directly, so there is only one server to start:

```bash
cd COMP303
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

`migrate` is needed once (and again after pulling new database changes). It
creates the local `db.sqlite3` for user accounts and saved trips; that file
is not shared in Git. Everything except accounts works even without it.

Then open http://127.0.0.1:8000.

Run the automatic tests (they use fake weather and exchange-rate answers, so
no internet is needed):

```bash
cd COMP303
python manage.py test planner
```

How the pieces fit together:

- `COMP303/` — the website (Django). Pages, forms, styles.
- `COMP303/data/destinations.json` — hand-written cities with itineraries and travel windows.
- `backend/travel_planner.db` — database of cities, Airbnb listings and activities.
- `backend/data.py`, `backend/planner.py` — database loader and trip cost / matching logic.
- `COMP303/data/extra_destinations.json` — more hand-written cities (Prague, Vienna, Athens, Seoul,
  New York and others); `extra_vibes.json` — extra travel styles and city tags.
- `COMP303/planner/integration.py` — connects the website to `backend/` without changing those files:
  reads `backend/travel_planner.db` or Furkan's newer `db_backend/travel_planner.db` (whichever has more
  cities; both formats work), combines the city lists, converts database prices to USD (approximate rates in `USD_RATES`), and uses
  `planner.calculate_cost` and `planner.is_within_budget` for trip totals and the optional budget check.
- `COMP303/planner/travel_history.py` — optional step 6 of the form ("Have you been abroad before?").
  Adds at most 2 points next to `score_destination` for cities like the ones the visitor liked, or close
  to home on a first trip. The answers stay in a browser cookie, never in the page address.
- `COMP303/locale/tr/` — Turkish translation of the interface (EN/TR button in the header).
  After changing interface text: `python manage.py makemessages -l tr`, translate the new
  lines in `django.po`, then `python manage.py compilemessages` (needs GNU gettext).
- `frontend/` (React starter) and `db_backend/` (FastAPI, on the `furkan` branch) are not used by the website.
