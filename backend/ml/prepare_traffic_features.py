
from pathlib import Path
from bisect import bisect_left

import pandas as pd


# ==========================================
# PROJECT PATHS
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = PROJECT_ROOT / "dataset" / "ml_training_dataset.csv"

OUTPUT_FILE = (
    PROJECT_ROOT / "dataset" / "ml_training_dataset_enhanced.csv"
)


# ==========================================
# CONFIGURATION
# ==========================================

LAG_TOLERANCE_SECONDS = 150

LAG_INTERVALS = {
    5: "delay_5min_ago",
    10: "delay_10min_ago",
}


# ==========================================
# FIND PREVIOUS TRAFFIC OBSERVATION
# ==========================================

def find_previous_delay(
    timestamps,
    delays,
    current_time,
    lag_minutes
):
    expected_time = current_time - pd.Timedelta(
        minutes=lag_minutes
    )

    position = bisect_left(timestamps, expected_time)

    candidates = []

    if position > 0:
        candidates.append(position - 1)

    if position < len(timestamps):
        candidates.append(position)

    best_index = None
    best_difference = None

    for index in candidates:
        previous_time = timestamps[index]

        if previous_time >= current_time:
            continue

        difference = abs(
            (previous_time - expected_time).total_seconds()
        )

        if difference <= LAG_TOLERANCE_SECONDS:
            if (
                best_difference is None
                or difference < best_difference
            ):
                best_index = index
                best_difference = difference

    if best_index is None:
        return None

    return delays[best_index]


# ==========================================
# MAIN FEATURE PREPARATION
# ==========================================

def main():

    print("Loading original ML dataset...")

    df = pd.read_csv(INPUT_FILE)

    print(f"Original rows: {len(df)}")

    df["collection_timestamp"] = pd.to_datetime(
        df["collection_timestamp"],
        errors="coerce"
    )

    df["current_delay"] = pd.to_numeric(
        df["current_delay"],
        errors="coerce"
    )

    df = df.dropna(
        subset=[
            "route",
            "collection_timestamp",
            "current_delay"
        ]
    ).copy()

    df = df.sort_values(
        ["route", "collection_timestamp"]
    ).reset_index(drop=True)

    # Initialize new historical features.
    for column in LAG_INTERVALS.values():
        df[column] = float("nan")

    print("Calculating historical traffic features...")

    for route, route_df in df.groupby("route", sort=False):

        route_indices = route_df.index.tolist()

        timestamps = (
            route_df["collection_timestamp"].tolist()
        )

        delays = (
            route_df["current_delay"].tolist()
        )

        for position, row_index in enumerate(route_indices):

            current_time = timestamps[position]
            current_delay = delays[position]

            for lag_minutes, column_name in LAG_INTERVALS.items():

                previous_delay = find_previous_delay(
                    timestamps=timestamps[:position],
                    delays=delays[:position],
                    current_time=current_time,
                    lag_minutes=lag_minutes
                )

                if previous_delay is not None:

                    df.loc[row_index, column_name] = (
                        previous_delay
                    )

        print(f"Processed route: {route}")

    # Calculate changes in traffic delay.
    df["delay_change_5min"] = (
        df["current_delay"] - df["delay_5min_ago"]
    )

    df["delay_change_10min"] = (
        df["current_delay"] - df["delay_10min_ago"]
    )

    # Save as a completely separate dataset.
    df.to_csv(OUTPUT_FILE, index=False)

    print("\n========== ENHANCED DATASET SUMMARY ==========")

    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")

    new_features = [
        "delay_5min_ago",
        "delay_10min_ago",
        "delay_change_5min",
        "delay_change_10min"
    ]

    print("\nNew feature availability:")

    for column in new_features:
        available = df[column].notna().sum()
        missing = df[column].isna().sum()

        print(
            f"{column}: "
            f"{available} available, "
            f"{missing} missing"
        )

    print("\nNew dataset saved to:")
    print(OUTPUT_FILE)

    print("\nOriginal dataset was not modified.")


if __name__ == "__main__":
    main()
