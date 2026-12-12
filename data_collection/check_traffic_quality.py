
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

print("TRAFFIC DATA QUALITY REPORT")

print("\n1. TRAFFIC DATA SUMMARY")

columns = [
    "distance_km",
    "normal_eta_min",
    "traffic_eta_min",
    "traffic_delay_min"
]

print(df[columns].describe().round(2))

print("\n2. CHECK FOR ZERO OR NEGATIVE VALUES")

for column in columns:
    count = (df[column] <= 0).sum()
    print(f"{column}: {count} records")

print("\n3. CHECK TRAFFIC DELAY CALCULATION")

calculated_delay = (
    df["traffic_eta_min"] - df["normal_eta_min"]
)

difference = (
    df["traffic_delay_min"] - calculated_delay
).abs()

print("Incorrect delay records:", (difference > 0.02).sum())

print("\n4. ROUTE-WISE TRAFFIC SUMMARY")

print(
    df.groupby("route")[
        ["normal_eta_min", "traffic_eta_min", "traffic_delay_min"]
    ].mean().round(2)
)

print("\nTRAFFIC QUALITY CHECK COMPLETED")
print("\n5. TRAFFIC DELAY DISTRIBUTION BY ROUTE")

for route, group in df.groupby("route"):

    negative = (group["traffic_delay_min"] < 0).sum()
    zero = (group["traffic_delay_min"] == 0).sum()
    positive = (group["traffic_delay_min"] > 0).sum()

    print(f"\nRoute: {route}")
    print("Negative delays:", negative)
    print("Zero delays:", zero)
    print("Positive delays:", positive)