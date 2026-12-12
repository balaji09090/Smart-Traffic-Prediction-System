
from collections import defaultdict
from bisect import bisect_left
from datetime import timedelta
from statistics import median

from database import db


COLLECTION = db["traffic_observations"]

ROUTES = [
    "Pune-Hinjewadi",
    "Wakad-Hinjewadi",
    "Baner-Hinjewadi",
    "Pune-Kharadi",
    "Pune-Hadapsar",
    "Kothrud-Shivajinagar",
]

HORIZONS = [15, 30, 60]

# Our collector generally uses 5-minute intervals.
# Accept a future observation within 2.5 minutes
# of the requested prediction horizon.
TOLERANCE_SECONDS = 150


def analyze():

    print("\n========== ML DATASET ANALYSIS ==========\n")

    documents = list(
        COLLECTION.find(
            {},
            {
                "_id": 0,
                "route": 1,
                "collection_timestamp": 1,
                "traffic_delay_min": 1,
            },
        )
    )

    route_data = defaultdict(list)

    for doc in documents:
        route = doc.get("route")
        timestamp = doc.get("collection_timestamp")

        if route in ROUTES and timestamp is not None:
            route_data[route].append(doc)

    total_current = 0
    total_matches = {h: 0 for h in HORIZONS}

    for route in ROUTES:

        records = sorted(
            route_data[route],
            key=lambda x: x["collection_timestamp"],
        )

        valid_records = [
            r for r in records
            if r.get("traffic_delay_min") is not None
        ]

        timestamps = [
            r["collection_timestamp"]
            for r in records
        ]

        valid_timestamps = [
            r["collection_timestamp"]
            for r in valid_records
        ]

        intervals = [
            (timestamps[i] - timestamps[i - 1]).total_seconds() / 60
            for i in range(1, len(timestamps))
            if timestamps[i] > timestamps[i - 1]
        ]

        current_count = len(valid_records)
        total_current += current_count

        print("\n----------------------------------------")
        print("ROUTE:", route)
        print("Total records:", len(records))
        print("Valid current delay records:", current_count)

        if intervals:
            print("Median observation interval:",
                  round(median(intervals), 2), "minutes")
            print("Minimum interval:", round(min(intervals), 2), "minutes")
            print("Maximum interval:", round(max(intervals), 2), "minutes")

        for horizon in HORIZONS:

            matched = 0
            offsets = []

            for current in valid_records:

                current_time = current["collection_timestamp"]
                target_time = current_time + timedelta(minutes=horizon)

                position = bisect_left(
                    valid_timestamps,
                    target_time,
                )

                candidates = []

                for index in [position - 1, position]:

                    if 0 <= index < len(valid_records):

                        future = valid_records[index]
                        future_time = future["collection_timestamp"]

                        if future_time > current_time:
                            difference = abs(
                                (future_time - target_time).total_seconds()
                            )

                            candidates.append((difference, future_time))

                if not candidates:
                    continue

                difference, matched_time = min(candidates)

                if difference <= TOLERANCE_SECONDS:
                    matched += 1
                    offsets.append(difference)

            percentage = (
                matched / current_count * 100
                if current_count else 0
            )

            total_matches[horizon] += matched

            print(
                f"Future {horizon}-minute matches: "
                f"{matched}/{current_count} "
                f"({percentage:.2f}%)"
            )

    print("\n========== OVERALL SUMMARY ==========")

    print("Total documents:", len(documents))
    print("Valid current delay records:", total_current)

    for horizon in HORIZONS:

        matched = total_matches[horizon]

        percentage = (
            matched / total_current * 100
            if total_current else 0
        )

        print(
            f"{horizon}-minute future targets: "
            f"{matched}/{total_current} "
            f"({percentage:.2f}%)"
        )

    print("\n========== ANALYSIS COMPLETED ==========")


if __name__ == "__main__":
    analyze()
