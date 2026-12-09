from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from nkt_agent import analysis
from nkt_agent.data_research import CONTEXT, DAMAGE_TYPE, FAILURES, PH, RECORD_ID
from nkt_agent.features import (
    CATEGORICAL_FEATURES, FEATURE_COLUMNS, NUMERIC_FEATURES, OPERATING_DAYS, WALL_THICKNESS,
    feature_matrix, make_preprocessor,
)
from nkt_agent.validation import (
    PROTOCOL_VERSION, StableRegressionGroupKFold, prepare_data, validation_report, well_groups,
)


SOURCE_BOOK = Path(__file__).resolve().parents[1] / analysis.DEFAULT_BOOK


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prepared = prepare_data(SOURCE_BOOK)

    def test_outer_holdout_has_no_shared_wells_even_across_tasks(self):
        classification = self.prepared.classification
        regression = self.prepared.regression
        train_wells = set(classification.train.groups) | set(regression.train.groups)
        test_wells = set(classification.test.groups) | set(regression.test.groups)
        self.assertTrue(train_wells.isdisjoint(test_wells))
        for partition in (classification.train, classification.test):
            self.assertEqual(set(partition.y), {0, 1})
        for partition in (regression.train, regression.test):
            self.assertGreater(len(partition.y), 0)

    def test_inner_folds_cover_training_rows_without_crossing_groups(self):
        for mode in ("classification", "regression"):
            task = getattr(self.prepared, mode)
            fold_coverage = Counter()
            test_wells = set(task.test.groups)
            with self.subTest(mode=mode):
                self.assertEqual(len(task.folds), 5)
                for train_indices, validation_indices in task.folds:
                    train_rows = set(train_indices)
                    validation_rows = set(validation_indices)
                    self.assertTrue(train_rows.isdisjoint(validation_rows))
                    self.assertEqual(train_rows | validation_rows, set(range(len(task.train.y))))
                    train_wells = set(task.train.groups[train_indices])
                    validation_wells = set(task.train.groups[validation_indices])
                    self.assertTrue(train_wells.isdisjoint(validation_wells))
                    self.assertTrue((train_wells | validation_wells).isdisjoint(test_wells))
                    if mode == "classification":
                        self.assertEqual(set(task.train.y[train_indices]), {0, 1})
                        self.assertEqual(set(task.train.y[validation_indices]), {0, 1})
                    fold_coverage.update(validation_indices)
                self.assertEqual(fold_coverage, Counter(range(len(task.train.y))))

    def test_targets_and_identifiers_are_excluded_from_features(self):
        excluded_fields = {
            RECORD_ID, *CONTEXT, analysis.WELL, analysis.TARGET, analysis.SPEED,
            analysis.CONFIDENCE, analysis.DAMAGED_STRENGTH, DAMAGE_TYPE, FAILURES,
            "марка стали", "Feобщ",
        }
        self.assertTrue(set(FEATURE_COLUMNS).isdisjoint(excluded_fields))
        self.assertEqual(len(set(FEATURE_COLUMNS)), len(FEATURE_COLUMNS))
        for mode in ("classification", "regression"):
            task = getattr(self.prepared, mode)
            for partition in (task.train, task.test):
                self.assertEqual(partition.X.shape, (len(partition.y), len(FEATURE_COLUMNS)))

    def test_regression_uses_only_measured_speeds(self):
        headers, rows, _ = analysis.read_book(SOURCE_BOOK)
        id_index = headers.index(RECORD_ID)
        speed_index = headers.index(analysis.SPEED)
        expected = {
            row[id_index]: row[speed_index] for row in rows
            if not analysis.blank(row[speed_index])
        }
        regression = self.prepared.regression
        observed = dict(zip(regression.train.record_ids, regression.train.y))
        observed.update(zip(regression.test.record_ids, regression.test.y))
        self.assertEqual(len(regression.train.y) + len(regression.test.y), len(expected))
        self.assertEqual(observed, expected)

    def test_regression_masks_inputs_that_reconstruct_the_target(self):
        days = FEATURE_COLUMNS.index(OPERATING_DAYS)
        thickness = FEATURE_COLUMNS.index(WALL_THICKNESS)
        regression = self.prepared.regression
        for partition in (regression.train, regression.test):
            self.assertTrue(np.isnan(partition.X[:, days].astype(float)).all())
            self.assertTrue(all(value is None for value in partition.X[:, thickness]))
        classification = self.prepared.classification
        self.assertTrue(np.isfinite(classification.train.X[:, days].astype(float)).any())
        self.assertTrue(any(value is not None for value in classification.train.X[:, thickness]))

    def test_well_grouping_normalizes_surrounding_whitespace(self):
        groups = well_groups([("well-1",), (" well-1\t",), ("well-2",)], {analysis.WELL: 0})
        np.testing.assert_array_equal(groups, ["well-1", "well-1", "well-2"])

    def test_split_is_reproducible_for_same_source(self):
        repeated = prepare_data(SOURCE_BOOK)
        self.assertEqual(self.prepared.source_sha256, analysis.file_hash(SOURCE_BOOK))
        self.assertEqual(
            self.prepared.partition_sha256,
            "eeb5c5230db19b510b44a874199bfb41e910df64ec468b26069a5faa036b590b",
            "Изменился состав выборок протокола t03-v2",
        )
        self.assertEqual(PROTOCOL_VERSION, "t03-v2")
        self.assertEqual(repeated.source_sha256, self.prepared.source_sha256)
        self.assertEqual(repeated.partition_sha256, self.prepared.partition_sha256)
        for mode in ("classification", "regression"):
            original_task = getattr(self.prepared, mode)
            repeated_task = getattr(repeated, mode)
            with self.subTest(mode=mode):
                np.testing.assert_array_equal(original_task.train.record_ids, repeated_task.train.record_ids)
                np.testing.assert_array_equal(original_task.test.record_ids, repeated_task.test.record_ids)
                for original_fold, repeated_fold in zip(original_task.folds, repeated_task.folds):
                    for original_indices, repeated_indices in zip(original_fold, repeated_fold):
                        np.testing.assert_array_equal(original_indices, repeated_indices)

    def test_outer_and_classification_membership_match_v1_snapshot(self):
        # Снимки получены до изменения регрессионных внутренних фолдов.
        def digest(value):
            encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            return sha256(encoded).hexdigest()

        classification = self.prepared.classification
        regression = self.prepared.regression
        outer = [
            {"train": task.train.record_ids.tolist(), "test": task.test.record_ids.tolist()}
            for task in (classification, regression)
        ]
        classification_membership = {
            **outer[0],
            "validation": [classification.train.record_ids[v].tolist() for _, v in classification.folds],
        }
        self.assertEqual(digest(outer), "dba2f9b05598cc70ff246c92405ac58e3a30f65cda1b74555331bf7057dd2f19")
        self.assertEqual(digest(classification_membership), "bfc6fb32a41094dc49d20e2eb6ad8d6709053a36f1805233fd11757c98cdd07c")

    def test_validation_report_fits_only_training_rows_in_each_fold_and_final_fit(self):
        expected_fits = []
        for task in (self.prepared.classification, self.prepared.regression):
            expected_fits.extend(task.train.X[fit] for fit, _ in task.folds)
            expected_fits.append(task.train.X)
        with patch("nkt_agent.validation.make_preprocessor") as factory:
            transformer = factory.return_value
            transformer.fit.return_value = transformer
            transformer.transform.return_value = np.empty((0, 0))
            validation_report(SOURCE_BOOK)

        self.assertEqual(factory.call_count, len(expected_fits))
        self.assertEqual(transformer.fit.call_count, len(expected_fits))
        numeric_indices = [FEATURE_COLUMNS.index(name) for name in NUMERIC_FEATURES]
        categorical_indices = [FEATURE_COLUMNS.index(name) for name in CATEGORICAL_FEATURES]
        for call, expected in zip(transformer.fit.call_args_list, expected_fits):
            (observed,) = call.args
            np.testing.assert_array_equal(
                np.asarray(observed[:, numeric_indices], dtype=float),
                np.asarray(expected[:, numeric_indices], dtype=float),
            )
            np.testing.assert_array_equal(observed[:, categorical_indices], expected[:, categorical_indices])


