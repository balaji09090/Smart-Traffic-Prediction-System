import json
import time
import csv
import os
from pathlib import Path
from datetime import datetime, timedelta, time as dt_time
from zoneinfo import ZoneInfo
from uuid import uuid4

import requests
from dotenv import load_dotenv

from route_config import ROUTES
from weather_collector import get_coordinates, get_weather

# MongoDB integration (optional - will not interrupt collection if unavailable)
try:
    import sys
    PROJECT_DIR = Path(__file__).resolve().parent.parent
    BACKEND_DIR = PROJECT_DIR / "backend"
    sys.path.insert(0, str(BACKEND_DIR))
    from database import db
    from mongo_storage import save_observations
    MONGO_AVAILABLE = True
except Exception as e:
    print(f"MongoDB integration not available: {e}")
    MONGO_AVAILABLE = False
    db = None
    save_observations = None


# ===================================
# PROJECT CONFIGURATION
# ===================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

# Existing historical dataset: do not change its schema.
OUTPUT_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

# Separate dataset for Google alternative routes.
ALTERNATIVES_FILE = PROJECT_DIR / "traffic_weather_alternatives.csv"

# Detailed Google route steps.
ROUTE_DETAILS_FILE = PROJECT_DIR / "route_step_details.jsonl"

load_dotenv(PROJECT_DIR / ".env")

# Try GOOGLE_ROUTES_API_KEY first, fall back to GOOGLE_MAPS_API_KEY
API_KEY = os.getenv("GOOGLE_ROUTES_API_KEY") or os.getenv("GOOGLE_MAPS_API_KEY")

if not API_KEY:
    raise SystemExit("Google Maps API key not found in .env (set GOOGLE_ROUTES_API_KEY or GOOGLE_MAPS_API_KEY)")
# Cache locality lookups to reduce repeated Google Geocoding API calls.
LOCALITY_CACHE = {}


def reverse_geocode_locality(latitude, longitude):
    if latitude is None or longitude is None:
        return None

    # Round coordinates to reduce duplicate lookups.
    cache_key = (round(latitude, 3), round(longitude, 3))

    if cache_key in LOCALITY_CACHE:
        return LOCALITY_CACHE[cache_key]

    try:
        response = requests.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={
                "latlng": f"{latitude},{longitude}",
                "key": API_KEY
            },
            timeout=10
        )

        response.raise_for_status()
        data = response.json()

        if data.get("status") != "OK":
            return None

        for result in data.get("results", []):
            for component in result.get("address_components", []):
                types = component.get("types", [])

                if any(
                    location_type in types
                    for location_type in [
                        "neighborhood",
                        "sublocality_level_1",
                        "locality",
                        "administrative_area_level_3"
                    ]
                ):
                    name = component.get("long_name")

                    if name:
                        LOCALITY_CACHE[cache_key] = name
                        return name

    except requests.RequestException as error:
        print("Reverse geocoding failed:", error)

    return None
# Cache locality lookups to reduce repeated API calls.
LOCALITY_CACHE = {}


def reverse_geocode_locality(latitude, longitude):
    if latitude is None or longitude is None:
        return None

    cache_key = (round(latitude, 3), round(longitude, 3))

    if cache_key in LOCALITY_CACHE:
        return LOCALITY_CACHE[cache_key]

    try:
        response = requests.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={
                "latlng": f"{latitude},{longitude}",
                "key": API_KEY
            },
            timeout=10
        )

        response.raise_for_status()
        data = response.json()

        if data.get("status") != "OK":
            return None

        preferred_types = [
            "neighborhood",
            "sublocality_level_1",
            "locality",
            "administrative_area_level_3"
        ]

        for result in data.get("results", []):
            for component in result.get("address_components", []):
                if any(
                    item in component.get("types", [])
                    for item in preferred_types
                ):
                    name = component.get("long_name")

                    if name:
                        LOCALITY_CACHE[cache_key] = name
                        return name

    except requests.RequestException as error:
        print("Reverse geocoding failed:", error)

    return None

# ===================================
# AUTOMATIC COLLECTION SCHEDULE
# ===================================

IST = ZoneInfo("Asia/Kolkata")

SESSION_WINDOWS = [
    (dt_time(7, 0), dt_time(10, 0)),
    (dt_time(12, 0), dt_time(15, 0)),
    (dt_time(17, 0), dt_time(21, 0))
]

COLLECTION_INTERVAL = 300
RUN_DURATION = timedelta(days=7)


# ===================================
# GOOGLE ROUTES API CONFIGURATION
# ===================================

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

HEADERS = {
    "Content-Type": "application/json",
    "X-Goog-Api-Key": API_KEY,
    "X-Goog-FieldMask": (
        "routes.duration,"
        "routes.staticDuration,"
        "routes.distanceMeters,"
        "routes.legs.distanceMeters,"
        "routes.legs.staticDuration,"
        "routes.legs.startLocation,"
        "routes.legs.endLocation,"
        "routes.legs.steps.distanceMeters,"
        "routes.legs.steps.staticDuration,"
        "routes.legs.steps.startLocation,"
        "routes.legs.steps.endLocation,"
        "routes.legs.steps.navigationInstruction"
    )
}


# ===================================
# CSV CONFIGURATION
# ===================================

CSV_COLUMNS = [
    "cycle_id",
    "collection_timestamp",
    "route",
    "traffic_timestamp",
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min",
    "origin_weather_timestamp",
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_weather_code",
    "origin_wind_speed_kmh",
    "origin_visibility_m",
    "destination_weather_timestamp",
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_weather_code",
    "destination_wind_speed_kmh",
    "destination_visibility_m"
]


ALTERNATIVE_CSV_COLUMNS = [
    "cycle_id",
    "collection_timestamp",
    "base_route",
    "route",
    "route_option_index",
    "route_option_type",
    "traffic_timestamp",
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min",
    "origin_weather_timestamp",
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_weather_code",
    "origin_wind_speed_kmh",
    "origin_visibility_m",
    "destination_weather_timestamp",
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_weather_code",
    "destination_wind_speed_kmh",
    "destination_visibility_m"
]


# ===================================
# COORDINATE CACHE
# ===================================

COORDINATE_CACHE = {}


def get_cached_coordinates(location_name):

    if location_name not in COORDINATE_CACHE:
        COORDINATE_CACHE[location_name] = get_coordinates(
            location_name
        )

    return COORDINATE_CACHE[location_name]


# ===================================
# WEATHER COLLECTION
# ===================================

def collect_location_weather(location_name):

    latitude, longitude = get_cached_coordinates(location_name)

    weather = get_weather(latitude, longitude)

    return {
        "timestamp": weather.get("time", ""),
        "temperature_c": weather.get("temperature_2m"),
        "humidity_percent": weather.get("relative_humidity_2m"),
        "precipitation_mm": weather.get("precipitation"),
        "rain_mm": weather.get("rain"),
        "weather_code": weather.get("weather_code"),
        "wind_speed_kmh": weather.get("wind_speed_10m"),
        "visibility_m": weather.get("visibility")
    }


# ===================================
# DURATION CONVERSION
# ===================================

def duration_to_minutes(duration):

    if not duration:
        raise ValueError("Google returned an empty route duration.")

    if isinstance(duration, str) and duration.endswith("s"):
        seconds = float(duration[:-1])
    else:
        seconds = float(duration)

    return seconds / 60


# ===================================
# ROUTE STEP EXTRACTION
# ===================================

def extract_route_steps(route_data):

    extracted_steps = []
    step_number = 0

    for leg_index, leg in enumerate(
        route_data.get("legs", []), start=1
    ):

        for step in leg.get("steps", []):

            step_number += 1

            navigation = step.get("navigationInstruction") or {}

            start_location = (
                step.get("startLocation", {}).get("latLng", {})
            )

            end_location = (
                step.get("endLocation", {}).get("latLng", {})
            )

            distance_m = step.get("distanceMeters")
            normal_duration = step.get("staticDuration")

            extracted_steps.append({
                "leg_index": leg_index,
                "step_number": step_number,
                "instruction": navigation.get("instructions", ""),
                "maneuver": navigation.get("maneuver"),
                "distance_m": distance_m,
                "distance_km": (
                    round(distance_m / 1000, 3)
                    if distance_m is not None else None
                ),
                "traffic_duration_min": None,
                "normal_duration_min": (
                    duration_to_minutes(normal_duration)
                    if normal_duration else None
                ),
                "start_lat": start_location.get("latitude"),
                "start_lng": start_location.get("longitude"),
                "end_lat": end_location.get("latitude"),
                "end_lng": end_location.get("longitude")
            })

    return extracted_steps


# ===================================
# TRAFFIC COLLECTION WITH ALTERNATIVES
# ===================================

def collect_traffic(route_info):

    request_data = {
        "origin": {
            "address": route_info["origin"]
        },
        "destination": {
            "address": route_info["destination"]
        },
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "computeAlternativeRoutes": True
    }

    response = requests.post(
        URL,
        headers=HEADERS,
        json=request_data,
        timeout=30
    )

    response.raise_for_status()

    result = response.json()
    routes = result.get("routes", [])

    if not routes:
        raise ValueError("Google returned no routes.")

    collected_routes = []

    for index, route_data in enumerate(routes, start=1):

        try:
            distance_km = (
                float(route_data["distanceMeters"]) / 1000
            )

            traffic_minutes = duration_to_minutes(
                route_data["duration"]
            )

            normal_minutes = duration_to_minutes(
                route_data["staticDuration"]
            )

            route_record = {
                "route_option_index": index,
                "distance_km": round(distance_km, 2),
                "normal_eta_min": round(normal_minutes, 2),
                "traffic_eta_min": round(traffic_minutes, 2),
                "traffic_delay_min": round(
                    traffic_minutes - normal_minutes, 2
                ),
                "steps": extract_route_steps(route_data)
            }

            collected_routes.append(route_record)

            print(
                f"Route option {index}: "
                f"{route_record['distance_km']} km | "
                f"Normal ETA: {route_record['normal_eta_min']} min | "
                f"Traffic ETA: {route_record['traffic_eta_min']} min"
            )

        except (KeyError, TypeError, ValueError) as error:

            print(
                f"Skipping invalid route option {index}:",
                error
            )

    if not collected_routes:
        raise ValueError("Google returned no usable route options.")

    return collected_routes
# ===================================
# WEATHER RECORD HELPER
# ===================================

def collect_route_weather(route_info):

    weather_data = {}

    locations = [
        ("origin", route_info["origin"]),
        ("destination", route_info["destination"])
    ]

    for role, location_name in locations:

        try:
            weather = collect_location_weather(location_name)

            for key, value in weather.items():

                if key == "timestamp":
                    column_name = f"{role}_weather_timestamp"
                else:
                    column_name = f"{role}_{key}"

                weather_data[column_name] = value

            print(
                f"{role.capitalize()} weather collected successfully."
            )

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError
        ) as error:

            print(
                f"{role.capitalize()} weather collection failed:",
                error
            )

    return weather_data


# ===================================
# SAVE DETAILED ROUTE STEPS
# ===================================

def save_route_details(
    cycle_id,
    cycle_timestamp,
    base_route,
    route_name,
    route_data,
    route_type
):

    details = {
        "cycle_id": cycle_id,
        "collection_timestamp": cycle_timestamp,
        "base_route": base_route,
        "route": route_name,
        "route_option_index": route_data["route_option_index"],
        "route_option_type": route_type,
        "distance_km": route_data["distance_km"],
        "normal_eta_min": route_data["normal_eta_min"],
        "traffic_eta_min": route_data["traffic_eta_min"],
        "traffic_delay_min": route_data["traffic_delay_min"],
        "steps": route_data.get("steps", [])
    }
    ROUTE_DETAILS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        ROUTE_DETAILS_FILE,
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(details, ensure_ascii=False) + "\n"
        )

    print(
        f"Saved {len(details['steps'])} steps for {route_name}"
    )


# ===================================
# COMBINE TRAFFIC AND WEATHER DATA
# ===================================

def collect_route_observation(
    route_info,
    cycle_id,
    cycle_timestamp
):

    route_name = route_info["route"]

    print("\n-----------------------------------")
    print("Collecting:", route_name)
    print("-----------------------------------")

    primary_record = {
        "cycle_id": cycle_id,
        "collection_timestamp": cycle_timestamp,
        "route": route_name
    }

    alternative_records = []

    # Collect traffic and alternative routes.
    try:
        traffic_routes = collect_traffic(route_info)

        traffic_timestamp = datetime.now(IST).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        # First returned route remains the primary route.
        primary_traffic = traffic_routes[0]

        primary_record["traffic_timestamp"] = traffic_timestamp

        for key, value in primary_traffic.items():

            if key != "route_option_index":
                primary_record[key] = value

        print("Primary traffic data collected successfully.")

        save_route_details(
            cycle_id=cycle_id,
            cycle_timestamp=cycle_timestamp,
            base_route=route_name,
            route_name=route_name,
            route_data=primary_traffic,
            route_type="primary"
        )

        # Additional returned routes go into a separate CSV.
        for route_data in traffic_routes[1:]:

            option_index = route_data["route_option_index"]

            alternative_name = (
                f"{route_name}-ALT-{option_index:02d}"
            )

            alternative_record = {
                "cycle_id": cycle_id,
                "collection_timestamp": cycle_timestamp,
                "base_route": route_name,
                "route": alternative_name,
                "route_option_index": option_index,
                "route_option_type": "alternative",
                "traffic_timestamp": traffic_timestamp
            }

            for key, value in route_data.items():

                if key != "route_option_index":
                    alternative_record[key] = value

            alternative_records.append(alternative_record)

            save_route_details(
                cycle_id=cycle_id,
                cycle_timestamp=cycle_timestamp,
                base_route=route_name,
                route_name=alternative_name,
                route_data=route_data,
                route_type="alternative"
            )

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError
    ) as error:

        print("Traffic collection failed:", error)

    # Collect weather once for the configured origin/destination.
    weather_data = collect_route_weather(route_info)

    # Add weather to the primary historical observation.
    primary_record.update(weather_data)

    # Add the same weather snapshot to each alternative route.
    for alternative_record in alternative_records:
        alternative_record.update(weather_data)

    print(
        "Alternative routes found:",
        len(alternative_records)
    )

    return primary_record, alternative_records


# ===================================
# CHECK EXISTING CSV HEADER
# ===================================

def validate_csv_header(file_path, expected_columns):

    if not file_path.exists() or file_path.stat().st_size == 0:

        print(
            f"No existing data found in {file_path.name}. "
            "A new CSV will be created."
        )

        return

    with open(
        file_path,
        "r",
        newline="",
        encoding="utf-8"
    ) as file:

        reader = csv.reader(file)
        existing_header = next(reader, [])

    if existing_header != expected_columns:

        print(
            f"\nERROR: Existing CSV columns do not match "
            f"the expected columns in {file_path.name}."
        )

        print("\nExisting header:")
        print(existing_header)

        print("\nExpected header:")
        print(expected_columns)

        raise SystemExit(
            f"Please check {file_path.name} before collecting."
        )

    print(
        f"{file_path.name} header verified successfully."
    )


def validate_output_files():

    validate_csv_header(
        OUTPUT_FILE,
        CSV_COLUMNS
    )

    validate_csv_header(
        ALTERNATIVES_FILE,
        ALTERNATIVE_CSV_COLUMNS
    )

    print("Existing CSV data will be preserved.")


# ===================================
# SAVE DATA
# ===================================

def save_record(
    file_path,
    record,
    columns
):

    file_exists = (
        file_path.exists() and file_path.stat().st_size > 0
    )

    with open(
        file_path,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=columns,
            extrasaction="ignore"
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow(record)


def save_observation(record):

    save_record(
        OUTPUT_FILE,
        record,
        CSV_COLUMNS
    )


def save_alternative_observation(record):

    save_record(
        ALTERNATIVES_FILE,
        record,
        ALTERNATIVE_CSV_COLUMNS
    )
    # ===================================
# ONE SYNCHRONIZED COLLECTION CYCLE
# ===================================

def collect_one_cycle():

    cycle_id = str(uuid4())

    cycle_timestamp = datetime.now(IST).strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    print("\n===================================")
    print("SMART TRAFFIC PREDICTION")
    print("SYNCHRONIZED DATA COLLECTION")
    print("===================================")

    print("Cycle ID:", cycle_id)
    print("Collection started:", cycle_timestamp)

    successful_records = 0
    total_alternatives = 0
    failed_routes = 0

    for route_info in ROUTES:

        route_name = route_info["route"]

        try:
            primary_record, alternative_records = (
                collect_route_observation(
                    route_info,
                    cycle_id,
                    cycle_timestamp
                )
            )

        except Exception as error:

            failed_routes += 1

            print("\nUNEXPECTED ERROR for:", route_name)
            print("Error:", error)
            print("Continuing with the next configured route.")

            # Preserve one primary record for this route.
            primary_record = {
                "cycle_id": cycle_id,
                "collection_timestamp": cycle_timestamp,
                "route": route_name
            }

            alternative_records = []

        # Save the primary observation to CSV (primary persistence).
        save_observation(primary_record)

        if primary_record.get("traffic_timestamp"):
            successful_records += 1

        # Save alternative observations separately to CSV.
        for alternative_record in alternative_records:

            try:
                save_alternative_observation(
                    alternative_record
                )

                total_alternatives += 1

            except Exception as error:

                print(
                    "Alternative record saving failed for",
                    alternative_record.get("route"),
                    ":",
                    error
                )

        # Also save to MongoDB if available (non-blocking, does not interrupt CSV collection).
        if MONGO_AVAILABLE and save_observations is not None:
            try:
                mongo_records = [primary_record] + alternative_records
                save_observations(mongo_records)
            except Exception as mongo_error:
                print(f"MongoDB save failed (collection continues): {mongo_error}")

    print("\n===================================")
    print("COLLECTION CYCLE COMPLETED")
    print("===================================")

    print(
        "Primary routes with traffic data:",
        successful_records
    )

    print("Configured routes:", len(ROUTES))

    print(
        "Alternative routes collected:",
        total_alternatives
    )

    print("Routes with unexpected collection errors:", failed_routes)

    print("Historical dataset:", OUTPUT_FILE)
    print("Alternative dataset:", ALTERNATIVES_FILE)
    print("Route details:", ROUTE_DETAILS_FILE)



# ===================================
# FIND CURRENT OR NEXT SESSION
# ===================================

def find_collection_session(now):

    for day_offset in range(8):

        session_date = now.date() + timedelta(
            days=day_offset
        )

        for start_time, end_time in SESSION_WINDOWS:

            session_start = datetime.combine(
                session_date,
                start_time,
                tzinfo=IST
            )

            session_end = datetime.combine(
                session_date,
                end_time,
                tzinfo=IST
            )

            if session_start <= now < session_end:
                return session_start, session_end, True

            if session_start > now:
                return session_start, session_end, False

    return None, None, False


# ===================================
# AUTOMATED SEVEN-DAY SCHEDULER
# ===================================

if __name__ == "__main__":

    validate_output_files()

    start_time = datetime.now(IST)
    end_time = start_time + RUN_DURATION

    cycle_number = 1

    print("\n===================================")
    print("SMART TRAFFIC PREDICTION")
    print("AUTOMATED 7-DAY DATA COLLECTION")
    print("===================================")

    print(
        "Started:",
        start_time.strftime("%Y-%m-%d %H:%M:%S")
    )

    print(
        "Scheduled to finish:",
        end_time.strftime("%Y-%m-%d %H:%M:%S")
    )

    print("Timezone: Asia/Kolkata")

    try:

        while datetime.now(IST) < end_time:

            now = datetime.now(IST)

            session_start, session_end, is_active = (
                find_collection_session(now)
            )

            if session_start is None:
                break

            # Wait outside collection hours.
            if not is_active:

                wait_until = min(
                    session_start,
                    end_time
                )

                wait_seconds = (
                    wait_until - now
                ).total_seconds()

                print("\nOutside collection hours.")

                print(
                    "Next session:",
                    session_start.strftime("%Y-%m-%d %H:%M")
                )

                time.sleep(
                    min(60, max(1, wait_seconds))
                )

                continue

            # Start collection during an active session.
            print("\n===================================")
            print("ACTIVE COLLECTION SESSION")
            print("===================================")

            print(
                "Session ends at:",
                session_end.strftime("%H:%M")
            )

            print("COLLECTION CYCLE:", cycle_number)

            cycle_started = time.monotonic()

            collect_one_cycle()

            cycle_number += 1

            # Maintain approximately five minutes
            # between collection cycle start times.
            elapsed_seconds = (
                time.monotonic() - cycle_started
            )

            sleep_seconds = max(
                0,
                COLLECTION_INTERVAL - elapsed_seconds
            )

            now = datetime.now(IST)

            next_check = min(
                session_end,
                end_time
            )

            remaining_seconds = (
                next_check - now
            ).total_seconds()

            if remaining_seconds > 0:

                sleep_seconds = min(
                    sleep_seconds,
                    remaining_seconds
                )

                if sleep_seconds > 0:

                    print(
                        "\nWaiting before the next collection cycle..."
                    )

                    time.sleep(sleep_seconds)

        print("\n===================================")
        print("7-DAY COLLECTION PERIOD COMPLETED")
        print("===================================")

    except KeyboardInterrupt:

        print("\nCollection stopped manually.")

    finally:

        print("Previously collected data is preserved.")
        print("Historical output:", OUTPUT_FILE)
        print("Alternative output:", ALTERNATIVES_FILE)
        print("Route details:", ROUTE_DETAILS_FILE)