
from database import db
from datetime import datetime
from zoneinfo import ZoneInfo

MAIN_COLLECTION = db["traffic_observations"]
BACKUP_COLLECTION = db["traffic_observations_backup_20261124_pre_type_conversion"]

NUMERIC_FIELDS = [
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_temperature_c",
    "destination_visibility_m",
    "destination_weather_code",
    "destination_wind_speed_kmh",
    "distance_km",
    "normal_eta_min",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_temperature_c",
    "origin_visibility_m",
    "origin_weather_code",
    "origin_wind_speed_kmh",
    "traffic_delay_min",
    "traffic_eta_min",
]

DATE_FIELDS = [
    "collection_timestamp",
    "traffic_timestamp",
    "origin_weather_timestamp",
    "destination_weather_timestamp",
]

IST = ZoneInfo("Asia/Kolkata")


def convert_original_number(value, field):
    if value is None or value == "":
        return None

    if field in ["origin_weather_code", "destination_weather_code"]:
        return int(float(value))

    return float(value)


def convert_original_date(value):
    if value is None or value == "":
        return None

    dt = datetime.fromisoformat(value)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)

    return dt.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def main():
    print("\n========== DATA INTEGRITY CHECK ==========\n")

    main_count = MAIN_COLLECTION.count_documents({})
    backup_count = BACKUP_COLLECTION.count_documents({})

    print("Main collection documents:", main_count)
    print("Backup collection documents:", backup_count)

    if main_count != backup_count:
        print("ERROR: Document counts do not match!")
        return

    mismatches = 0

    backup_cursor = BACKUP_COLLECTION.find(
        {},
        {"_id": 1, "route": 1, "cycle_id": 1}
        | {field: 1 for field in NUMERIC_FIELDS + DATE_FIELDS}
    )

    for original in backup_cursor:
        converted = MAIN_COLLECTION.find_one({"_id": original["_id"]})

        if converted is None:
            print("Missing document:", original["_id"])
            mismatches += 1
            continue

        for field in NUMERIC_FIELDS:
            expected = convert_original_number(original.get(field), field)
            actual = converted.get(field)

            if expected is None:
                if actual is not None:
                    print("Numeric mismatch:", field, original["_id"])
                    mismatches += 1
            elif actual is None or abs(float(actual) - expected) > 1e-8:
                print("Numeric mismatch:", field, original["_id"])
                mismatches += 1

        for field in DATE_FIELDS:
            expected = convert_original_date(original.get(field))
            actual = converted.get(field)

            if expected != actual:
                print("Date mismatch:", field, original["_id"])
                mismatches += 1

    print("\n========== ROUTE COUNTS ==========\n")

    main_routes = {
        item["_id"]: item["count"]
        for item in MAIN_COLLECTION.aggregate([
            {"$group": {"_id": "$route", "count": {"$sum": 1}}}
        ])
    }

    backup_routes = {
        item["_id"]: item["count"]
        for item in BACKUP_COLLECTION.aggregate([
            {"$group": {"_id": "$route", "count": {"$sum": 1}}}
        ])
    }

    print("Main:", main_routes)
    print("Backup:", backup_routes)

    routes_match = main_routes == backup_routes
    print("Route counts match:", routes_match)

    index_info = MAIN_COLLECTION.index_information()

    unique_index_active = any(
        index.get("unique") is True
        and index.get("key") == [("cycle_id", 1), ("route", 1)]
        for index in index_info.values()
    )

    print("Unique compound index active:", unique_index_active)
    print("Total value mismatches:", mismatches)

    if (
        mismatches == 0
        and routes_match
        and unique_index_active
        and main_count == 5378
    ):
        print("\nSUCCESS: All integrity checks passed!")
    else:
        print("\nWARNING: Integrity checks need investigation.")


if __name__ == "__main__":
    main()
