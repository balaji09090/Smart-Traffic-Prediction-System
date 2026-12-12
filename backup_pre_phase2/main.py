import sys

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pydantic import BaseModel, Field
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException

try:
    from .database import db
except ImportError:
    from database import db
# Reuse existing live traffic and weather collectors
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_COLLECTION_DIR = PROJECT_DIR / "data_collection"

sys.path.insert(0, str(DATA_COLLECTION_DIR))

from synchronized_collector import (
    collect_traffic,
    collect_route_weather
)

# Application configuration
app = FastAPI(
    title="SMART TRAFFIC PREDICTION API",
    description="Traffic monitoring and ML-based traffic delay prediction",
    version="1.0.0"
)

COLLECTION = db["traffic_observations"]

ROUTES = [
    "Pune-Hinjewadi",
    "Wakad-Hinjewadi",
    "Baner-Hinjewadi",
    "Pune-Kharadi",
    "Pune-Hadapsar",
    "Kothrud-Shivajinagar",
]

MODEL_DIR = Path(__file__).resolve().parent / "models" / "gradient"

MODEL_FILES = {
    15: "traffic_model_gradient_15min.joblib",
    30: "traffic_model_gradient_30min.joblib",
    60: "traffic_model_gradient_60min.joblib",
}

FEATURES = [
    "route",
    "hour",
    "day_of_week",
    "month",
    "current_delay",
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_wind_speed_kmh",
    "origin_visibility_m",
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_wind_speed_kmh",
    "destination_visibility_m",
    "delay_5min_ago",
    "delay_10min_ago",
    "delay_change_5min",
    "delay_change_10min",
]

# Load the existing trained models
MODELS = {}

for horizon, filename in MODEL_FILES.items():
    model_path = MODEL_DIR / filename

    if model_path.exists():
        MODELS[horizon] = joblib.load(model_path)
class LivePredictionRequest(BaseModel):
    origin: str
    destination: str

def get_previous_delay(route, target_time):
    """Find the closest previous delay within 150 seconds."""

    documents = COLLECTION.find(
        {
            "route": route,
            "collection_timestamp": {
                "$lte": target_time
            },
            "traffic_delay_min": {
                "$ne": None
            }
        },
        {
            "_id": 0,
            "collection_timestamp": 1,
            "traffic_delay_min": 1
        }
    ).sort("collection_timestamp", -1).limit(10)

    for document in documents:
        timestamp = document.get("collection_timestamp")
        delay = document.get("traffic_delay_min")

        if timestamp is None or delay is None:
            continue

        difference = abs(
            (target_time - timestamp).total_seconds()
        )

        if difference <= 150:
            return float(delay)

    return None


def build_prediction_features(document):
    """Build the exact feature set expected by the trained models."""

    route = document["route"]
    timestamp = document["collection_timestamp"]
    current_delay = float(document["traffic_delay_min"])

    delay_5min = get_previous_delay(
        route,
        timestamp - pd.Timedelta(minutes=5)
    )

    delay_10min = get_previous_delay(
        route,
        timestamp - pd.Timedelta(minutes=10)
    )

    if delay_5min is None or delay_10min is None:
        raise HTTPException(
            status_code=422,
            detail="Insufficient historical observations for 5-minute "
                   "and 10-minute lag features."
        )

    features = {
        "route": route,
        "hour": timestamp.hour,
        "day_of_week": timestamp.weekday(),
        "month": timestamp.month,
        "current_delay": current_delay,

        "origin_temperature_c": document.get("origin_temperature_c"),
        "origin_humidity_percent": document.get("origin_humidity_percent"),
        "origin_precipitation_mm": document.get("origin_precipitation_mm"),
        "origin_rain_mm": document.get("origin_rain_mm"),
        "origin_wind_speed_kmh": document.get("origin_wind_speed_kmh"),
        "origin_visibility_m": document.get("origin_visibility_m"),

        "destination_temperature_c": document.get("destination_temperature_c"),
        "destination_humidity_percent": document.get("destination_humidity_percent"),
        "destination_precipitation_mm": document.get("destination_precipitation_mm"),
        "destination_rain_mm": document.get("destination_rain_mm"),
        "destination_wind_speed_kmh": document.get("destination_wind_speed_kmh"),
        "destination_visibility_m": document.get("destination_visibility_m"),

        "delay_5min_ago": delay_5min,
        "delay_10min_ago": delay_10min,
        "delay_change_5min": current_delay - delay_5min,
        "delay_change_10min": current_delay - delay_10min,
    }

    return pd.DataFrame(
        [[features[name] for name in FEATURES]],
        columns=FEATURES
    )