class StableRegressionGroupKFoldTests(unittest.TestCase):
    def test_equal_counts_and_permuted_rows_preserve_group_assignments(self):
        fixtures = (
            ("CCCBBBAAAGGFFEEDD", [{"A"}, {"B"}, {"C"}, {"D", "F"}, {"E", "G"}]),
            ("ZZZZAAABBCDE", [{"Z"}, {"A"}, {"B"}, {"C", "E"}, {"D"}]),
        )
        for values, expected in fixtures:
            with self.subTest(groups=values):
                self.assert_group_assignments(np.array(list(values)), expected)

    def assert_group_assignments(self, groups, expected):
        permutations = (np.arange(len(groups)), np.arange(len(groups))[::-1],
                        np.random.default_rng(42).permutation(len(groups)))
        for permutation in permutations:
            permuted = groups[permutation]
            folds = tuple(StableRegressionGroupKFold().split(permuted, None, permuted))
            self.assertEqual([set(permuted[validation]) for _, validation in folds], expected)
            coverage = Counter()
            for fit, validation in folds:
                self.assertEqual(set(fit) | set(validation), set(range(len(groups))))
                self.assertTrue(set(fit).isdisjoint(validation))
                self.assertTrue(set(permuted[fit]).isdisjoint(permuted[validation]))
                coverage.update(validation)
            self.assertEqual(coverage, Counter(range(len(groups))))


