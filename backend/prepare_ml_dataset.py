
from collections import defaultdict
from bisect import bisect_left
from datetime import timedelta
from pathlib import Path

import pandas as pd

from database import db


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

COLLECTION = db["traffic_observations"]

PROJECT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_DIR / "dataset"

OUTPUT_FILE = OUTPUT_DIR / "ml_training_dataset.csv"

ROUTES = [
    "Pune-Hinjewadi",
    "Wakad-Hinjewadi",
    "Baner-Hinjewadi",
    "Pune-Kharadi",
    "Pune-Hadapsar",
    "Kothrud-Shivajinagar",
]

HORIZONS = [15, 30, 60]

TOLERANCE_SECONDS = 150


# Weather fields available at prediction time
WEATHER_FEATURES = [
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
]


# ==========================================
# FUTURE OBSERVATION MATCHING
# ==========================================

def find_future_delay(records, timestamps, current_time, horizon):

    target_time = current_time + timedelta(minutes=horizon)

    position = bisect_left(timestamps, target_time)

    candidates = []

    for index in [position - 1, position]:

        if 0 <= index < len(records):

            future = records[index]
            future_time = future["collection_timestamp"]

            if future_time <= current_time:
                continue

            difference = abs(
                (future_time - target_time).total_seconds()
            )

            if difference <= TOLERANCE_SECONDS:
                candidates.append((difference, future))

    if not candidates:
        return None, None, None

    difference, best_match = min(
        candidates,
        key=lambda item: item[0]
    )

    return (
        best_match["traffic_delay_min"],
        best_match["collection_timestamp"],
        difference
    )


# ==========================================
# MAIN DATASET PREPARATION
# ==========================================

def prepare_dataset():

    print("\n========== PREPARING ML DATASET ==========\n")

    projection = {
        "_id": 0,
        "route": 1,
        "collection_timestamp": 1,
        "traffic_delay_min": 1,
    }

    for field in WEATHER_FEATURES:
        projection[field] = 1

    documents = list(COLLECTION.find({}, projection))

    print("Documents fetched from MongoDB:", len(documents))

    route_data = defaultdict(list)

    for doc in documents:

        route = doc.get("route")
        timestamp = doc.get("collection_timestamp")
        delay = doc.get("traffic_delay_min")

        if (
            route in ROUTES
            and timestamp is not None
            and delay is not None
        ):
            route_data[route].append(doc)

    prepared_rows = []

    for route in ROUTES:

        records = sorted(
            route_data[route],
            key=lambda x: x["collection_timestamp"]
        )

        timestamps = [
            record["collection_timestamp"]
            for record in records
        ]

        print("\nProcessing route:", route)
        print("Valid current observations:", len(records))

        route_rows = []

        for current in records:

            current_time = current["collection_timestamp"]

            row = {
                "route": route,
                "collection_timestamp": current_time,
                "hour": current_time.hour,
                "day_of_week": current_time.weekday(),
                "month": current_time.month,
                "current_delay": current["traffic_delay_min"],
            }

            # Add weather features available at current time
            for field in WEATHER_FEATURES:
                row[field] = current.get(field)

            # Create future prediction targets
            for horizon in HORIZONS:

                delay, matched_time, difference = find_future_delay(
                    records,
                    timestamps,
                    current_time,
                    horizon
                )

                row[f"target_{horizon}min"] = delay

                row[f"target_{horizon}min_timestamp"] = matched_time

                row[f"target_{horizon}min_offset_seconds"] = difference

            route_rows.append(row)

        prepared_rows.extend(route_rows)

        print("Prepared rows:", len(route_rows))

    # ======================================
    # SAVE DATASET
    # ======================================

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(prepared_rows)

    df.to_csv(OUTPUT_FILE, index=False)

    print("\n========== DATASET SUMMARY ==========")

    print("Total prepared rows:", len(df))

    for horizon in HORIZONS:

        column = f"target_{horizon}min"

        valid_count = df[column].notna().sum()

        print(
            f"{horizon}-minute targets: "
            f"{valid_count}/{len(df)}"
        )

    print("\nSaved dataset to:")
    print(OUTPUT_FILE)

    print("\n========== DATASET PREPARATION COMPLETED ==========")


if __name__ == "__main__":
    prepare_dataset()
