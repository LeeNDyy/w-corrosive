"""Сравнение бустингов и правил выбора порога на вложенных группах T03 train."""

import argparse
import json

import numpy as np
import sklearn
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates
from .classification_physical_study import nested_evaluate
from .validation import PROTOCOL_VERSION, RANDOM_STATE, prepare_data


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        models = candidates()
        names = ("hist_gradient_boosting", "hist_gradient_boosting_small_leaves")
        results = {
            name: nested_evaluate(task.train, task.folds, models[name], include_balanced=True)
            for name in names
        }
    return {
        "scope": "Только ранее изученные обучающие группы T03. Отложенный тест не оценивался.",
        "data_protocol": PROTOCOL_VERSION,
        "source_sha256": prepared.source_sha256,
        "partition_sha256": prepared.partition_sha256,
        "numpy_version": np.__version__,
        "scikit_learn_version": sklearn.__version__,
        "random_state": RANDOM_STATE,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        result = run_study(args.file)
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
