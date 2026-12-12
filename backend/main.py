"""
Smart Traffic Prediction API - Main FastAPI Application.

Provides traffic monitoring and ML-based delay prediction for Pune routes.
"""

import sys
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import joblib
import pandas as pd

# Ensure backend is on Python path for imports
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import settings
from database import db, close_database
from exceptions import register_exception_handlers, ServiceUnavailableError, ExternalServiceError, ValidationError
from auth import router as auth_router, get_current_user, get_current_user_optional

# Import data collection modules
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_COLLECTION_DIR = PROJECT_DIR / "data_collection"
sys.path.insert(0, str(DATA_COLLECTION_DIR))

from synchronized_collector import (
    collect_traffic,
    collect_route_weather
)

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format=settings.LOG_FORMAT,
)
logger = logging.getLogger(__name__)


# ==========================================
# LIFESPAN EVENTS
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting Smart Traffic Prediction API...")

    # Validate required configuration
    missing = settings.validate_required()
    if missing:
        logger.warning(f"Missing required configuration: {missing}")

    # Verify database connection
    if db is None:
        logger.error("Database connection not initialized")
    else:
        try:
            db.command("ping")
            logger.info("Database connection verified")
        except Exception as e:
            logger.error(f"Database connection failed: {e}")

    # Verify ML models loaded
    logger.info(f"Loaded ML models: {sorted(MODELS.keys())} minutes")

    yield

    # Shutdown
    logger.info("Shutting down...")
    close_database()


# ==========================================
# APPLICATION SETUP
# ==========================================

