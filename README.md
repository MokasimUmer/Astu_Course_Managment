# ASTU Course Management Webapp

Course planning and recommendation demo built with Flask + SQLite backend and React + Tailwind frontend.

## Running the backend
1. Create virtualenv and install deps:
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install flask flask-cors flask-sqlalchemy werkzeug
   ```
2. Seed demo data (drops existing DB):
   ```
   python seed.py
   ```
3. Run the API:
   ```
   flask --app app run
   ```

## Running the frontend
1. Install deps:
   ```
   cd frontend
   npm install
   ```
2. Start Vite dev server:
   ```
   npm run dev
   ```
The dev server proxies `/api` to `http://localhost:5000`.