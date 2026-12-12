from pymongo import UpdateOne

# Compatible with running the backend as top-level modules
from database import db


traffic_observations = db["traffic_observations"]


def save_observations(records):
    """
    Save a collection cycle to MongoDB.

    Each record represents one route observation.
    Existing cycle_id + route combinations are not duplicated.
    """

    if not records:
        return

    operations = []

    for record in records:
        if not record.get("cycle_id") or not record.get("route"):
            raise ValueError("Each record must contain cycle_id and route.")

        operations.append(
            UpdateOne(
                {
                    "cycle_id": record["cycle_id"],
                    "route": record["route"]
                },
                {
                    "$setOnInsert": record
                },
                upsert=True
            )
        )

    traffic_observations.bulk_write(
        operations,
        ordered=False
    )

    print(
        f"MongoDB: processed {len(records)} route observations."
    )