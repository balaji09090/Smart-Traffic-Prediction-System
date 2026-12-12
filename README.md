# SMART TRAFFIC PREDICTION

## Project Overview
A machine-learning-based traffic prediction system that uses live traffic data, current weather information, historical traffic observations, and ML models.

## Technologies
- Python
- FastAPI
- MongoDB Atlas
- Google Routes API
- Open-Meteo
- Pandas
- Scikit-learn
- Gradient Boosting

## Backend Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

   pip install -r requirements.txt

3. Create a .env file with the required Google Maps API key and MongoDB connection URI.

4. Start the backend from the project root:

   python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8001 --reload

5. Open Swagger documentation:

   http://127.0.0.1:8001/docs

## Main API Endpoints
- GET /
- GET /health
- GET /routes
- POST /predict-live
- GET /predict/{route_name}

## Important
- Never share the actual .env file.
- Keep the trained models inside backend/models/gradient/.
- Keep the dataset and data_collection folders intact.
- Frontend should connect to the backend API.
