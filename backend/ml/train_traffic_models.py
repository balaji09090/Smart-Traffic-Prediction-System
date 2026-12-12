
from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


# =====================================================
# PROJECT PATHS
# =====================================================

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

DATASET_FILE = PROJECT_DIR / "dataset" / "ml_training_dataset.csv"
MODEL_DIR = BACKEND_DIR / "models"

MODEL_DIR.mkdir(parents=True, exist_ok=True)


# =====================================================
# CONFIGURATION
# =====================================================

HORIZONS = [15, 30, 60]

FEATURES = [
    "route",
    "hour",
    "day_of_week",
    "month",
    "current_delay",
    "origin_temperature_c",
    "origin_humidity_percent",
    "origin_precipitation_mm",
    "origin_rain_mm",
    "origin_wind_speed_kmh",
    "origin_visibility_m",
    "destination_temperature_c",
    "destination_humidity_percent",
    "destination_precipitation_mm",
    "destination_rain_mm",
    "destination_wind_speed_kmh",
    "destination_visibility_m",
]

CATEGORICAL_FEATURES = ["route"]

NUMERICAL_FEATURES = [
    feature for feature in FEATURES
    if feature not in CATEGORICAL_FEATURES
]

TEST_FRACTION = 0.20
RANDOM_STATE = 42


# =====================================================
# LOAD AND VALIDATE DATASET
# =====================================================

def load_dataset():

    print("\n========== LOADING ML DATASET ==========\n")

    if not DATASET_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATASET_FILE}"
        )

    df = pd.read_csv(DATASET_FILE)

    required_columns = FEATURES + [
        "collection_timestamp",
        *[f"target_{h}min" for h in HORIZONS],
    ]

    missing_columns = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    df["collection_timestamp"] = pd.to_datetime(
        df["collection_timestamp"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["collection_timestamp", "current_delay"]
    )

    df = df.sort_values(
        "collection_timestamp"
    ).reset_index(drop=True)

    print("Dataset rows:", len(df))
    print("Dataset columns:", len(df.columns))

    return df


# =====================================================
# CHRONOLOGICAL TRAIN / TEST SPLIT
# =====================================================

def chronological_split(df):

    unique_times = np.sort(
        df["collection_timestamp"].unique()
    )

    if len(unique_times) < 2:
        raise ValueError(
            "Not enough unique timestamps for a chronological split."
        )

    split_index = int(
        len(unique_times) * (1 - TEST_FRACTION)
    )

    split_index = min(
        max(split_index, 1),
        len(unique_times) - 1
    )

    cutoff_time = unique_times[split_index]

    train_df = df[
        df["collection_timestamp"] < cutoff_time
    ].copy()

    test_df = df[
        df["collection_timestamp"] >= cutoff_time
    ].copy()

    print("\n========== CHRONOLOGICAL SPLIT ==========")
    print("Training rows:", len(train_df))
    print("Testing rows:", len(test_df))
    print("Test begins at:", cutoff_time)

    return train_df, test_df, cutoff_time


# =====================================================
# BUILD RANDOM FOREST PIPELINE
# =====================================================

def build_model():

    numerical_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(strategy="median")
            )
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(strategy="most_frequent")
            ),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore")
            )
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "numerical",
                numerical_pipeline,
                NUMERICAL_FEATURES
            ),
            (
                "categorical",
                categorical_pipeline,
                CATEGORICAL_FEATURES
            )
        ]
    )

    random_forest = RandomForestRegressor(
        n_estimators=300,
        max_depth=12,
        min_samples_leaf=3,
        random_state=RANDOM_STATE,
        n_jobs=-1
    )

    model = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("regressor", random_forest)
        ]
    )

    return model


# =====================================================
# EVALUATION
# =====================================================

def evaluate_predictions(y_true, predictions):

    mae = mean_absolute_error(
        y_true,
        predictions
    )

    rmse = np.sqrt(
        mean_squared_error(
            y_true,
            predictions
        )
    )

    r2 = r2_score(
        y_true,
        predictions
    )

    return {
        "MAE": round(float(mae), 4),
        "RMSE": round(float(rmse), 4),
        "R2": round(float(r2), 4)
    }



