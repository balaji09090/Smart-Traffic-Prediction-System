
import requests

url = "https://nominatim.openstreetmap.org/search"

params = {
    "q": "Kothrud, Pune, Maharashtra, India",
    "format": "jsonv2",
    "limit": 5,
    "countrycodes": "in"
}

headers = {
    "User-Agent": "SmartTrafficPrediction/1.0"
}

try:
    response = requests.get(
        url,
        params=params,
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    results = response.json()

    if results:
        for result in results:
            print("\nLocation:", result["display_name"])
            print("Latitude:", result["lat"])
            print("Longitude:", result["lon"])
    else:
        print("Kothrud not found.")

except requests.RequestException as error:
    print("Geocoding error:", error)
