
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


# Project paths
ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = ROOT / "dataset" / "ml_training_dataset_enhanced.csv"
MODEL_DIR = ROOT / "backend" / "models" / "gradient"

HORIZONS = [15, 30, 60]


def main():
    print("\n========== TRAFFIC MODEL PREDICTION TEST ==========\n")

    # Load the enhanced dataset
    df = pd.read_csv(DATASET_PATH)

    df["collection_timestamp"] = pd.to_datetime(
        df["collection_timestamp"], errors="coerce"
    )

    # Select the latest usable observation
    df = df.dropna(
        subset=["route", "current_delay", "collection_timestamp"]
    )

    df = df.sort_values("collection_timestamp")

    if df.empty:
        raise ValueError("No usable observation found in the dataset.")

    sample = df.iloc[[-1]].copy()

    print("SAMPLE OBSERVATION")
    print("------------------")
    print("Route:", sample.iloc[0]["route"])
    print("Timestamp:", sample.iloc[0]["collection_timestamp"])
    print("Current delay:", sample.iloc[0]["current_delay"], "minutes")

    print("\nMODEL PREDICTIONS")
    print("-----------------")

    # Test all three trained models
    for horizon in HORIZONS:

        model_path = MODEL_DIR / (
            f"traffic_model_gradient_{horizon}min.joblib"
        )

        if not model_path.exists():
            raise FileNotFoundError(
                f"Model file not found: {model_path}"
            )

        # Load saved model artifact
        artifact = joblib.load(model_path)

        model = artifact["model"]
        features = artifact["features"]

        # Check required features
        missing_features = [
            feature for feature in features
            if feature not in sample.columns
        ]

        if missing_features:
            raise ValueError(
                f"Missing features for {horizon}-minute model: "
                f"{missing_features}"
            )

        # Prepare model input in the original feature order
        X = sample[features]

        # Generate prediction
        prediction = float(model.predict(X)[0])

        if not np.isfinite(prediction):
            raise ValueError(
                f"Invalid prediction for {horizon}-minute model: "
                f"{prediction}"
            )

        print(
            f"{horizon}-minute predicted traffic delay: "
            f"{prediction:.2f} minutes"
        )

    print("\n========== ALL MODEL TESTS PASSED ==========")


if __name__ == "__main__":
    main()