def match_training_route(origin, destination):
    """Match user locations to one of the six trained route categories."""

    origin_text = origin.lower()
    destination_text = destination.lower()

    if "kothrud" in origin_text and "shivajinagar" in destination_text:
        return "Kothrud-Shivajinagar"

    if "wakad" in origin_text and any(
        name in destination_text for name in ["hinjawadi", "hinjewadi"]
    ):
        return "Wakad-Hinjewadi"

    if "baner" in origin_text and any(
        name in destination_text for name in ["hinjawadi", "hinjewadi"]
    ):
        return "Baner-Hinjewadi"

    if "pune" in origin_text and "kharadi" in destination_text:
        return "Pune-Kharadi"

    if "pune" in origin_text and "hadapsar" in destination_text:
        return "Pune-Hadapsar"

    if (
        "pune" in origin_text
        and any(name in destination_text for name in ["hinjawadi", "hinjewadi"])
        and "wakad" not in origin_text
        and "baner" not in origin_text
    ):
        return "Pune-Hinjewadi"

    return None


def get_historical_context_delay(route, target_time):
    """
    Find a historical delay near the same weekday and time of day.
    This is historical context, not a live 5/10-minute measurement.
    """

    documents = COLLECTION.find(
        {
            "route": route,
            "traffic_delay_min": {"$ne": None},
            "collection_timestamp": {"$ne": None}
        },
        {
            "_id": 0,
            "collection_timestamp": 1,
            "traffic_delay_min": 1
        }
    )

    target_minute = target_time.hour * 60 + target_time.minute
    same_weekday = []
    all_records = []

    for document in documents:
        timestamp = document.get("collection_timestamp")
        delay = document.get("traffic_delay_min")

        if timestamp is None or delay is None:
            continue

        minute = timestamp.hour * 60 + timestamp.minute
        difference = abs(target_minute - minute)
        difference = min(difference, 1440 - difference)

        record = (difference, float(delay))

        all_records.append(record)

        if timestamp.weekday() == target_time.weekday():
            same_weekday.append(record)

    candidates = same_weekday if same_weekday else all_records

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0])

    if candidates[0][0] > 60:
        return None

    return candidates[0][1]


def build_live_prediction_features(route, current_delay, weather, timestamp):
    """Build model features using live conditions and historical context."""

    delay_5min = get_historical_context_delay(
        route, timestamp - pd.Timedelta(minutes=5)
    )

    delay_10min = get_historical_context_delay(
        route, timestamp - pd.Timedelta(minutes=10)
    )

    if delay_5min is None or delay_10min is None:
        return None

    features = {
        "route": route,
        "hour": timestamp.hour,
        "day_of_week": timestamp.weekday(),
        "month": timestamp.month,
        "current_delay": current_delay,

        "origin_temperature_c": weather.get("origin_temperature_c"),
        "origin_humidity_percent": weather.get("origin_humidity_percent"),
        "origin_precipitation_mm": weather.get("origin_precipitation_mm"),
        "origin_rain_mm": weather.get("origin_rain_mm"),
        "origin_wind_speed_kmh": weather.get("origin_wind_speed_kmh"),
        "origin_visibility_m": weather.get("origin_visibility_m"),

        "destination_temperature_c": weather.get("destination_temperature_c"),
        "destination_humidity_percent": weather.get("destination_humidity_percent"),
        "destination_precipitation_mm": weather.get("destination_precipitation_mm"),
        "destination_rain_mm": weather.get("destination_rain_mm"),
        "destination_wind_speed_kmh": weather.get("destination_wind_speed_kmh"),
        "destination_visibility_m": weather.get("destination_visibility_m"),

        "delay_5min_ago": delay_5min,
        "delay_10min_ago": delay_10min,
        "delay_change_5min": current_delay - delay_5min,
        "delay_change_10min": current_delay - delay_10min,
    }

    if any(features[name] is None for name in FEATURES):
        return None

    return pd.DataFrame(
        [[features[name] for name in FEATURES]],
        columns=FEATURES
    )


# Home endpoint
@app.get("/")
def home():
    return {
        "message": "SMART TRAFFIC PREDICTION API is running successfully!",
        "status": "Online"
    }


# Health endpoint
@app.get("/health")
def health_check():
    return {
        "status": "Healthy",
        "application": "SMART TRAFFIC PREDICTION",
        "loaded_models": sorted(MODELS.keys())
    }


# Available routes endpoint
@app.get("/routes")
def get_routes():
    return {
        "total_routes": len(ROUTES),
        "routes": ROUTES
    }

