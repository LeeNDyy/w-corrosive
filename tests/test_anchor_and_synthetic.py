import unittest
from pathlib import Path

import numpy as np

from nkt_agent.analysis import DEFAULT_BOOK, SPEED, TARGET, WELL, read_book
from nkt_agent.anchor_pipeline import CAUSAL_MASKED_FEATURES, select_top20_anchor_wells
from nkt_agent.data_research import PERFORATION_DEPTH, PH, PUMP_DEPTH, WELL_DEPTH
from nkt_agent.features import FEATURE_COLUMNS, OPERATING_DAYS, feature_matrix, mask_features
from nkt_agent.synthetic import (
    COL_INDEX,
    MINERALIZATION,
    RESERVOIR_PRESSURE,
    WATER_CUT,
    WATER_DENSITY,
    WELLHEAD_PRESSURE,
    augment_train_physics,
    check_physical_invariants,
    project_physical_invariants,
)
from nkt_agent.thinning import CRITICAL_THINNING_PERCENT, CRITICAL_THINNING_RATIO, critical_wall_limit, thinning_scenario
from nkt_agent.well_rate import LIQUID_RATE, ReferenceRates


class Threshold12AndCausalTests(unittest.TestCase):
    def test_critical_thinning_12_percent(self):
        self.assertAlmostEqual(CRITICAL_THINNING_RATIO, 0.12)
        self.assertEqual(CRITICAL_THINNING_PERCENT, 12)
        limit = critical_wall_limit(6.0)
        self.assertAlmostEqual(limit, 5.28)
        sc = thinning_scenario(6.0, limit, 1.44, 182.5)
        self.assertEqual(sc["critical_thinning_percent"], 12)
        self.assertAlmostEqual(sc["wall_at_horizon_mm"], 5.28)
        self.assertAlmostEqual(sc["thinning_percent_at_horizon"], 12.0)
        self.assertTrue(sc["reaches_limit_by_horizon_under_assumptions"])

    def test_project_and_check_physical_invariants(self):
        row = np.array([None] * len(FEATURE_COLUMNS), dtype=object)
        row[COL_INDEX[WELL_DEPTH]] = 1500.0
        row[COL_INDEX[PUMP_DEPTH]] = 2200.0  # нарушает глубину ствола
        row[COL_INDEX[PERFORATION_DEPTH]] = 1800.0  # нарушает глубину ствола
        row[COL_INDEX[WATER_CUT]] = 115.0  # > 100%
        row[COL_INDEX[PH]] = 1.5  # < 4
        row[COL_INDEX[WATER_DENSITY]] = 850.0  # < 1000
        row[COL_INDEX[RESERVOIR_PRESSURE]] = 120.0
        row[COL_INDEX[WELLHEAD_PRESSURE]] = 140.0  # >= пластового
        row[COL_INDEX["Ca2+"]] = 5000.0
        row[COL_INDEX["Cl-"]] = 60000.0
        row[COL_INDEX[MINERALIZATION]] = 10000.0  # < суммы ионов
        row[COL_INDEX[OPERATING_DAYS]] = 900.0

        projected = project_physical_invariants(row, max_operating_days=500.0)
        self.assertEqual(check_physical_invariants(np.array([projected], dtype=object), max_operating_days=500.0), [])
        self.assertLessEqual(projected[COL_INDEX[PUMP_DEPTH]], projected[COL_INDEX[WELL_DEPTH]])
        self.assertLess(projected[COL_INDEX[WELLHEAD_PRESSURE]], projected[COL_INDEX[RESERVOIR_PRESSURE]])
        self.assertGreaterEqual(projected[COL_INDEX[MINERALIZATION]], 65000.0)
        self.assertLessEqual(projected[COL_INDEX[OPERATING_DAYS]], 500.0)

    def test_reference_rates_whitelist_and_causal_operating_days_guard(self):
        headers = [LIQUID_RATE, WATER_CUT, "Температура пластовая, оC", SPEED, OPERATING_DAYS]
        refs = ReferenceRates(headers, allowed_wells={"W1", "W2", "W3", "W4"})
        refs.add("W1", [20.0, 80.0, 50.0, 1.0, 100.0])
        refs.add("W2", [21.0, 80.0, 50.0, 2.0, 150.0])
        refs.add("W3", [22.0, 80.0, 50.0, 3.0, 180.0])
        refs.add("W4", [20.0, 80.0, 50.0, 9.0, 400.0])
        refs.add("W5_HELD_OUT", [20.0, 80.0, 50.0, 99.0, 50.0])  # вне whitelist

        target = refs.values([20.0, 80.0, 50.0, None, None])
        all_scales = refs.scales(excluded_well="TARGET")
        self.assertEqual(refs.nearby_rates(target, all_scales, excluded_well="TARGET"), (1.0, 9.0, 2.0, 3.0))

        causal_scales = refs.scales(excluded_well="TARGET", max_operating_days=200.0)
        self.assertEqual(
            refs.nearby_rates(target, causal_scales, excluded_well="TARGET", max_operating_days=200.0),
            (1.0, 2.0, 3.0),
        )

    def test_top20_anchors_zero_overlap_and_physics_synthetic_on_real_book(self):
        if not Path(DEFAULT_BOOK).exists():
            self.skipTest("input-data/NKT case.xlsx not found")
        headers, rows, *_ = read_book(DEFAULT_BOOK)
        idx = {h: i for i, h in enumerate(headers)}
        pos_wells, neg_wells = select_top20_anchor_wells(headers, rows, n_pos=10, n_neg=10)
        self.assertEqual(len(pos_wells), 10)
        self.assertEqual(len(neg_wells), 10)
        anchor_wells = set(pos_wells) | set(neg_wells)
        self.assertEqual(len(anchor_wells), 20)
        all_wells = {str(r[idx[WELL]]).strip() for r in rows}
        holdout_wells = all_wells - anchor_wells
        self.assertEqual(anchor_wells & holdout_wells, set())

        # Ни одна опорная скважина не имеет противоречивых меток 0 и 1
        by_well = {}
        for row in rows:
            code = str(row[idx[WELL]]).strip()
            if code in anchor_wells:
                by_well.setdefault(code, set()).add(int(row[idx[TARGET]]))
        for code, labels in by_well.items():
            self.assertEqual(len(labels), 1, f"Contradictory labels in anchor well {code}")

        # Маскирование каузального признака и генерация физической синтетики строго на anchor-train
        X_all = mask_features(feature_matrix(headers, rows), CAUSAL_MASKED_FEATURES)
        op_i = COL_INDEX[OPERATING_DAYS]
        self.assertTrue(all(v is None or (isinstance(v, float) and np.isnan(v)) for v in X_all[:, op_i]))

        anchor_indices = [i for i, r in enumerate(rows) if str(r[idx[WELL]]).strip() in anchor_wells]
        X_train = X_all[anchor_indices]
        y_train = np.array([int(rows[i][idx[TARGET]]) for i in anchor_indices], dtype=int)
        X_aug, y_aug = augment_train_physics(X_train, y_train, multiplier=3, random_state=42)
        self.assertEqual(len(X_aug), len(X_train) * 4)
        self.assertEqual(len(y_aug), len(X_aug))
        self.assertEqual(check_physical_invariants(X_aug[len(X_train):]), [])

        # Ограничение max_total_rows (режим до 1000 строк для TabPFN v2 CPU)
        target_cap = len(X_train) + 10
        X_cap, y_cap = augment_train_physics(X_train, y_train, multiplier=3, max_total_rows=target_cap, random_state=42)
        self.assertEqual(len(X_cap), target_cap)
        self.assertEqual(len(y_cap), target_cap)
        self.assertEqual(check_physical_invariants(X_cap[len(X_train):]), [])


if __name__ == "__main__":
    unittest.main()
