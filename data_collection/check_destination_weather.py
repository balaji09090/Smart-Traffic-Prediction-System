
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

destination_columns = [
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_wind_speed_kmh",
    "destination_visibility_m"
]

print("\nDESTINATION WEATHER ANALYSIS")

print("\n1. DESTINATION WEATHER SUMMARY")

print(
    df[destination_columns].describe().round(2)
)

print("\n2. UNIQUE WEATHER VALUES")

for column in destination_columns:
    print(
        column,
        ":",
        df[column].nunique(),
        "unique values"
    )

print("\n3. ORIGIN VS DESTINATION WEATHER")

comparison = pd.DataFrame({
    "Origin Mean": [
        df["origin_temperature_c"].mean(),
        df["origin_humidity_percent"].mean(),
        df["origin_wind_speed_kmh"].mean(),
        df["origin_visibility_m"].mean()
    ],
    "Destination Mean": [
        df["destination_temperature_c"].mean(),
        df["destination_humidity_percent"].mean(),
        df["destination_wind_speed_kmh"].mean(),
        df["destination_visibility_m"].mean()
    ]
}, index=[
    "Temperature",
    "Humidity",
    "Wind Speed",
    "Visibility"
])

print(comparison.round(2))

print("\nDESTINATION WEATHER ANALYSIS COMPLETED")
