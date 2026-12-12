
import csv
import requests

from pathlib import Path
from datetime import datetime
from weather_collector import get_coordinates
from route_config import ROUTES


WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

OUTPUT_FILE = (
    Path(__file__).resolve().parent.parent / "weather_forecast.csv"
)

HEADERS = [
    "forecast_generated_at",
    "forecast_time",
    "route",
    "location_role",
    "location",
    "latitude",
    "longitude",
    "temperature_c",
    "humidity_percent",
    "precipitation_probability_percent",
    "precipitation_mm",
    "rain_mm",
    "weather_code",
    "wind_speed_kmh",
    "visibility_m",
    "is_day"
]


def get_forecast(latitude, longitude):

    params = {
        "latitude": latitude,
        "longitude": longitude,

        "hourly": (
            "temperature_2m,"
            "relative_humidity_2m,"
            "precipitation_probability,"
            "precipitation,"
            "rain,"
            "weather_code,"
            "wind_speed_10m,"
            "visibility,"
            "is_day"
        ),

        "forecast_days": 2,
        "timezone": "Asia/Kolkata"
    }

    response = requests.get(
        WEATHER_URL,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return data["hourly"]


def collect_forecasts():

    print("=" * 45)
    print("SMART TRAFFIC PREDICTION")
    print("WEATHER FORECAST COLLECTION")
    print("=" * 45)

    file_exists = OUTPUT_FILE.exists()

    with open(
        OUTPUT_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=HEADERS
        )

        if not file_exists or OUTPUT_FILE.stat().st_size == 0:
            writer.writeheader()

        for route in ROUTES:

            route_name = route["route"]

            print(f"\nRoute: {route_name}")

            locations = [
                ("origin", route["origin"]),
                ("destination", route["destination"])
            ]

            for role, location_name in locations:

                try:
                    latitude, longitude = get_coordinates(
                        location_name
                    )

                    forecast = get_forecast(
                        latitude,
                        longitude
                    )

                    generated_at = datetime.now().strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )

                    times = forecast["time"]

                    for index, forecast_time in enumerate(times):

                        record = {
                            "forecast_generated_at": generated_at,
                            "forecast_time": forecast_time,
                            "route": route_name,
                            "location_role": role,
                            "location": location_name,
                            "latitude": latitude,
                            "longitude": longitude,

                            "temperature_c":
                                forecast["temperature_2m"][index],

                            "humidity_percent":
                                forecast["relative_humidity_2m"][index],

                            "precipitation_probability_percent":
                                forecast["precipitation_probability"][index],

                            "precipitation_mm":
                                forecast["precipitation"][index],

                            "rain_mm":
                                forecast["rain"][index],

                            "weather_code":
                                forecast["weather_code"][index],

                            "wind_speed_kmh":
                                forecast["wind_speed_10m"][index],

                            "visibility_m":
                                forecast["visibility"][index],

                            "is_day":
                                forecast["is_day"][index]
                        }

                        writer.writerow(record)

                    file.flush()

                    print(
                        f"{role.capitalize()} forecast collected: "
                        f"{len(times)} hourly records"
                    )

                except (
                    requests.RequestException,
                    ValueError,
                    KeyError,
                    IndexError,
                    TypeError
                ) as error:

                    print(
                        f"Could not collect forecast for "
                        f"{location_name}: {error}"
                    )

    print("\n" + "=" * 45)
    print("FORECAST COLLECTION COMPLETED")
    print("=" * 45)
    print(f"Saved file: {OUTPUT_FILE}")


if __name__ == "__main__":
    collect_forecasts()
