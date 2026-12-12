
import csv
from pathlib import Path
from collections import defaultdict

# Locate weather_forecast.csv in the main project folder
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_FOLDER / "weather_forecast.csv"

forecast_counts = defaultdict(int)

with open(CSV_FILE, "r", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        key = (row["route"], row["location_role"])
        forecast_counts[key] += 1

print("\nSMART TRAFFIC PREDICTION")
print("WEATHER FORECAST VALIDATION")
print("=" * 40)

total_records = sum(forecast_counts.values())
print("Total forecast records:", total_records)

print("\nROUTE-WISE FORECAST RECORDS")
print("-" * 40)

for (route, role), count in sorted(forecast_counts.items()):
    status = "OK" if count == 48 else "CHECK"
    print(f"{route} | {role}: {count} records [{status}]")

print("\nMISSING OR INCOMPLETE GROUPS")
print("-" * 40)

routes = [
    "Pune-Hinjewadi",
    "Wakad-Hinjewadi",
    "Baner-Hinjewadi",
    "Pune-Kharadi",
    "Pune-Hadapsar",
    "Kothrud-Shivajinagar"
]

for route in routes:
    for role in ["origin", "destination"]:
        count = forecast_counts.get((route, role), 0)

        if count != 48:
            print(f"{route} | {role}: {count}/48 records")

print("\nExpected records: 576")
print("Actual records:", total_records)
print("\nValidation completed.")
