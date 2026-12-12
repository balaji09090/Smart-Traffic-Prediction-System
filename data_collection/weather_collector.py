
import csv
import requests
from pathlib import Path
from datetime import datetime

from route_config import ROUTES


# Project directory
PROJECT_DIR = Path(__file__).resolve().parent.parent

OUTPUT_FILE = PROJECT_DIR / "weather_data.csv"

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


HEADERS = [
    "timestamp",
    "route",
    "location_role",
    "location",
    "latitude",
    "longitude",
    "temperature_c",
    "humidity_percent",
    "precipitation_mm",
    "rain_mm",
    "weather_code",
    "wind_speed_kmh",
    "visibility_m",
    "is_day"
]


# Known coordinates
KNOWN_COORDINATES = {
    "hinjawadi phase 1": (18.59342, 73.72985),
    "kothrud": (18.5072618, 73.8056676)
}


# ===================================
# LOCATION COORDINATES
# ===================================

def get_coordinates(location_name):

    # Normalize incoming location name
    normalized_name = (
        location_name.lower()
        .replace(",", " ")
        .replace("hinjawadi", "hinjewadi")
    )

    normalized_name = " ".join(normalized_name.split())

    # Check saved coordinates
    for saved_name, coordinates in KNOWN_COORDINATES.items():

        normalized_saved = (
            saved_name.lower()
            .replace("hinjawadi", "hinjewadi")
        )

        if normalized_saved in normalized_name:

            print("Using saved coordinates for:", location_name)

            return coordinates

    # Open-Meteo geocoding fallback
    search_name = location_name.split(",")[0].strip()

    params = {
        "name": search_name,
        "count": 10,
        "language": "en",
        "format": "json"
    }

    response = requests.get(
        GEOCODING_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    results = response.json().get("results", [])

    if not results:
        raise ValueError(
            f"Location not found: {location_name}"
        )

    for result in results:

        if (
            result.get("country_code") == "IN"
            and result.get("admin1", "").lower() == "maharashtra"
        ):

            return (
                result["latitude"],
                result["longitude"]
            )

    raise ValueError(
        f"No Maharashtra location found: {location_name}"
    )


# ===================================
# WEATHER COLLECTION
# ===================================

def get_weather(latitude, longitude):

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,relative_humidity_2m,"
            "precipitation,rain,weather_code,"
            "wind_speed_10m,visibility,is_day"
        ),
        "timezone": "Asia/Kolkata"
    }

    response = requests.get(
        WEATHER_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    return data["current"]


# ===================================
# WEATHER DATA COLLECTION
# ===================================

def collect_weather():

    print("\n================================")
    print("SMART TRAFFIC PREDICTION")
    print("LIVE WEATHER COLLECTION")
    print("================================")

    file_exists = OUTPUT_FILE.exists()

    with open(
        OUTPUT_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=HEADERS
        )

        if not file_exists or OUTPUT_FILE.stat().st_size == 0:
            writer.writeheader()

        for route in ROUTES:

            route_name = route["route"]

            print(f"\nRoute: {route_name}")

            locations = [
                ("origin", route["origin"]),
                ("destination", route["destination"])
            ]

            for role, location_name in locations:

                try:

                    latitude, longitude = get_coordinates(
                        location_name
                    )

                    weather = get_weather(
                        latitude,
                        longitude
                    )

                    timestamp = datetime.now().strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )

                    record = {
                        "timestamp": timestamp,
                        "route": route_name,
                        "location_role": role,
                        "location": location_name,
                        "latitude": latitude,
                        "longitude": longitude,
                        "temperature_c": weather.get("temperature_2m"),
                        "humidity_percent": weather.get("relative_humidity_2m"),
                        "precipitation_mm": weather.get("precipitation"),
                        "rain_mm": weather.get("rain"),
                        "weather_code": weather.get("weather_code"),
                        "wind_speed_kmh": weather.get("wind_speed_10m"),
                        "visibility_m": weather.get("visibility"),
                        "is_day": weather.get("is_day")
                    }

                    writer.writerow(record)
                    file.flush()

                    print(f"  {role.capitalize()}: collected")
                    print(
                        f"  Temperature: "
                        f"{weather.get('temperature_2m')} °C"
                    )
                    print(
                        f"  Humidity: "
                        f"{weather.get('relative_humidity_2m')}%"
                    )
                    print(
                        f"  Rain: {weather.get('rain')} mm"
                    )
                    print(
                        f"  Wind speed: "
                        f"{weather.get('wind_speed_10m')} km/h"
                    )

                except (
                    requests.RequestException,
                    ValueError,
                    KeyError
                ) as error:

                    print(
                        f"  Could not collect weather for "
                        f"{location_name}: {error}"
                    )

    print("\n================================")
    print("WEATHER COLLECTION COMPLETED")
    print("================================")
    print(f"Weather CSV: {OUTPUT_FILE}")


if __name__ == "__main__":
    collect_weather()
