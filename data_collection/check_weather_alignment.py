
import pandas as pd

df = pd.read_csv("traffic_weather_observations.csv")

traffic_time = pd.to_datetime(df["traffic_timestamp"])

origin_time = pd.to_datetime(df["origin_weather_timestamp"])
destination_time = pd.to_datetime(df["destination_weather_timestamp"])

df["origin_weather_age_min"] = (
    traffic_time - origin_time
).dt.total_seconds() / 60

df["destination_weather_age_min"] = (
    traffic_time - destination_time
).dt.total_seconds() / 60

print("ORIGIN WEATHER AGE (MINUTES)")
print(df["origin_weather_age_min"].describe().round(2))

print("\nDESTINATION WEATHER AGE (MINUTES)")
print(df["destination_weather_age_min"].describe().round(2))

print("\nWEATHER AGE DISTRIBUTION")

print(
    pd.cut(
        df["origin_weather_age_min"],
        bins=[-1, 5, 10, 15, 20, 30],
        labels=["0-5", "5-10", "10-15", "15-20", "20-30"]
    ).value_counts().sort_index()
)
