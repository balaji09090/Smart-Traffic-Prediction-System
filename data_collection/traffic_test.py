import os
import requests
import time
import csv
from datetime import datetime
from dotenv import load_dotenv

# Load API key
load_dotenv()

api_key = os.getenv("GOOGLE_MAPS_API_KEY")

if not api_key:
    print("Google API key NOT found!")
    exit()
csv_file="traffic_data.csv"
#create csv file and header if it dosent exist
if not os.path.exists(csv_file):
    with open(csv_file,"w",newline="")as file:
        writer =csv.writer(file)
        writer.writerow([
            "timestamp",
            "route",
            "distance_km",
            "normal_eta_min",
            "traffic_eta_min",
            "traffic_delay_min"
        ])

# Google Routes API
url = "https://routes.googleapis.com/directions/v2:computeRoutes"

headers = {
    "Content-Type": "application/json",
    "X-Goog-Api-Key": api_key,
    "X-Goog-FieldMask": "routes.duration,routes.staticDuration,routes.distanceMeters"
}

# Pune → Hinjewadi
data = {
    "origin": {
        "location": {
            "latLng": {
                "latitude": 18.5204,
                "longitude": 73.8567
            }
        }
    },
    "destination": {
        "location": {
            "latLng": {
                "latitude": 18.5913,
                "longitude": 73.7389
            }
        }
    },
    "travelMode": "DRIVE",
    "routingPreference": "TRAFFIC_AWARE"
}


# Collect traffic data
while True:

    print("\nCollecting traffic data...")

    response = requests.post(
        url,
        headers=headers,
        json=data
    )

    if response.status_code == 200:

        result = response.json()
        route = result["routes"][0]

        # Distance
        distance_km = route["distanceMeters"] / 1000

        # ETA
        traffic_minutes = int(
            route["duration"].replace("s", "")
        ) / 60

        normal_minutes = int(
            route["staticDuration"].replace("s", "")
        ) / 60

        # Traffic delay
        traffic_delay = traffic_minutes - normal_minutes

        # Current timestamp
        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        print("------------------------------------")
        print("SMART TRAFFIC SYSTEM")
        print("------------------------------------")
        print("Time          :", timestamp)
        print("Route         : Pune → Hinjewadi")
        print(f"Distance      : {distance_km:.2f} km")
        print(f"Normal ETA    : {normal_minutes:.1f} minutes")
        print(f"Traffic ETA   : {traffic_minutes:.1f} minutes")
        print(f"Traffic Delay : {traffic_delay:.1f} minutes")
        print("------------------------------------")
    #save observations to csv
    with open(csv_file,"a",newline="") as file:
        writer=csv.writer(file)
        writer.writerow([
            timestamp,
            "Pune-Hinjewadi",
            round(distance_km,2),
            round(normal_minutes,2),
            round(traffic_minutes,2),
            round(traffic_delay,2)
        ])
        print("Data saved to traffic_data.csv")


else:
    print("Request failed!")
    print(response.text)

    # Wait 5 minutes
    print("Waiting 5 minutes for next observation...")
time.sleep(300)