# Live traffic, weather and ML prediction endpoint
@app.post("/predict-live")
def predict_live_route(request: LivePredictionRequest):

    origin = request.origin.strip()
    destination = request.destination.strip()

    if not origin or not destination:
        raise HTTPException(
            status_code=400,
            detail="Origin and destination are required."
        )

    if origin.lower() == destination.lower():
        raise HTTPException(
            status_code=400,
            detail="Origin and destination must be different."
        )

    route_info = {
        "origin": origin,
        "destination": destination
    }

    # Fetch fresh traffic and alternative routes
    try:
        traffic_options = collect_traffic(route_info)
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Live traffic service failed: {str(error)}"
        )

    if not traffic_options:
        raise HTTPException(
            status_code=502,
            detail="No alternative routes were returned."
        )

    # Fetch current weather at both locations
    try:
        weather = collect_route_weather(route_info)
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Live weather service failed: {str(error)}"
        )

    required_weather_fields = [
        "origin_temperature_c",
        "origin_humidity_percent",
        "origin_precipitation_mm",
        "origin_rain_mm",
        "origin_wind_speed_kmh",
        "origin_visibility_m",
        "destination_temperature_c",
        "destination_humidity_percent",
        "destination_precipitation_mm",
        "destination_rain_mm",
        "destination_wind_speed_kmh",
        "destination_visibility_m"
    ]

    missing_weather = [
        field for field in required_weather_fields
        if weather.get(field) is None
    ]

    if missing_weather:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Live weather data is incomplete.",
                "missing_fields": missing_weather
            }
        )

    # Prepare live route results
    now = datetime.now()
    route_results = []

    for option in traffic_options:
        traffic_eta = option["traffic_eta_min"]
        normal_eta = option["normal_eta_min"]

        route_results.append({
            "route_option": option["route_option_index"],
            "distance_km": option["distance_km"],
            "normal_eta_min": normal_eta,
            "traffic_eta_min": traffic_eta,
            "traffic_delay_min": option["traffic_delay_min"],
            "estimated_arrival": (
                now + pd.Timedelta(minutes=traffic_eta)
            ).isoformat(),
            "steps": option["steps"]
        })

    # Match the journey to a trained ML route
    training_route = match_training_route(origin, destination)
    future_predictions = None
    prediction_note = None

    if training_route is None:
        prediction_note = (
            "Live traffic and weather are available. "
            "Future ML predictions are unavailable because this "
            "journey does not match a trained route."
        )

    elif len(MODELS) != 3:
        prediction_note = "All three trained ML models are not available."

    else:
        # Use the first returned alternative as the representative
        # current traffic input for the matched training route.
        first_option = traffic_options[0]
        current_delay = float(first_option["traffic_delay_min"])

        features = build_live_prediction_features(
            training_route,
            current_delay,
            weather,
            now
        )

        if features is None:
            prediction_note = (
                "Historical context or weather features are insufficient "
                "for reliable future ML predictions."
            )
        else:
            future_predictions = {}

            for horizon, artifact in MODELS.items():
                if list(artifact["features"]) != FEATURES:
                    raise HTTPException(
                        status_code=500,
                        detail=f"Feature mismatch in {horizon}-minute model."
                    )

                predicted_delay = max(
                    0.0,
                    float(artifact["model"].predict(features)[0])
                )

                future_predictions[f"{horizon}_minute"] = {
                    "predicted_delay_min": round(predicted_delay, 2),
                    "predicted_traffic_eta_min": round(
                        first_option["normal_eta_min"] + predicted_delay,
                        2
                    )
                }

    return {
        "application": "SMART TRAFFIC PREDICTION",
        "origin": origin,
        "destination": destination,
        "request_timestamp": now.isoformat(),
        "data_source": {
            "traffic": "Google Routes API - live traffic",
            "weather": "Open-Meteo - current weather"
        },
        "weather": weather,
        "total_alternatives": len(route_results),
        "alternative_routes": route_results,
        "training_route": training_route,
        "future_ml_predictions": future_predictions,
        "prediction_note": prediction_note,
        "historical_context_used_for_ml": (
            future_predictions is not None
        )
    }


# ML prediction endpoint
@app.get("/predict/{route_name}")
def predict_traffic(route_name: str):

    if route_name not in ROUTES:
        raise HTTPException(
            status_code=404,
            detail="Route not found. Check /routes for available routes."
        )

    if len(MODELS) != 3:
        raise HTTPException(
            status_code=503,
            detail="One or more trained ML models could not be loaded."
        )

    document = COLLECTION.find_one(
        {
            "route": route_name,
            "traffic_delay_min": {
                "$ne": None
            }
        },
        sort=[("collection_timestamp", -1)]
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="No usable traffic observations found for this route."
        )

    timestamp = document.get("collection_timestamp")

    if timestamp is None:
        raise HTTPException(
            status_code=422,
            detail="Observation timestamp is missing."
        )

    features = build_prediction_features(document)

    predictions = {}

    for horizon, artifact in MODELS.items():

        model = artifact["model"]
        expected_features = artifact["features"]

        if list(expected_features) != FEATURES:
            raise HTTPException(
                status_code=500,
                detail=f"Feature mismatch in the {horizon}-minute model."
            )

        prediction = float(model.predict(features)[0])

        predictions[f"{horizon}_minute"] = round(
            max(0.0, prediction), 2
        )

    current_time = datetime.now()

    age_minutes = round(
        (current_time - timestamp).total_seconds() / 60,
        2
    )

    return {
        "application": "SMART TRAFFIC PREDICTION",
        "route": route_name,
        "observation_timestamp": timestamp.isoformat(),
        "observation_age_minutes": age_minutes,
        "data_freshness": (
            "recent" if 0 <= age_minutes <= 15 else "historical_or_stale"
        ),
        "current_traffic_delay_min": round(
            float(document["traffic_delay_min"]), 2
        ),
        "current_normal_eta_min": document.get("normal_eta_min"),
        "current_traffic_eta_min": document.get("traffic_eta_min"),
        "predicted_traffic_delay_min": predictions,
        "prediction_unit": "minutes"
    }
