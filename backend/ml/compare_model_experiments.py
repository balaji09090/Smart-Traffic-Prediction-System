
import json
import csv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = PROJECT_ROOT / "backend" / "models"

REPORTS = {
    "Random Forest": MODEL_DIR / "training_results.json",
    "Enhanced Random Forest": MODEL_DIR / "enhanced" / "training_results_enhanced.json",
    "HistGradientBoosting": MODEL_DIR / "gradient" / "training_results_gradient.json",
}

OUTPUT_JSON = MODEL_DIR / "combined_experiment_comparison.json"
OUTPUT_CSV = MODEL_DIR / "combined_experiment_comparison.csv"

METRICS = ["MAE", "RMSE", "R2"]


def load_reports():
    reports = {}

    for algorithm, path in REPORTS.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing report: {path}")

        with open(path, "r", encoding="utf-8") as file:
            reports[algorithm] = json.load(file)

    return reports


def build_comparison(reports):
    comparison = []

    for horizon in [15, 30, 60]:
        entry = {
            "horizon_minutes": horizon,
            "algorithms": {},
            "baseline": None,
            "best_ml_model": {},
        }

        for algorithm, records in reports.items():
            record = next(
                (item for item in records
                 if item["horizon_minutes"] == horizon),
                None,
            )

            if record is None:
                raise ValueError(
                    f"{algorithm} is missing the {horizon}-minute result"
                )

            model_key = (
                "gradient_boosting"
                if algorithm == "HistGradientBoosting"
                else "random_forest"
            )

            entry["algorithms"][algorithm] = record[model_key]

            if entry["baseline"] is None:
                entry["baseline"] = record["baseline"]

            elif entry["baseline"] != record["baseline"]:
                raise ValueError(
                    f"Baseline mismatch at {horizon} minutes"
                )

        for metric in METRICS:
            best_algorithm = (
                min(
                    entry["algorithms"],
                    key=lambda name: entry["algorithms"][name][metric],
                )
                if metric != "R2"
                else max(
                    entry["algorithms"],
                    key=lambda name: entry["algorithms"][name][metric],
                )
            )

            entry["best_ml_model"][metric] = {
                "algorithm": best_algorithm,
                "value": entry["algorithms"][best_algorithm][metric],
                "baseline_value": entry["baseline"][metric],
            }

        comparison.append(entry)

    return comparison


def save_json(comparison):
    with open(OUTPUT_JSON, "w", encoding="utf-8") as file:
        json.dump(comparison, file, indent=4)

    print(f"\nJSON report saved: {OUTPUT_JSON}")


def save_csv(comparison):
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        writer.writerow([
            "Horizon",
            "Algorithm",
            "MAE",
            "RMSE",
            "R2",
            "Baseline_MAE",
            "Baseline_RMSE",
            "Baseline_R2",
        ])

        for entry in comparison:
            for algorithm, metrics in entry["algorithms"].items():
                baseline = entry["baseline"]

                writer.writerow([
                    entry["horizon_minutes"],
                    algorithm,
                    metrics["MAE"],
                    metrics["RMSE"],
                    metrics["R2"],
                    baseline["MAE"],
                    baseline["RMSE"],
                    baseline["R2"],
                ])

    print(f"CSV report saved: {OUTPUT_CSV}")


def print_summary(comparison):
    print("\n========== FINAL MODEL COMPARISON ==========")

    for entry in comparison:
        horizon = entry["horizon_minutes"]

        print(f"\n{horizon}-MINUTE PREDICTION")

        for algorithm, metrics in entry["algorithms"].items():
            print(
                f"{algorithm}: "
                f"MAE={metrics['MAE']}, "
                f"RMSE={metrics['RMSE']}, "
                f"R2={metrics['R2']}"
            )

        baseline = entry["baseline"]

        print(
            f"Baseline: MAE={baseline['MAE']}, "
            f"RMSE={baseline['RMSE']}, "
            f"R2={baseline['R2']}"
        )

        print("Best ML model by metric:")

        for metric, result in entry["best_ml_model"].items():
            print(
                f"{metric}: {result['algorithm']} "
                f"({result['value']})"
            )


def main():
    print("SMART TRAFFIC PREDICTION")
    print("COMBINED ML EXPERIMENT COMPARISON")

    reports = load_reports()
    comparison = build_comparison(reports)

    save_json(comparison)
    save_csv(comparison)
    print_summary(comparison)

    print("\n========== COMPARISON COMPLETED ==========")


if __name__ == "__main__":
    main()