def train_horizon(df, horizon, cutoff_time):

    target_column = f"target_{horizon}min"
    target_timestamp_column = f"target_{horizon}min_timestamp"

    print(f"\n========== TRAINING {horizon}-MINUTE MODEL ==========\n")

    # Keep rows with valid targets and target timestamps.
    valid_df = df.dropna(
        subset=[target_column, target_timestamp_column]
    ).copy()

    valid_df[target_timestamp_column] = pd.to_datetime(
        valid_df[target_timestamp_column],
        errors="coerce"
    )

    valid_df = valid_df.dropna(
        subset=[target_timestamp_column]
    )

    # Training rows must have their target timestamps
    # strictly before the testing boundary.
    train_df = valid_df[
        (valid_df["collection_timestamp"] < cutoff_time)
        & (valid_df[target_timestamp_column] < cutoff_time)
    ].copy()

    # Test rows begin at the chronological boundary.
    test_df = valid_df[
        valid_df["collection_timestamp"] >= cutoff_time
    ].copy()

    if len(train_df) < 10 or len(test_df) < 2:
        print("Not enough training or testing records.")
        return None

    X_train = train_df[FEATURES]
    y_train = train_df[target_column]

    X_test = test_df[FEATURES]
    y_test = test_df[target_column]

    print("Training samples:", len(train_df))
    print("Testing samples:", len(test_df))

    # Train model.
    model = build_model()

    model.fit(
        X_train,
        y_train
    )

    predictions = model.predict(X_test)

    # Baseline: assume future delay equals current delay.
    baseline_predictions = X_test["current_delay"].to_numpy()

    model_metrics = evaluate_predictions(
        y_test,
        predictions
    )

    baseline_metrics = evaluate_predictions(
        y_test,
        baseline_predictions
    )

    print("\nRANDOM FOREST RESULTS")
    for metric, value in model_metrics.items():
        print(f"{metric}: {value}")

    print("\nCURRENT-DELAY BASELINE RESULTS")
    for metric, value in baseline_metrics.items():
        print(f"{metric}: {value}")

    # Save trained model and its metadata.
    model_path = (
        MODEL_DIR /
        f"traffic_model_{horizon}min.joblib"
    )

    joblib.dump(
        {
            "model": model,
            "features": FEATURES,
            "target": target_column,
            "horizon_minutes": horizon,
            "model_type": "RandomForestRegressor",
            "training_cutoff": str(cutoff_time),
        },
        model_path
    )

    print("\nSaved model:", model_path)

    return {
        "horizon_minutes": horizon,
        "training_samples": len(train_df),
        "testing_samples": len(test_df),
        "random_forest": model_metrics,
        "baseline": baseline_metrics,
        "model_file": str(model_path)
    }



# =====================================================
# MAIN TRAINING FUNCTION
# =====================================================

def main():

    print("\n==========================================")
    print(" SMART TRAFFIC PREDICTION")
    print(" MACHINE LEARNING MODEL TRAINING")
    print("==========================================")

    df = load_dataset()

    train_df, test_df, cutoff_time = chronological_split(df)

    results = []

    for horizon in HORIZONS:

        result = train_horizon(
            df,
            horizon,
            cutoff_time
        )

        if result is not None:
            results.append(result)

    if not results:
        raise RuntimeError(
            "No models were trained successfully."
        )

    report_path = MODEL_DIR / "training_results.json"

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            results,
            file,
            indent=4
        )

    print("\n========== TRAINING SUMMARY ==========")

    for result in results:

        print(
            f"\n{result['horizon_minutes']}-minute model"
        )

        print(
            "Random Forest MAE:",
            result["random_forest"]["MAE"]
        )

        print(
            "Baseline MAE:",
            result["baseline"]["MAE"]
        )

    print("\nResults saved to:", report_path)

    print("\n========== ALL MODELS TRAINED ==========\n")


if __name__ == "__main__":
    main()
