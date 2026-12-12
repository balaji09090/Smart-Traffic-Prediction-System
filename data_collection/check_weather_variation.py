
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

print("\nWEATHER VARIATION ANALYSIS")

weather_columns = [
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_wind_speed_kmh",
    "origin_visibility_m"
]

print("\n1. WEATHER DATA SUMMARY")

print(
    df[weather_columns].describe().round(2)
)

print("\n2. UNIQUE WEATHER VALUES")

for column in weather_columns:
    print(
        column,
        ":",
        df[column].nunique(),
        "unique values"
    )

print("\n3. WEATHER DATA BY ROUTE")

print(
    df.groupby("route")[
        [
            "origin_temperature_c",
            "origin_humidity_percent",
            "origin_rain_mm",
            "origin_wind_speed_kmh"
        ]
    ].mean().round(2)
)

print("\nWEATHER VARIATION CHECK COMPLETED")
