
import pandas as pd
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = PROJECT_DIR / "traffic_weather_observations.csv"

df = pd.read_csv(CSV_FILE)

df["traffic_timestamp"] = pd.to_datetime(
    df["traffic_timestamp"]
)

df["hour"] = df["traffic_timestamp"].dt.hour

print("TRAFFIC OBSERVATIONS BY HOUR")

print(
    df.groupby("hour").size().to_string()
)

print("\nOBSERVATIONS BY ROUTE AND HOUR")

print(
    pd.crosstab(
        df["route"],
        df["hour"]
    ).to_string()
)

print("\nTIME DISTRIBUTION CHECK COMPLETED")
