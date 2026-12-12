
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_COLLECTION_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(DATA_COLLECTION_DIR))

from synchronized_collector import collect_traffic


test_route = {
    "route": "Pune-Hinjewadi-TEST",
    "origin": "Pune, Maharashtra, India",
    "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India"
}

print("\n===================================")
print("GOOGLE ALTERNATIVE ROUTE TEST")
print("===================================")

try:
    routes = collect_traffic(test_route)

    print("\nTotal routes returned:", len(routes))

    for route in routes:
        print("\n" + "=" * 45)
        print("ROUTE OPTION:", route["route_option_index"])
        print("=" * 45)

        print("Distance:", route["distance_km"], "km")
        print("Normal ETA:", route["normal_eta_min"], "minutes")
        print("Traffic ETA:", route["traffic_eta_min"], "minutes")
        print("Traffic delay:", route["traffic_delay_min"], "minutes")

        steps = route.get("steps", [])

        print("\nTotal route steps:", len(steps))

        for index, step in enumerate(steps, start=1):
            print(f"\nStep {index}")
            print("Instruction:", step.get("instruction"))
            print("Distance:", step.get("distance_m"))
            print("Normal duration:", step.get("normal_duration_min"), "minutes")
            print("Traffic duration:", step.get("traffic_duration_min"), "minutes")

    if len(routes) > 1:
        print("\nSUCCESS: Google returned alternative routes.")
    else:
        print("\nOnly one route was returned.")

except Exception as error:
    print("\nTEST FAILED:", error)
