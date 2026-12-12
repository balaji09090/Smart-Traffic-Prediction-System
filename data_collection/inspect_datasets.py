
import csv
from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

FILES = [
    "traffic_data_clean.csv",
    "weather_data.csv",
    "weather_forecast.csv"
]

for filename in FILES:

    file_path = PROJECT_FOLDER / filename

    print("\n" + "=" * 50)
    print("FILE:", filename)
    print("=" * 50)

    with open(file_path, "r", newline="", encoding="utf-8") as file:

        reader = csv.DictReader(file)
        rows = list(reader)

        print("\nTOTAL RECORDS:", len(rows))

        print("\nCOLUMN NAMES:")

        for column in reader.fieldnames:
            print("-", column)

        if rows:
            print("\nFIRST RECORD:")
            for key, value in rows[0].items():
                print(f"{key}: {value}")

print("\nDATASET INSPECTION COMPLETED")