app = FastAPI(
    title=settings.APP_NAME,
    description="Traffic monitoring and ML-based traffic delay prediction for Pune, India",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register exception handlers
register_exception_handlers(app)

# Include authentication router
app.include_router(auth_router)


# ==========================================
# CONSTANTS & MODEL LOADING
# ==========================================

COLLECTION = db["traffic_observations"] if db is not None else None

ROUTES = settings.ROUTES

MODEL_DIR = settings.MODEL_DIR

MODEL_FILES = settings.model_files

FEATURES = settings.FEATURES

CATEGORICAL_FEATURES = ["route"]

NUMERICAL_FEATURES = [
    feature for feature in FEATURES
    if feature not in CATEGORICAL_FEATURES
]

# Load the existing trained models
MODELS = {}

for horizon, filename in MODEL_FILES.items():
    model_path = MODEL_DIR / filename
    if model_path.exists():
        try:
            MODELS[horizon] = joblib.load(model_path)
            logger.info(f"Loaded {horizon}-minute model from {model_path}")
        except Exception as e:
            logger.error(f"Failed to load {horizon}-minute model: {e}")
    else:
        logger.warning(f"Model file not found: {model_path}")


# ==========================================
# PYDANTIC MODELS
# ==========================================

class LivePredictionRequest(BaseModel):
    origin: str
    destination: str
    vehicle_type: str = "car"  # car, bike, truck, bus
    departure_time: str | None = None  # ISO format, None = now


class RoutePredictionRequest(BaseModel):
    route_name: str
    vehicle_type: str = "car"
    departure_time: str | None = None


class AnalyticsRequest(BaseModel):
    route: str | None = None
    start_date: str  # ISO date
    end_date: str    # ISO date
    granularity: str = "hourly"  # hourly, daily


class AlertRuleRequest(BaseModel):
    name: str
    route: str
    condition: str  # delay_exceeds, delay_below, weather_change
    threshold: float
    notification_channels: list[str] = ["email"]  # email, push, webhook


class LandmarkTimelineRequest(BaseModel):
    route: str
    date: str  # ISO date


class RecommendationRequest(BaseModel):
    origin: str
    destination: str
    preferences: dict = {}  # avoid_tolls, avoid_highways, prefer_fastest, etc.


class SettingsUpdateRequest(BaseModel):
    email: str | None = None
    password: str | None = None
    notification_preferences: dict | None = None
    preferred_routes: list[str] | None = None
    vehicle_type: str | None = None


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def get_previous_delay(route: str, target_time: datetime) -> float | None:
    """Find the closest previous delay within 150 seconds."""
    if COLLECTION is None:
        return None

    documents = COLLECTION.find(
        {
            "route": route,
            "collection_timestamp": {"$lte": target_time},
            "traffic_delay_min": {"$ne": None}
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

        difference = abs((target_time - timestamp).total_seconds())
        if difference <= 150:
            return float(delay)

    return None


def build_prediction_features(document: dict) -> pd.DataFrame:
    """Build the exact feature set expected by the trained models."""
    route = document["route"]
    timestamp = document["collection_timestamp"]
    current_delay = float(document["traffic_delay_min"])

    delay_5min = get_previous_delay(route, timestamp - pd.Timedelta(minutes=5))
    delay_10min = get_previous_delay(route, timestamp - pd.Timedelta(minutes=10))

    if delay_5min is None or delay_10min is None:
        raise ValidationError(
            "Insufficient historical observations for 5-minute and 10-minute lag features.",
            field="historical_data"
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


def match_training_route(origin: str, destination: str) -> str | None:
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


def get_historical_context_delay(route: str, target_time: datetime) -> float | None:
    """
    Find a historical delay near the same weekday and time of day.
    This is historical context, not a live 5/10-minute measurement.
    """
    if COLLECTION is None:
        return None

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


def build_live_prediction_features(
    route: str,
    current_delay: float,
    weather: dict,
    timestamp: datetime
) -> pd.DataFrame | None:
    """Build model features using live conditions and historical context."""
    delay_5min = get_historical_context_delay(route, timestamp - pd.Timedelta(minutes=5))
    delay_10min = get_historical_context_delay(route, timestamp - pd.Timedelta(minutes=10))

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


def adjust_delay_for_vehicle(base_delay: float, vehicle_type: str) -> float:
    """Adjust delay prediction based on vehicle type."""
    multipliers = {
        "car": 1.0,
        "bike": 0.7,      # Bikes can filter through traffic
        "truck": 1.4,     # Trucks are slower
        "bus": 1.2,       # Buses make stops
    }
    return base_delay * multipliers.get(vehicle_type.lower(), 1.0)


def get_route_landmarks(route: str) -> list[dict]:
    """Get known landmarks for a route."""
    landmarks = {
        "Pune-Hinjewadi": [
            {"name": "Pune Railway Station", "distance_km": 0, "type": "origin"},
            {"name": "University Circle", "distance_km": 3.2, "type": "landmark"},
            {"name": "Baner Bridge", "distance_km": 7.8, "type": "landmark"},
            {"name": "Hinjawadi Phase 1", "distance_km": 16.5, "type": "destination"},
        ],
        "Wakad-Hinjewadi": [
            {"name": "Wakad", "distance_km": 0, "type": "origin"},
            {"name": "D-Mart Wakad", "distance_km": 1.2, "type": "landmark"},
            {"name": "Hinjawadi Phase 1", "distance_km": 5.8, "type": "destination"},
        ],
        "Baner-Hinjewadi": [
            {"name": "Baner", "distance_km": 0, "type": "origin"},
            {"name": "Balewadi Stadium", "distance_km": 2.5, "type": "landmark"},
            {"name": "Hinjawadi Phase 1", "distance_km": 8.2, "type": "destination"},
        ],
        "Pune-Kharadi": [
            {"name": "Pune Railway Station", "distance_km": 0, "type": "origin"},
            {"name": "Koregaon Park", "distance_km": 4.1, "type": "landmark"},
            {"name": "Kharadi", "distance_km": 11.3, "type": "destination"},
        ],
        "Pune-Hadapsar": [
            {"name": "Pune Railway Station", "distance_km": 0, "type": "origin"},
            {"name": "Magarpatta City", "distance_km": 7.2, "type": "landmark"},
            {"name": "Hadapsar", "distance_km": 13.8, "type": "destination"},
        ],
        "Kothrud-Shivajinagar": [
            {"name": "Kothrud", "distance_km": 0, "type": "origin"},
            {"name": "Karve Road", "distance_km": 2.1, "type": "landmark"},
            {"name": "Deccan Gymkhana", "distance_km": 4.3, "type": "landmark"},
            {"name": "Shivajinagar", "distance_km": 6.7, "type": "destination"},
        ],
    }
    return landmarks.get(route, [])


# ==========================================
# EXISTING ENDPOINTS
# ==========================================

@app.get("/")
def home():
    return {
        "message": "SMART TRAFFIC PREDICTION API is running successfully!",
        "status": "Online",
        "version": settings.APP_VERSION,
    }


@app.get("/health")
def health_check():
    """Health check endpoint with system status."""
    db_status = "connected"
    if db is None:
        db_status = "not_initialized"
    else:
        try:
            db.command("ping")
        except Exception:
            db_status = "disconnected"

    return {
        "status": "Healthy" if db_status == "connected" else "Degraded",
        "application": "SMART TRAFFIC PREDICTION",
        "version": settings.APP_VERSION,
        "database": db_status,
        "loaded_models": sorted(MODELS.keys()),
        "ml_models_ready": len(MODELS) == 3,
    }


@app.get("/routes")
def get_routes():
    """Get all available trained routes."""
    route_details = []
    for route_config in settings.ROUTE_CONFIGS:
        route_details.append({
            "name": route_config["route"],
            "origin": route_config["origin"],
            "destination": route_config["destination"],
            "landmarks": [lm["name"] for lm in get_route_landmarks(route_config["route"])],
        })

    return {
        "total_routes": len(ROUTES),
        "routes": route_details,
    }


# Live traffic, weather and ML prediction endpoint (protected)
@app.post("/predict-live")
def predict_live_route(
    request: LivePredictionRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Get live traffic, weather, and ML predictions for a journey.

    Enhanced with:
    - Vehicle type support
    - Alternative routes from Google Routes API
    - ML predictions for 15/30/60 minutes
    - Route comparison
    """
    origin = request.origin.strip()
    destination = request.destination.strip()
    vehicle_type = request.vehicle_type.lower()

    if not origin or not destination:
        raise ValidationError("Origin and destination are required.")

    if origin.lower() == destination.lower():
        raise ValidationError("Origin and destination must be different.")

    # Validate vehicle type
    valid_vehicles = ["car", "bike", "truck", "bus"]
    if vehicle_type not in valid_vehicles:
        raise ValidationError(f"Invalid vehicle_type. Must be one of: {valid_vehicles}")

    route_info = {
        "origin": origin,
        "destination": destination
    }

    # Fetch fresh traffic and alternative routes
    try:
        traffic_options = collect_traffic(route_info)
    except Exception as error:
        raise ExternalServiceError("Google Routes API", str(error))

    if not traffic_options:
        raise ServiceUnavailableError("Google Routes API", "No alternative routes were returned.")

    # Fetch current weather at both locations
    try:
        weather = collect_route_weather(route_info)
    except Exception as error:
        raise ExternalServiceError("Open-Meteo Weather API", str(error))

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
        raise ExternalServiceError(
            "Open-Meteo Weather API",
            "Live weather data is incomplete.",
            context={"missing_fields": missing_weather}
        )

    # Prepare live route results
    now = datetime.now()
    route_results = []

    for option in traffic_options:
        traffic_eta = option["traffic_eta_min"]
        normal_eta = option["normal_eta_min"]
        base_delay = option["traffic_delay_min"]

        # Adjust for vehicle type
        adjusted_delay = adjust_delay_for_vehicle(base_delay, vehicle_type)
        adjusted_traffic_eta = normal_eta + adjusted_delay

        route_results.append({
            "route_option": option["route_option_index"],
            "distance_km": option["distance_km"],
            "normal_eta_min": normal_eta,
            "traffic_eta_min": round(adjusted_traffic_eta, 2),
            "traffic_delay_min": round(adjusted_delay, 2),
            "base_traffic_delay_min": round(base_delay, 2),
            "vehicle_type": vehicle_type,
            "estimated_arrival": (
                now + pd.Timedelta(minutes=adjusted_traffic_eta)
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
        base_delay = float(first_option["traffic_delay_min"])

        features = build_live_prediction_features(
            training_route,
            base_delay,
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

                # Adjust prediction for vehicle type
                predicted_delay = adjust_delay_for_vehicle(predicted_delay, vehicle_type)

                future_predictions[f"{horizon}_minute"] = {
                    "predicted_delay_min": round(predicted_delay, 2),
                    "predicted_traffic_eta_min": round(
                        first_option["normal_eta_min"] + predicted_delay,
                        2
                    ),
                    "vehicle_type": vehicle_type
                }

    # Sort alternatives by traffic ETA (fastest first)
    route_results.sort(key=lambda x: x["traffic_eta_min"])

    return {
        "application": "SMART TRAFFIC PREDICTION",
        "origin": origin,
        "destination": destination,
        "vehicle_type": vehicle_type,
        "request_timestamp": now.isoformat(),
        "data_source": {
            "traffic": "Google Routes API - live traffic with alternatives",
            "weather": "Open-Meteo - current weather"
        },
        "weather": weather,
        "total_alternatives": len(route_results),
        "alternative_routes": route_results,
        "training_route": training_route,
        "future_ml_predictions": future_predictions,
        "prediction_note": prediction_note,
        "historical_context_used_for_ml": future_predictions is not None
    }


# ML prediction endpoint (protected)
@app.get("/predict/{route_name}")
def predict_traffic(
    route_name: str,
    vehicle_type: str = "car",
    current_user: dict = Depends(get_current_user)
):
    """
    Get ML predictions for a specific trained route.

    Enhanced with vehicle type support.
    """
    if route_name not in ROUTES:
        raise HTTPException(
            status_code=404,
            detail="Route not found. Check /routes for available routes."
        )

    if len(MODELS) != 3:
        raise ServiceUnavailableError("ML Models", "One or more trained ML models could not be loaded.")

    vehicle_type = vehicle_type.lower()
    valid_vehicles = ["car", "bike", "truck", "bus"]
    if vehicle_type not in valid_vehicles:
        raise ValidationError(f"Invalid vehicle_type. Must be one of: {valid_vehicles}")

    document = COLLECTION.find_one(
        {
            "route": route_name,
            "traffic_delay_min": {"$ne": None}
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
        raise ValidationError("Observation timestamp is missing.")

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
        # Adjust for vehicle type
        prediction = adjust_delay_for_vehicle(prediction, vehicle_type)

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
        "vehicle_type": vehicle_type,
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


# ==========================================
# NEW ENDPOINTS - ANALYTICS
# ==========================================

@app.post("/analytics/summary")
def get_analytics_summary(
    request: AnalyticsRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Get traffic analytics summary for a route or all routes.

    Returns: average delay, peak hours, delay trends, weather correlation.
    """
    if COLLECTION is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    try:
        start_dt = datetime.fromisoformat(request.start_date)
        end_dt = datetime.fromisoformat(request.end_date)
    except ValueError:
        raise ValidationError("Invalid date format. Use ISO format (YYYY-MM-DD)")

    if end_dt <= start_dt:
        raise ValidationError("end_date must be after start_date")

    # Build query
    query = {
        "collection_timestamp": {"$gte": start_dt, "$lte": end_dt},
        "traffic_delay_min": {"$ne": None}
    }
    if request.route:
        if request.route not in ROUTES:
            raise ValidationError(f"Invalid route. Must be one of: {ROUTES}")
        query["route"] = request.route

    # Aggregate pipeline
    pipeline = [
        {"$match": query},
        {"$group": {
            "_id": "$route",
            "avg_delay": {"$avg": "$traffic_delay_min"},
            "max_delay": {"$max": "$traffic_delay_min"},
            "min_delay": {"$min": "$traffic_delay_min"},
            "count": {"$sum": 1},
            "avg_normal_eta": {"$avg": "$normal_eta_min"},
            "avg_traffic_eta": {"$avg": "$traffic_eta_min"},
        }},
        {"$sort": {"_id": 1}}
    ]

    results = list(COLLECTION.aggregate(pipeline))

    # Hourly breakdown if requested
    hourly_data = []
    if request.granularity == "hourly":
        hourly_pipeline = [
            {"$match": query},
            {"$group": {
                "_id": {
                    "route": "$route",
                    "hour": {"$hour": "$collection_timestamp"}
                },
                "avg_delay": {"$avg": "$traffic_delay_min"},
                "count": {"$sum": 1}
            }},
            {"$sort": {"_id.route": 1, "_id.hour": 1}}
        ]
        hourly_results = list(COLLECTION.aggregate(hourly_pipeline))
        hourly_data = [
            {
                "route": item["_id"]["route"],
                "hour": item["_id"]["hour"],
                "avg_delay_min": round(item["avg_delay"], 2),
                "observations": item["count"]
            }
            for item in hourly_results
        ]

    # Daily breakdown
    daily_pipeline = [
        {"$match": query},
        {"$group": {
            "_id": {
                "route": "$route",
                "date": {"$dateToString": {"format": "%Y-%m-%d", "date": "$collection_timestamp"}}
            },
            "avg_delay": {"$avg": "$traffic_delay_min"},
            "max_delay": {"$max": "$traffic_delay_min"},
            "count": {"$sum": 1}
        }},
        {"$sort": {"_id.date": 1}}
    ]
    daily_results = list(COLLECTION.aggregate(daily_pipeline))
    daily_data = [
        {
            "route": item["_id"]["route"],
            "date": item["_id"]["date"],
            "avg_delay_min": round(item["avg_delay"], 2),
            "max_delay_min": round(item["max_delay"], 2),
            "observations": item["count"]
        }
        for item in daily_results
    ]

    # Weather correlation (if weather data available)
    weather_correlation = []
    weather_pipeline = [
        {"$match": {**query, "origin_temperature_c": {"$ne": None}}},
        {"$group": {
            "_id": "$route",
            "avg_temp": {"$avg": "$origin_temperature_c"},
            "avg_humidity": {"$avg": "$origin_humidity_percent"},
            "avg_rain": {"$avg": "$origin_rain_mm"},
            "avg_delay": {"$avg": "$traffic_delay_min"},
            "count": {"$sum": 1}
        }}
    ]
    weather_results = list(COLLECTION.aggregate(weather_pipeline))
    weather_correlation = [
        {
            "route": item["_id"],
            "avg_temperature_c": round(item["avg_temp"], 1),
            "avg_humidity_percent": round(item["avg_humidity"], 1),
            "avg_rain_mm": round(item["avg_rain"], 2),
            "avg_delay_min": round(item["avg_delay"], 2),
            "observations": item["count"]
        }
        for item in weather_results
    ]

    return {
        "period": {
            "start": request.start_date,
            "end": request.end_date,
            "granularity": request.granularity
        },
        "route_filter": request.route,
        "summary": [
            {
                "route": item["_id"],
                "avg_delay_min": round(item["avg_delay"], 2),
                "max_delay_min": round(item["max_delay"], 2),
                "min_delay_min": round(item["min_delay"], 2),
                "observations": item["count"],
                "avg_normal_eta_min": round(item.get("avg_normal_eta", 0), 2),
                "avg_traffic_eta_min": round(item.get("avg_traffic_eta", 0), 2),
            }
            for item in results
        ],
        "hourly_breakdown": hourly_data,
        "daily_breakdown": daily_data,
        "weather_correlation": weather_correlation,
    }


@app.get("/analytics/peak-hours")
def get_peak_hours(
    route: str | None = None,
    days: int = 30,
    current_user: dict = Depends(get_current_user)
):
    """Get peak traffic hours for a route."""
    if COLLECTION is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    from datetime import timedelta
    start_dt = datetime.now() - timedelta(days=days)

    query = {
        "collection_timestamp": {"$gte": start_dt},
        "traffic_delay_min": {"$ne": None}
    }
    if route:
        if route not in ROUTES:
            raise ValidationError(f"Invalid route. Must be one of: {ROUTES}")
        query["route"] = route

    pipeline = [
        {"$match": query},
        {"$group": {
            "_id": {
                "route": "$route",
                "hour": {"$hour": "$collection_timestamp"},
                "day_of_week": {"$dayOfWeek": "$collection_timestamp"}
            },
            "avg_delay": {"$avg": "$traffic_delay_min"},
            "count": {"$sum": 1}
        }},
        {"$sort": {"_id.route": 1, "_id.day_of_week": 1, "_id.hour": 1}}
    ]

    results = list(COLLECTION.aggregate(pipeline))

    # Organize by route
    peak_data = {}
    for item in results:
        route_name = item["_id"]["route"]
        if route_name not in peak_data:
            peak_data[route_name] = {"weekday": {}, "weekend": {}}

        day_type = "weekend" if item["_id"]["day_of_week"] in [1, 7] else "weekday"
        hour = item["_id"]["hour"]

        if hour not in peak_data[route_name][day_type]:
            peak_data[route_name][day_type][hour] = []
        peak_data[route_name][day_type][hour].append(item["avg_delay"])

    # Calculate averages
    formatted = {}
    for route_name, day_types in peak_data.items():
        formatted[route_name] = {}
        for day_type, hours in day_types.items():
            formatted[route_name][day_type] = [
                {
                    "hour": hour,
                    "avg_delay_min": round(sum(delays) / len(delays), 2)
                }
                for hour, delays in sorted(hours.items())
            ]

    return {
        "period_days": days,
        "route_filter": route,
        "peak_hours": formatted
    }


# ==========================================
# NEW ENDPOINTS - ALERTS
# ==========================================

@app.post("/alerts/rules")
def create_alert_rule(
    request: AlertRuleRequest,
    current_user: dict = Depends(get_current_user)
):
    """Create a new alert rule for traffic conditions."""
    if COLLECTION is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    if request.route not in ROUTES:
        raise ValidationError(f"Invalid route. Must be one of: {ROUTES}")

    valid_conditions = ["delay_exceeds", "delay_below", "weather_change"]
    if request.condition not in valid_conditions:
        raise ValidationError(f"Invalid condition. Must be one of: {valid_conditions}")

    valid_channels = ["email", "push", "webhook"]
    for channel in request.notification_channels:
        if channel not in valid_channels:
            raise ValidationError(f"Invalid notification channel: {channel}")

    # Check if alerts collection exists, create if not
    alerts_collection = db["alert_rules"]

    rule = {
        "user_id": str(current_user["_id"]),
        "name": request.name,
        "route": request.route,
        "condition": request.condition,
        "threshold": request.threshold,
        "notification_channels": request.notification_channels,
        "created_at": datetime.now(),
        "is_active": True,
    }

    result = alerts_collection.insert_one(rule)
    rule["_id"] = str(result.inserted_id)

    return {
        "message": "Alert rule created successfully",
        "rule": rule
    }


@app.get("/alerts/rules")
def get_alert_rules(current_user: dict = Depends(get_current_user)):
    """Get all alert rules for the current user."""
    if db is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    alerts_collection = db["alert_rules"]
    rules = list(alerts_collection.find(
        {"user_id": str(current_user["_id"])},
        {"_id": 1, "name": 1, "route": 1, "condition": 1, "threshold": 1,
         "notification_channels": 1, "created_at": 1, "is_active": 1}
    ))

    for rule in rules:
        rule["_id"] = str(rule["_id"])

    return {
        "total_rules": len(rules),
        "rules": rules
    }


@app.delete("/alerts/rules/{rule_id}")
def delete_alert_rule(rule_id: str, current_user: dict = Depends(get_current_user)):
    """Delete an alert rule."""
    if db is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    from bson import ObjectId
    alerts_collection = db["alert_rules"]

    result = alerts_collection.delete_one({
        "_id": ObjectId(rule_id),
        "user_id": str(current_user["_id"])
    })

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Alert rule not found")

    return {"message": "Alert rule deleted successfully"}


@app.get("/alerts/check")
def check_alerts(
    route: str | None = None,
    current_user: dict = Depends(get_current_user)
):
    """Check current traffic conditions against user's alert rules."""
    if db is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    alerts_collection = db["alert_rules"]
    rules = list(alerts_collection.find({
        "user_id": str(current_user["_id"]),
        "is_active": True
    }))

    if route:
        rules = [r for r in rules if r["route"] == route]

    triggered_alerts = []

    for rule in rules:
        # Get latest observation for this route
        latest = COLLECTION.find_one(
            {"route": rule["route"], "traffic_delay_min": {"$ne": None}},
            sort=[("collection_timestamp", -1)]
        )

        if not latest:
            continue

        current_delay = latest["traffic_delay_min"]
        triggered = False
        message = ""

        if rule["condition"] == "delay_exceeds" and current_delay > rule["threshold"]:
            triggered = True
            message = f"Delay on {rule['route']} is {current_delay:.1f} min (threshold: {rule['threshold']} min)"
        elif rule["condition"] == "delay_below" and current_delay < rule["threshold"]:
            triggered = True
            message = f"Delay on {rule['route']} dropped to {current_delay:.1f} min (threshold: {rule['threshold']} min)"

        if triggered:
            triggered_alerts.append({
                "rule_id": str(rule["_id"]),
                "rule_name": rule["name"],
                "route": rule["route"],
                "condition": rule["condition"],
                "threshold": rule["threshold"],
                "current_value": current_delay,
                "message": message,
                "timestamp": datetime.now().isoformat(),
                "notification_channels": rule["notification_channels"]
            })

    return {
        "checked_rules": len(rules),
        "triggered_alerts": triggered_alerts,
        "checked_at": datetime.now().isoformat()
    }


# ==========================================
# NEW ENDPOINTS - LANDMARKS
# ==========================================

@app.post("/landmarks/timeline")
def get_landmark_timeline(
    request: LandmarkTimelineRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Get landmark-based timeline for a route on a specific date.
    Shows expected delay at each landmark throughout the day.
    """
    if COLLECTION is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    if request.route not in ROUTES:
        raise ValidationError(f"Invalid route. Must be one of: {ROUTES}")

    try:
        target_date = datetime.fromisoformat(request.date).date()
    except ValueError:
        raise ValidationError("Invalid date format. Use YYYY-MM-DD")

    # Get all observations for this route on this date
    start_dt = datetime.combine(target_date, datetime.min.time())
    end_dt = datetime.combine(target_date, datetime.max.time())

    observations = list(COLLECTION.find({
        "route": request.route,
        "collection_timestamp": {"$gte": start_dt, "$lte": end_dt},
        "traffic_delay_min": {"$ne": None}
    }).sort("collection_timestamp", 1))

    if not observations:
        return {
            "route": request.route,
            "date": request.date,
            "message": "No observations found for this route on this date",
            "timeline": []
        }

    landmarks = get_route_landmarks(request.route)

    # Build timeline - interpolate delays at each landmark for each observation
    timeline = []
    for obs in observations:
        timestamp = obs["collection_timestamp"]
        base_delay = obs["traffic_delay_min"]
        distance_km = obs.get("distance_km", 0)
        normal_eta = obs.get("normal_eta_min", 0)

        # Calculate delay at each landmark proportionally
        landmark_delays = []
        for landmark in landmarks:
            proportion = landmark["distance_km"] / distance_km if distance_km > 0 else 0
            proportion = min(max(proportion, 0), 1)  # Clamp 0-1
            estimated_delay = base_delay * proportion
            landmark_delays.append({
                "landmark": landmark["name"],
                "distance_km": landmark["distance_km"],
                "type": landmark["type"],
                "estimated_delay_min": round(estimated_delay, 2),
                "cumulative_eta_min": round(normal_eta * proportion + estimated_delay, 2)
            })

        timeline.append({
            "timestamp": timestamp.isoformat(),
            "base_delay_min": round(base_delay, 2),
            "normal_eta_min": normal_eta,
            "landmarks": landmark_delays
        })

    return {
        "route": request.route,
        "date": request.date,
        "total_observations": len(observations),
        "landmarks": [lm["name"] for lm in landmarks],
        "timeline": timeline
    }


@app.get("/landmarks/{route_name}")
def get_route_landmarks_endpoint(route_name: str):
    """Get landmarks for a specific route."""
    if route_name not in ROUTES:
        raise HTTPException(status_code=404, detail="Route not found")

    landmarks = get_route_landmarks(route_name)
    return {
        "route": route_name,
        "landmarks": landmarks
    }


# ==========================================
# NEW ENDPOINTS - RECOMMENDATIONS
# ==========================================

@app.post("/recommendations/route")
def get_route_recommendation(
    request: RecommendationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Get route recommendations based on current traffic and preferences.
    """
    origin = request.origin.strip()
    destination = request.destination.strip()

    if not origin or not destination:
        raise ValidationError("Origin and destination are required.")

    if origin.lower() == destination.lower():
        raise ValidationError("Origin and destination must be different.")

    route_info = {"origin": origin, "destination": destination}

    # Get live traffic options
    try:
        traffic_options = collect_traffic(route_info)
    except Exception as error:
        raise ExternalServiceError("Google Routes API", str(error))

    if not traffic_options:
        raise ServiceUnavailableError("Google Routes API", "No routes found")

    # Get weather
    try:
        weather = collect_route_weather(route_info)
    except Exception as error:
        logger.warning(f"Weather fetch failed: {error}")
        weather = {}

    now = datetime.now()
    preferences = request.preferences
    avoid_tolls = preferences.get("avoid_tolls", False)
    avoid_highways = preferences.get("avoid_highways", False)
    prefer_fastest = preferences.get("prefer_fastest", True)

    recommendations = []

    for option in traffic_options:
        # Check route properties from steps
        steps = option.get("steps", [])
        has_tolls = any("toll" in str(step).lower() for step in steps)
        has_highways = any(
            any(kw in str(step).lower() for kw in ["highway", "expressway", "freeway"])
            for step in steps
        )

        # Apply preferences
        score = 0
        if prefer_fastest:
            # Lower traffic ETA = higher score
            score += 1000 / max(option["traffic_eta_min"], 1)
        if avoid_tolls and not has_tolls:
            score += 100
        if avoid_highways and not has_highways:
            score += 50

        # Check if matches trained route for ML predictions
        training_route = match_training_route(origin, destination)
        ml_predictions = None
        if training_route and len(MODELS) == 3:
            features = build_live_prediction_features(
                training_route,
                float(option["traffic_delay_min"]),
                weather,
                now
            )
            if features is not None:
                ml_predictions = {}
                for horizon, artifact in MODELS.items():
                    pred = max(0.0, float(artifact["model"].predict(features)[0]))
                    ml_predictions[f"{horizon}_minute"] = round(pred, 2)

        recommendations.append({
            "route_option": option["route_option_index"],
            "distance_km": option["distance_km"],
            "normal_eta_min": option["normal_eta_min"],
            "traffic_eta_min": option["traffic_eta_min"],
            "traffic_delay_min": option["traffic_delay_min"],
            "has_tolls": has_tolls,
            "has_highways": has_highways,
            "preference_score": round(score, 2),
            "ml_predictions": ml_predictions,
            "steps": steps,
            "estimated_arrival": (now + pd.Timedelta(minutes=option["traffic_eta_min"])).isoformat()
        })

    # Sort by preference score (highest first)
    recommendations.sort(key=lambda x: x["preference_score"], reverse=True)

    # Determine best match
    best = recommendations[0] if recommendations else None

    return {
        "origin": origin,
        "destination": destination,
        "request_timestamp": now.isoformat(),
        "preferences": preferences,
        "total_options": len(recommendations),
        "recommended_route": best,
        "all_options": recommendations,
        "note": "Recommendations based on live traffic and user preferences"
    }


# ==========================================
# NEW ENDPOINTS - USER SETTINGS
# ==========================================

@app.get("/settings")
def get_user_settings(current_user: dict = Depends(get_current_user)):
    """Get current user settings."""
    if db is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    settings_collection = db["user_settings"]
    user_settings = settings_collection.find_one({"user_id": str(current_user["_id"])})

    if not user_settings:
        # Return defaults
        return {
            "user_id": str(current_user["_id"]),
            "email": current_user["email"],
            "notification_preferences": {
                "email_alerts": True,
                "push_alerts": False,
                "daily_summary": False,
            },
            "preferred_routes": [],
            "default_vehicle_type": "car",
            "theme": "light",
            "units": "metric"
        }

    user_settings["_id"] = str(user_settings["_id"])
    return user_settings


@app.put("/settings")
def update_user_settings(
    request: SettingsUpdateRequest,
    current_user: dict = Depends(get_current_user)
):
    """Update user settings."""
    if db is None:
        raise ServiceUnavailableError("Database", "Database connection not available")

    settings_collection = db["user_settings"]

    update_data = {}
    if request.notification_preferences is not None:
        update_data["notification_preferences"] = request.notification_preferences
    if request.preferred_routes is not None:
        # Validate routes
        for route in request.preferred_routes:
            if route not in ROUTES:
                raise ValidationError(f"Invalid route: {route}")
        update_data["preferred_routes"] = request.preferred_routes
    if request.vehicle_type is not None:
        valid_vehicles = ["car", "bike", "truck", "bus"]
        if request.vehicle_type.lower() not in valid_vehicles:
            raise ValidationError(f"Invalid vehicle_type. Must be one of: {valid_vehicles}")
        update_data["default_vehicle_type"] = request.vehicle_type.lower()
    if request.email is not None:
        update_data["email"] = request.email
    if request.password is not None:
        from auth import hash_password
        update_data["hashed_password"] = hash_password(request.password)

    if update_data:
        update_data["updated_at"] = datetime.now()
        settings_collection.update_one(
            {"user_id": str(current_user["_id"])},
            {"$set": update_data},
            upsert=True
        )

    return get_user_settings(current_user)


# ==========================================
# DATA COLLECTION ENDPOINT (Admin/Internal)
# ==========================================

@app.post("/admin/collect-data")
def trigger_data_collection(current_user: dict = Depends(get_current_user)):
    """Manually trigger data collection for all routes."""
    # In production, add admin role check here
    from synchronized_collector import main as collect_main
    try:
        collect_main()
        return {"message": "Data collection completed successfully"}
    except Exception as e:
        raise InternalError(f"Data collection failed: {e}")


# ==========================================
# MAIN ENTRY POINT
# ==========================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )