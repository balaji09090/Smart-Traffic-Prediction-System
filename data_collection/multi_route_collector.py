
import csv
import os
import time
from pathlib import Path
from datetime import datetime

import requests
from dotenv import load_dotenv

from route_config import ROUTES


# -----------------------------------
# PROJECT CONFIGURATION
# -----------------------------------

PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_data.csv"

COLLECTION_INTERVAL = 300  # 5 minutes

load_dotenv(PROJECT_DIR / ".env")

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

if not API_KEY:
    print("Google Maps API key not found in .env")
    raise SystemExit(1)


# -----------------------------------
# GOOGLE ROUTES API CONFIGURATION
# -----------------------------------

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

HEADERS = {
    "Content-Type": "application/json",
    "X-Goog-Api-Key": API_KEY,
    "X-Goog-FieldMask": (
        "routes.duration,"
        "routes.staticDuration,"
        "routes.distanceMeters"
    )
}


# -----------------------------------
# CSV CONFIGURATION
# -----------------------------------

CSV_COLUMNS = [
    "timestamp",
    "route",
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min"
]


def collect_route_data(route_info):

    print("\nCollecting:", route_info["route"])

    request_data = {
        "origin": {
            "address": route_info["origin"]
        },
        "destination": {
            "address": route_info["destination"]
        },
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE"
    }

    try:

        response = requests.post(
            URL,
            headers=HEADERS,
            json=request_data,
            timeout=30
        )

        if response.status_code != 200:
            print("API Error:", response.status_code)
            print(response.text)
            return

        result = response.json()

        if not result.get("routes"):
            print("No route returned by Google.")
            return

        route_data = result["routes"][0]

        distance_km = (
            route_data["distanceMeters"] / 1000
        )

        traffic_minutes = (
            float(route_data["duration"].replace("s", "")) / 60
        )

        normal_minutes = (
            float(route_data["staticDuration"].replace("s", "")) / 60
        )

        # Preserve the signed difference.
        # Negative values are possible.
        traffic_delay = traffic_minutes - normal_minutes

        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        observation = {
            "timestamp": timestamp,
            "route": route_info["route"],
            "distance_km": round(distance_km, 2),
            "normal_eta_min": round(normal_minutes, 2),
            "traffic_eta_min": round(traffic_minutes, 2),
            "traffic_delay_min": round(traffic_delay, 2)
        }

        # Append observations without deleting old records
        file_exists = CSV_FILE.exists()

        with open(
            CSV_FILE,
            "a",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=CSV_COLUMNS
            )

            if not file_exists or CSV_FILE.stat().st_size == 0:
                writer.writeheader()

            writer.writerow(observation)

        print("Successfully collected!")
        print("Distance:", observation["distance_km"], "km")
        print("Normal ETA:", observation["normal_eta_min"], "minutes")
        print("Traffic ETA:", observation["traffic_eta_min"], "minutes")
        print("ETA Difference:", observation["traffic_delay_min"], "minutes")

    except requests.exceptions.RequestException as error:
        print("Connection error:", error)

    except (KeyError, ValueError, TypeError) as error:
        print("Unexpected API response:", error)


# -----------------------------------
# CONTINUOUS MULTI-ROUTE COLLECTION
# -----------------------------------

print("\n===================================")
print("SMART TRAFFIC PREDICTION")
print("CONTINUOUS MULTI-ROUTE COLLECTION")
print("===================================")

cycle_number = 1

try:

    while True:

        print("\n===================================")
        print("COLLECTION CYCLE:", cycle_number)
        print("Time:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        print("===================================")

        successful_routes = 0

        for route_info in ROUTES:

            collect_route_data(route_info)

            # Count successful rows by checking the CSV's last
            # written observation is not necessary here; the
            # function's printed result reports individual success.

        print("\n===================================")
        print("CYCLE", cycle_number, "COMPLETED")
        print("===================================")

        print("Next collection in 5 minutes...")
        print("Press Ctrl + C to stop collection.")

        cycle_number += 1

        time.sleep(COLLECTION_INTERVAL)

except KeyboardInterrupt:

    print("\nCollection stopped by user.")
    print("Previously collected observations are preserved.")
