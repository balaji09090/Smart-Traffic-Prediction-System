
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

df["traffic_timestamp"] = pd.to_datetime(df["traffic_timestamp"])

print("TRAFFIC VARIATION ANALYSIS")

for route, group in df.groupby("route"):

    group = group.sort_values("traffic_timestamp")

    print(f"\nROUTE: {route}")

    print("Total observations:", len(group))

    print(
        "Unique traffic ETA values:",
        group["traffic_eta_min"].nunique()
    )

    print(
        "Minimum traffic ETA:",
        round(group["traffic_eta_min"].min(), 2)
    )

    print(
        "Maximum traffic ETA:",
        round(group["traffic_eta_min"].max(), 2)
    )

    print(
        "Traffic ETA standard deviation:",
        round(group["traffic_eta_min"].std(), 2)
    )

    print(
        "Unique traffic delay values:",
        group["traffic_delay_min"].nunique()
    )

print("\nTRAFFIC VARIATION CHECK COMPLETED")


print("\n6. ROUTE-WISE DATA COVERAGE")

for route, group in df.groupby("route"):

    group = group.sort_values("traffic_timestamp")

    first = group["traffic_timestamp"].min()
    last = group["traffic_timestamp"].max()

    print(f"\nRoute: {route}")
    print("Observations:", len(group))
    print("First collection:", first)
    print("Last collection:", last)

print("\nTOTAL DATASET COVERAGE")

print("Total observations:", len(df))
print("Unique routes:", df["route"].nunique())
print(
    "First timestamp:",
    df["traffic_timestamp"].min()
)
print(
    "Last timestamp:",
    df["traffic_timestamp"].max()
)
