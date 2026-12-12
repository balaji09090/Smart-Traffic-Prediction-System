
import json
import sys
import tempfile
from pathlib import Path

DATA_COLLECTION_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA_COLLECTION_DIR))

import synchronized_collector as collector

test_route = {
    "route_option_index": 1,
    "distance_km": 21.85,
    "normal_eta_min": 51.52,
    "traffic_eta_min": 52.28,
    "traffic_delay_min": 0.77,
    "steps": [
        {
            "instruction": "Head north on the test road",
            "distance_m": 500,
            "normal_duration_min": 2.0,
            "traffic_duration_min": None
        }
    ]
}

original_file = collector.ROUTE_DETAILS_FILE

try:
    with tempfile.TemporaryDirectory() as temp_dir:
        collector.ROUTE_DETAILS_FILE = (
            Path(temp_dir) / "test_route_details.jsonl"
        )

        collector.save_route_details(
            cycle_id="TEST_CYCLE_001",
            cycle_timestamp="2026-11-28T15:00:00+05:30",
            base_route="Pune-Hinjewadi",
            route_name="Pune-Hinjewadi-Option-1",
            route_data=test_route,
            route_type="primary"
        )

        with open(
            collector.ROUTE_DETAILS_FILE,
            "r",
            encoding="utf-8"
        ) as file:
            saved_data = json.loads(file.readline())

        assert saved_data["cycle_id"] == "TEST_CYCLE_001"
        assert saved_data["distance_km"] == 21.85
        assert len(saved_data["steps"]) == 1

        print("\nSUCCESS: Route details saved and verified.")
        print("Temporary JSONL file test passed.")

finally:
    collector.ROUTE_DETAILS_FILE = original_file
