
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

print("\nWEATHER RELATIONSHIP ANALYSIS")

# 1. Compare origin and destination weather
print("\n1. ORIGIN VS DESTINATION DIFFERENCES")

weather_pairs = [
    ("temperature_c", "origin_temperature_c",
     "destination_temperature_c"),
    ("humidity_percent", "origin_humidity_percent",
     "destination_humidity_percent"),
    ("wind_speed_kmh", "origin_wind_speed_kmh",
     "destination_wind_speed_kmh"),
    ("visibility_m", "origin_visibility_m",
     "destination_visibility_m")
]

for name, origin_col, destination_col in weather_pairs:

    difference = (
        df[destination_col] - df[origin_col]
    )

    print(f"\n{name}")
    print("Average difference:", round(difference.mean(), 2))
    print("Minimum difference:", round(difference.min(), 2))
    print("Maximum difference:", round(difference.max(), 2))
    print("Different observations:", (difference != 0).sum())

# 2. Count distinct weather timestamps
print("\n2. WEATHER TIMESTAMP COVERAGE")

for column in [
    "origin_weather_timestamp",
    "destination_weather_timestamp"
]:
    print(
        column,
        ":",
        df[column].nunique(),
        "unique timestamps"
    )

# 3. Records sharing the same origin weather timestamp
print("\n3. RECORDS PER ORIGIN WEATHER TIMESTAMP")

print(
    df.groupby("origin_weather_timestamp")
      .size()
      .to_string()
)

# 4. Correlation between traffic ETA and weather features
print("\n4. WEATHER AND TRAFFIC ETA CORRELATION")

columns = [
    "traffic_eta_min",
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_wind_speed_kmh",
    "origin_visibility_m",
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_wind_speed_kmh",
    "destination_visibility_m"
]

print(
    df[columns].corr()["traffic_eta_min"].round(3)
)

print("\nWEATHER RELATIONSHIP ANALYSIS COMPLETED")
