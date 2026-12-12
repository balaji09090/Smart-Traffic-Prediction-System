
import csv
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict


PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_data.csv"

# Column names for the existing CSV, which has no header
CSV_COLUMNS = [
    "timestamp",
    "route",
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min"
]


def validate_dataset():

    print("\n================================")
    print("SMART TRAFFIC PREDICTION")
    print("DATASET VALIDATION")
    print("================================")

    if not CSV_FILE.exists():
        print("Dataset file not found!")
        return

    route_counts = Counter()
    route_timestamps = defaultdict(list)

    total_rows = 0
    invalid_rows = 0
    negative_differences = 0
    short_intervals = 0

    with open(CSV_FILE, "r", newline="", encoding="utf-8") as file:

        reader = csv.reader(file)

        for row in reader:

            if not row:
                continue

            total_rows += 1

            try:

                if len(row) != len(CSV_COLUMNS):
                    invalid_rows += 1
                    continue

                data = dict(zip(CSV_COLUMNS, row))

                timestamp = datetime.strptime(
                    data["timestamp"],
                    "%Y-%m-%d %H:%M:%S"
                )

                route = data["route"]

                distance = float(data["distance_km"])
                normal_eta = float(data["normal_eta_min"])
                traffic_eta = float(data["traffic_eta_min"])
                difference = float(data["traffic_delay_min"])

                if (
                    distance <= 0
                    or normal_eta <= 0
                    or traffic_eta <= 0
                ):
                    invalid_rows += 1
                    continue

                route_counts[route] += 1
                route_timestamps[route].append(timestamp)

                if difference < 0:
                    negative_differences += 1

            except (ValueError, KeyError, TypeError):
                invalid_rows += 1

    # Check observation intervals separately for each route
    for route, timestamps in route_timestamps.items():

        timestamps.sort()

        for index in range(1, len(timestamps)):

            interval = (
                timestamps[index] - timestamps[index - 1]
            ).total_seconds()

            if interval < 60:
                short_intervals += 1

    print("\nDATASET SUMMARY")
    print("----------------------------")

    print("Total CSV rows:", total_rows)
    print("Invalid rows:", invalid_rows)
    print("Negative ETA differences:", negative_differences)
    print("Intervals below 60 seconds:", short_intervals)

    print("\nROUTE-WISE OBSERVATIONS")
    print("----------------------------")

    for route, count in sorted(route_counts.items()):
        print(route, ":", count, "observations")

    print("\nValidation inspection completed.")
    print("Original CSV has NOT been modified.")


if __name__ == "__main__":
    validate_dataset()
