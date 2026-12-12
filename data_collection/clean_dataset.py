
import csv
from pathlib import Path
from datetime import datetime, timedelta


# Project paths
PROJECT_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_DIR / "traffic_data.csv"
OUTPUT_FILE = PROJECT_DIR / "traffic_data_clean.csv"


# Original CSV column structure
COLUMNS = [
    "timestamp",
    "route",
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min"
]

# Minimum time between retained observations
MIN_INTERVAL_SECONDS = 240


def clean_dataset():

    print("\n================================")
    print("SMART TRAFFIC PREDICTION")
    print("DATASET CLEANING")
    print("================================")

    if not INPUT_FILE.exists():
        print("Original dataset not found!")
        return

    valid_records = []
    invalid_records = 0

    # Read original CSV
    with open(INPUT_FILE, "r", newline="", encoding="utf-8") as file:

        reader = csv.reader(file)

        for row in reader:

            if not row:
                continue

            try:

                if len(row) != len(COLUMNS):
                    invalid_records += 1
                    continue

                record = dict(zip(COLUMNS, row))

                timestamp = datetime.strptime(
                    record["timestamp"],
                    "%Y-%m-%d %H:%M:%S"
                )

                distance = float(record["distance_km"])
                normal_eta = float(record["normal_eta_min"])
                traffic_eta = float(record["traffic_eta_min"])
                delay = float(record["traffic_delay_min"])

                if (
                    distance <= 0
                    or normal_eta <= 0
                    or traffic_eta <= 0
                ):
                    invalid_records += 1
                    continue

                # Preserve the original signed ETA difference
                record["distance_km"] = distance
                record["normal_eta_min"] = normal_eta
                record["traffic_eta_min"] = traffic_eta
                record["traffic_delay_min"] = delay

                record["_datetime"] = timestamp

                valid_records.append(record)

            except (ValueError, TypeError, KeyError):
                invalid_records += 1

    # Sort records by route and timestamp
    valid_records.sort(
        key=lambda item: (item["route"], item["_datetime"])
    )

    cleaned_records = []
    last_kept_time = {}

    for record in valid_records:

        route = record["route"]
        timestamp = record["_datetime"]

        if route not in last_kept_time:

            cleaned_records.append(record)
            last_kept_time[route] = timestamp

        else:

            elapsed = (
                timestamp - last_kept_time[route]
            ).total_seconds()

            if elapsed >= MIN_INTERVAL_SECONDS:

                cleaned_records.append(record)
                last_kept_time[route] = timestamp

    # Sort final dataset chronologically
    cleaned_records.sort(
        key=lambda item: item["_datetime"]
    )

    # Write to a new file
    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=COLUMNS
        )

        writer.writeheader()

        for record in cleaned_records:

            output_record = {
                column: record[column]
                for column in COLUMNS
            }

            writer.writerow(output_record)

    print("\nCLEANING SUMMARY")
    print("----------------------------")

    print("Valid original observations:", len(valid_records))
    print("Invalid observations:", invalid_records)
    print("Clean observations:", len(cleaned_records))
    print(
        "Observations excluded by interval rule:",
        len(valid_records) - len(cleaned_records)
    )

    print("\nClean dataset saved at:")
    print(OUTPUT_FILE)

    print("\nOriginal dataset remains unchanged.")


if __name__ == "__main__":
    clean_dataset()
