
import sys
import tempfile
from pathlib import Path

DATA_COLLECTION_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA_COLLECTION_DIR))

import synchronized_collector as collector


print("\n===================================")
print("SAFE COMPLETE COLLECTION CYCLE TEST")
print("===================================")

original_output = collector.OUTPUT_FILE
original_alternatives = collector.ALTERNATIVES_FILE
original_details = collector.ROUTE_DETAILS_FILE

try:
    with tempfile.TemporaryDirectory() as temp_dir:

        temp_path = Path(temp_dir)

        # Redirect every output to temporary files.
        collector.OUTPUT_FILE = (
            temp_path / "test_observations.csv"
        )

        collector.ALTERNATIVES_FILE = (
            temp_path / "test_alternatives.csv"
        )

        collector.ROUTE_DETAILS_FILE = (
            temp_path / "test_route_details.jsonl"
        )

        print("\nTemporary output directory:", temp_path)
        print("Configured routes:", len(collector.ROUTES))

        # Run exactly one collection cycle.
        collector.collect_one_cycle()

        # Verify primary observations.
        import csv
        with open(
            collector.OUTPUT_FILE,
            "r",
            newline="",
            encoding="utf-8"
        ) as file:
            primary_rows = list(csv.DictReader(file))

        # Verify alternative observations.
        if collector.ALTERNATIVES_FILE.exists():
            with open(
                collector.ALTERNATIVES_FILE,
                "r",
                newline="",
                encoding="utf-8"
            ) as file:
                alternative_rows = list(csv.DictReader(file))
        else:
            alternative_rows = []

        # Verify detailed route steps.
        if collector.ROUTE_DETAILS_FILE.exists():
            with open(
                collector.ROUTE_DETAILS_FILE,
                "r",
                encoding="utf-8"
            ) as file:
                detail_rows = [
                    line.strip()
                    for line in file
                    if line.strip()
                ]
        else:
            detail_rows = []

        print("\n===================================")
        print("TEST VERIFICATION")
        print("===================================")

        print("Primary records:", len(primary_rows))
        print("Alternative records:", len(alternative_rows))
        print("Route detail records:", len(detail_rows))

        print(
            "Primary routes with traffic data:",
            sum(
                1 for row in primary_rows
                if row.get("traffic_timestamp")
            )
        )

        print("\nSUCCESS: Complete cycle test finished.")

finally:
    collector.OUTPUT_FILE = original_output
    collector.ALTERNATIVES_FILE = original_alternatives
    collector.ROUTE_DETAILS_FILE = original_details

    print("\nOriginal output paths restored.")
    print("Temporary test files will be cleaned automatically.")
