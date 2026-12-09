"""T05. Регрессия записанной скорости и сценарная оценка срока до порога."""

import argparse
import json

import numpy as np
from sklearn.base import clone
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .data_research import profile
from .features import make_preprocessor
from .thinning import mean_thinning_rate, thinning_scenario
from .validation import RANDOM_STATE, REGRESSION_EXCLUDED_FEATURES, prepare_data


def candidates():
    return {
        "mean": DummyRegressor(strategy="mean"),
        "ridge": make_pipeline(make_preprocessor(), StandardScaler(), Ridge(alpha=15)),
        "extra_trees": make_pipeline(make_preprocessor(), ExtraTreesRegressor(
            n_estimators=200, min_samples_leaf=4, random_state=RANDOM_STATE, n_jobs=1,
        )),
        "hist_gradient_boosting": make_pipeline(make_preprocessor(), HistGradientBoostingRegressor(
            max_iter=150, max_leaf_nodes=7, min_samples_leaf=10, l2_regularization=4,
            learning_rate=0.07, early_stopping=False, random_state=RANDOM_STATE,
        )),
    }


def predict_rate(model, X):
    return np.maximum(0.0, model.predict(X))


def metrics(y, predicted):
    return {
        "rows": len(y),
        "r2": float(r2_score(y, predicted)) if len(y) > 1 and np.ptp(y) > 0 else None,
        "mae_mm_per_year": float(mean_absolute_error(y, predicted)),
        "rmse_mm_per_year": float(root_mean_squared_error(y, predicted)),
    }


def evaluate_regression(path=DEFAULT_BOOK):
    data = prepare_data(path)
    coverage = profile(path)
    if data.source_sha256 != coverage["sha256"]:
        raise InputError("Книга изменилась во время оценки. Повторите запуск")
    train, test, folds = data.regression.train, data.regression.test, data.regression.folds
    if np.ptp(train.y) == 0:
        raise InputError("Для выбора модели по R² нужны различающиеся скорости в обучающей части")

    options = candidates()
    oof = {}
    with threadpool_limits(limits=1):
        for name, estimator in options.items():
            predicted = np.full(len(train.y), np.nan)
            for fit, valid in folds:
                model = clone(estimator).fit(train.X[fit], train.y[fit])
                predicted[valid] = predict_rate(model, train.X[valid])
            oof[name] = metrics(train.y, predicted)
        selected = max(oof, key=lambda name: (oof[name]["r2"], -oof[name]["mae_mm_per_year"]))
        model = clone(options[selected]).fit(train.X, train.y)
        test_metrics = metrics(test.y, predict_rate(model, test.X))
        mean_model = clone(options["mean"]).fit(train.X, train.y)
        baseline = metrics(test.y, predict_rate(mean_model, test.X))

    groups = coverage["groups"]
    return {
        "target": "recorded_corrosion_rate_mm_per_year",
        "source_sha256": data.source_sha256,
        "partition_sha256": data.partition_sha256,
        "excluded_features": REGRESSION_EXCLUDED_FEATURES,
        "sample": {
            "all_rows": coverage["rows"],
            "recorded_speed_by_class": {
                name: {"rows": row["rows"], "with_speed": row["speed_filled"]}
                for name, row in coverage["by_class"].items()
            },
            "all_fields": groups["fields"],
            "fields_with_speed": groups["fields_with_speed"],
            "speed_rows_in_largest_field": groups["speed_rows_in_largest_field"],
            "train_wells": len(set(train.groups)),
            "test_wells": len(set(test.groups)),
        },
        "training_grouped_oof": oof,
        "selected_model": selected,
        "held_out_test": test_metrics,
        "held_out_mean_baseline": baseline,
    }


def scenario_from_args(args):
    analog = (args.analog_earlier_mm, args.analog_later_mm, args.analog_elapsed_days)
    if args.rate_mm_per_year is None:
        if any(value is None for value in analog):
            raise InputError("Для аналога укажите обе толщины и интервал между замерами")
        rate = mean_thinning_rate(*analog)
        source = "analog_wall_measurements"
    else:
        if any(value is not None for value in analog):
            raise InputError("Задайте либо скорость, либо замеры аналога")
        rate = args.rate_mm_per_year
        source = "user_supplied_rate"
    return {**thinning_scenario(args.current_mm, args.limit_mm, rate, args.horizon_days), "rate_source": source}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate = commands.add_parser("evaluate", help="проверить регрессию записанного в книге показателя")
    evaluate.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    scenario = commands.add_parser("scenario", help="рассчитать срок до порога при постоянном утонении")
    scenario.add_argument("--current-mm", required=True, type=float, help="измеренная толщина целевого участка")
    scenario.add_argument("--limit-mm", required=True, type=float, help="толщина, определяющая событие")
    scenario.add_argument("--horizon-days", required=True, type=float, help="горизонт в сутках")
    scenario.add_argument("--rate-mm-per-year", type=float, help="заданная скорость утонения")
    scenario.add_argument("--analog-earlier-mm", type=float, help="ранний замер толщины участка аналога")
    scenario.add_argument("--analog-later-mm", type=float, help="поздний замер толщины того же участка аналога")
    scenario.add_argument("--analog-elapsed-days", type=float, help="интервал между замерами аналога")
    args = parser.parse_args()
    try:
        result = evaluate_regression(args.file) if args.command == "evaluate" else scenario_from_args(args)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()
