
import csv
from pathlib import Path

from pymongo import UpdateOne

from .database import db


# -----------------------------------
# PROJECT CONFIGURATION
# -----------------------------------

PROJECT_DIR = Path(__file__).resolve().parent.parent

CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

traffic_observations = db["traffic_observations"]


# -----------------------------------
# DATABASE INDEX
# -----------------------------------

traffic_observations.create_index(
    [("cycle_id", 1), ("route", 1)],
    unique=True
)


# -----------------------------------
# IMPORT HISTORICAL DATA
# -----------------------------------

def import_csv_data(csv_path):

    csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    operations = []
    total_rows = 0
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
                continue

            document = dict(row)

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
    print("Documents in MongoDB:", traffic_observations.count_documents({}))


if __name__ == "__main__":

    import_csv_data(CSV_FILE)
