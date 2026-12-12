
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

traffic_file = BASE_DIR / "traffic_data_clean.csv"
weather_file = BASE_DIR / "weather_data.csv"
forecast_file = BASE_DIR / "weather_forecast.csv"


def inspect_file(file_path, timestamp_column):
    print("\n" + "=" * 55)
    print(f"FILE: {file_path.name}")
    print("=" * 55)

    if not file_path.exists():
        print("ERROR: File not found!")
        return

    df = pd.read_csv(file_path)

    print("Total records:", len(df))
    print("Columns:", list(df.columns))

    if timestamp_column not in df.columns:
        print(f"Missing timestamp column: {timestamp_column}")
        return

    df[timestamp_column] = pd.to_datetime(
        df[timestamp_column],
        errors="coerce"
    )

    print("Earliest timestamp:", df[timestamp_column].min())
    print("Latest timestamp:", df[timestamp_column].max())

    print("\nRecords per route:")
    if "route" in df.columns:
        print(df["route"].value_counts().to_string())

    print("\nMissing values:")
    print(df.isnull().sum().to_string())


inspect_file(traffic_file, "timestamp")
inspect_file(weather_file, "timestamp")
inspect_file(forecast_file, "forecast_time")

print("\nDATASET INSPECTION COMPLETED")
