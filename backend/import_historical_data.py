
import csv
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from pymongo import UpdateOne

from .database import db


# -----------------------------------
# PROJECT CONFIGURATION
# -----------------------------------

PROJECT_DIR = Path(__file__).resolve().parent.parent

CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

traffic_observations = db["traffic_observations"]

IST = ZoneInfo("Asia/Kolkata")

# Numeric fields that must be stored as numbers (not strings) so that
# the ML predictor can read and compute with them directly.
NUMERIC_FIELDS = [
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_temperature_c",
    "destination_visibility_m",
    "destination_weather_code",
    "destination_wind_speed_kmh",
    "distance_km",
    "normal_eta_min",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_temperature_c",
    "origin_visibility_m",
    "origin_weather_code",
    "origin_wind_speed_kmh",
    "traffic_delay_min",
    "traffic_eta_min",
]

# Timestamp fields that must be stored as datetime objects (not strings)
# so that the ML predictor can compare, sort, and extract hour/day/month.
DATE_FIELDS = [
    "collection_timestamp",
    "traffic_timestamp",
    "origin_weather_timestamp",
    "destination_weather_timestamp",
]


# -----------------------------------
# DATABASE INDEX
# -----------------------------------

traffic_observations.create_index(
    [("cycle_id", 1), ("route", 1)],
    unique=True
)


# -----------------------------------
# TYPE CONVERSION HELPERS
# -----------------------------------

def convert_number(value, field):
    """Convert a CSV string value to a numeric type.

    Weather code fields are stored as integers; everything else is float.
    Returns None for empty or missing values.
    """

    if value is None or value == "":
        return None

    try:

        if field in ["origin_weather_code", "destination_weather_code"]:
            return int(float(value))

        return float(value)

    except (TypeError, ValueError):
        return None


def convert_date(value):
    """Convert a CSV timestamp string to a datetime object.

    The collector writes timestamps in ``Asia/Kolkata`` local time without
    timezone info. We interpret them as IST, convert to UTC, and store the
    naive UTC datetime so MongoDB comparisons and the predictor's
    ``total_seconds()`` calls work correctly.
    """

    if value is None or value == "":
        return None

    try:

        dt = datetime.fromisoformat(value)

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)

        return dt.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    except (TypeError, ValueError):
        return None


def convert_row(row):
    """Convert every typed field in a CSV row to its proper Python type."""

    document = {}

    for key, value in row.items():

        if key in DATE_FIELDS:
            document[key] = convert_date(value)

        elif key in NUMERIC_FIELDS:
            document[key] = convert_number(value, key)

        else:

            document[key] = value

    return document


# -----------------------------------
# IMPORT HISTORICAL DATA
# -----------------------------------

def import_csv_data(csv_path):

    csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    operations = []
    total_rows = 0
    skipped_rows = 0
    batch_size = 500

    with open(csv_path, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("CSV file has no header.")

        required_columns = {"cycle_id", "route"}

        if not required_columns.issubset(reader.fieldnames):
            raise ValueError("CSV is missing cycle_id or route.")

        for row in reader:

            if not row.get("cycle_id") or not row.get("route"):
                skipped_rows += 1
                continue

            document = convert_row(row)

            operation = UpdateOne(
                {
                    "cycle_id": document["cycle_id"],
                    "route": document["route"]
                },
                {
                    "$setOnInsert": document
                },
                upsert=True
            )

            operations.append(operation)
            total_rows += 1

            if len(operations) >= batch_size:

                traffic_observations.bulk_write(
                    operations,
                    ordered=False
                )

                operations.clear()

        if operations:

            traffic_observations.bulk_write(
                operations,
                ordered=False
            )

    print("\nHISTORICAL DATA IMPORT COMPLETED")
    print("--------------------------------")
    print("Rows processed:", total_rows)
    print("Rows skipped (missing cycle_id or route):", skipped_rows)
    print("Documents in MongoDB:", traffic_observations.count_documents({}))


if __name__ == "__main__":

    import_csv_data(CSV_FILE)