class PreprocessingTests(unittest.TestCase):
    def test_feature_matrix_preserves_zero_and_defers_missing_value_imputation(self):
        diameter = "Диаметр НКТ"
        pump_type = "Тип насоса"
        values = {PH: "7,25", "Ca2+": 0, diameter: "73/89"}
        headers = FEATURE_COLUMNS[::-1]
        row = tuple(values.get(name) for name in headers)
        normalized = dict(zip(FEATURE_COLUMNS, feature_matrix(headers, [row])[0]))
        self.assertEqual(normalized[PH], 7.25)
        self.assertEqual(normalized["Ca2+"], 0.0)
        self.assertTrue(np.isnan(normalized["Mg2+"]))
        self.assertEqual(normalized[diameter], "73/89")
        self.assertIsNone(normalized[pump_type])

    def test_validation_values_do_not_change_median_or_add_categories(self):
        rows = np.empty((5, len(FEATURE_COLUMNS)), dtype=object)
        numeric_indices = [FEATURE_COLUMNS.index(name) for name in NUMERIC_FEATURES]
        categorical_indices = [FEATURE_COLUMNS.index(name) for name in CATEGORICAL_FEATURES]
        rows[:, numeric_indices] = 2.0
        rows[:, categorical_indices] = "обычное"
        rows[:, numeric_indices[0]] = [2.0, 6.0, np.nan, 1000.0, np.nan]
        rows[:, numeric_indices[1]] = [np.nan, np.nan, np.nan, 123.0, np.nan]
        rows[:, categorical_indices[0]] = ["известное", "известное", None, "новое", None]

        preprocessor = make_preprocessor()
        train = preprocessor.fit_transform(rows[:3])
        validation = preprocessor.transform(rows[3:])
        if hasattr(validation, "toarray"):
            validation = validation.toarray()
            train = train.toarray()

        numeric = preprocessor.output_indices_["numeric"]
        categorical = preprocessor.output_indices_["categorical"]
        np.testing.assert_array_equal(validation[:, numeric][:, :2], [[1000.0, 123.0], [4.0, 0.0]])
        missing_category = train[2, categorical][:2]
        self.assertEqual(missing_category.sum(), 1)
        np.testing.assert_array_equal(validation[1, categorical][:2], missing_category)
        np.testing.assert_array_equal(validation[0, categorical][:2], [0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
