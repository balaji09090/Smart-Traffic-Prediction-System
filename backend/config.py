"""
Configuration management for Smart Traffic Prediction System.

Loads all settings from environment variables with sensible defaults.
No hardcoded secrets or credentials.
"""

import os
from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Project paths
    PROJECT_DIR: Path = Path(__file__).resolve().parent.parent
    BACKEND_DIR: Path = Path(__file__).resolve().parent
    MODEL_DIR: Path = BACKEND_DIR / "models" / "gradient"

    # Application
    APP_NAME: str = "SMART TRAFFIC PREDICTION API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # CORS - React frontend origins (comma-separated in env)
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # MongoDB
    MONGODB_URI: str = Field(
        default="",
        description="MongoDB Atlas connection string"
    )
    MONGODB_DATABASE: str = "smart_traffic"
    MONGODB_TLS_CA_FILE: str = Field(
        default="",
        description="Path to CA certificate file for MongoDB TLS"
    )

    # JWT Authentication
    JWT_SECRET_KEY: str = Field(
        default="",
        description="Secret key for JWT token signing (HS256). Must be set in production."
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 7 * 24 * 60  # 7 days
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Google Routes API / Google Maps API
    GOOGLE_ROUTES_API_KEY: str = Field(
        default="",
        description="Google Cloud Routes API key"
    )
    GOOGLE_MAPS_API_KEY: str = Field(
        default="",
        description="Google Maps API key (alias for routes)"
    )

    # Open-Meteo Weather API (no key required)
    OPEN_METEO_GEOCODING_URL: str = "https://geocoding-api.open-meteo.com/v1/search"
    OPEN_METEO_WEATHER_URL: str = "https://api.open-meteo.com/v1/forecast"

    # Data collection
    DATA_COLLECTION_INTERVAL_MINUTES: int = 15
    TRAFFIC_DATA_CSV_PATH: Path = PROJECT_DIR / "traffic_data.csv"
    WEATHER_DATA_CSV_PATH: Path = PROJECT_DIR / "weather_data.csv"

    # ML Models
    MODEL_HORIZONS: list[int] = [15, 30, 60]
    FEATURES: list[str] = [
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

    # Training routes
    ROUTES: list[str] = [
        "Pune-Hinjewadi",
        "Wakad-Hinjewadi",
        "Baner-Hinjewadi",
        "Pune-Kharadi",
        "Pune-Hadapsar",
        "Kothrud-Shivajinagar",
    ]

    # Route configurations for matching
    ROUTE_CONFIGS: list[dict] = [
        {
            "route": "Pune-Hinjewadi",
            "origin": "Pune, Maharashtra, India",
            "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India"
        },
        {
            "route": "Wakad-Hinjewadi",
            "origin": "Wakad, Pune, Maharashtra, India",
            "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India"
        },
        {
            "route": "Baner-Hinjewadi",
            "origin": "Baner, Pune, Maharashtra, India",
            "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India"
        },
        {
            "route": "Pune-Kharadi",
            "origin": "Pune, Maharashtra, India",
            "destination": "Kharadi, Pune, Maharashtra, India"
        },
        {
            "route": "Pune-Hadapsar",
            "origin": "Pune, Maharashtra, India",
            "destination": "Hadapsar, Pune, Maharashtra, India"
        },
        {
            "route": "Kothrud-Shivajinagar",
            "origin": "Kothrud, Pune, Maharashtra, India",
            "destination": "Shivajinagar, Pune, Maharashtra, India"
        }
    ]

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # Rate limiting (optional)
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def model_files(self) -> dict[int, str]:
        """Map horizon to model filename."""
        return {
            15: "traffic_model_gradient_15min.joblib",
            30: "traffic_model_gradient_30min.joblib",
            60: "traffic_model_gradient_60min.joblib",
        }

    def validate_required(self) -> list[str]:
        """Validate required settings are configured. Returns list of missing settings."""
        missing = []
        if not self.MONGODB_URI:
            missing.append("MONGODB_URI")
        if not self.JWT_SECRET_KEY:
            missing.append("JWT_SECRET_KEY")
        if not self.GOOGLE_ROUTES_API_KEY and not self.GOOGLE_MAPS_API_KEY:
            missing.append("GOOGLE_ROUTES_API_KEY (or GOOGLE_MAPS_API_KEY)")
        return missing


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Export commonly used settings
settings = get_settings()