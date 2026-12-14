import unittest
from pathlib import Path
from statistics import median

import numpy as np

from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES
from nkt_agent.physics import (
    PHYSICS_FEATURE_NAMES,
    append_physics_features,
    compute_row_physics,
    physical_rate_band,
)
from nkt_agent.tabpfn_model import N_CATEGORICAL, tabpfn_columns
from nkt_agent.web_server import search_book


class PhysicsModelTests(unittest.TestCase):
    def test_de_waard_milliams_responds_physically_to_co2_ph_and_water_cut(self):
        mild = compute_row_physics({
            'Температура пластовая, оC': 20.0,
            'Давление пластовое, атм': 50.0,
            'CO2, % мол,': 0.3,
            'рН воды, ед': 8.0,
            'Cредняя обводненность, %': 15.0,
            'Cредний дебит по жидкости, м3': 30.0,
            'Диаметр НКТ': '73',
            'Толщина стенки НКТ, мм': '5.5',
            'Плотность воды, кг/м3': 1010.0,
            'Ca2+': 200.0,
            'Cl-': 1500.0,
            'HCO3-': 1200.0,
            'Общая минерализация, мг/л': 10000.0,
        })
        severe = compute_row_physics({
            'Температура пластовая, оC': 78.0,
            'Давление пластовое, атм': 200.0,
            'CO2, % мол,': 2.2,
            'рН воды, ед': 5.0,
            'Cредняя обводненность, %': 85.0,
            'Cредний дебит по жидкости, м3': 120.0,
            'Диаметр НКТ': '73',
            'Толщина стенки НКТ, мм': '5.5',
            'Плотность воды, кг/м3': 1080.0,
            'Ca2+': 400.0,
            'Cl-': 25000.0,
            'HCO3-': 200.0,
            'Общая минерализация, мг/л': 45000.0,
        })
        self.assertGreater(severe['v_dwm_adj'], mild['v_dwm_adj'] * 50)
        self.assertGreater(severe['log_cl_hco3'], mild['log_cl_hco3'])
        self.assertGreater(severe['v_liq_ms'], mild['v_liq_ms'])
        self.assertIsNotNone(mild['lsi_caco3'])

        rates, details = physical_rate_band({
            'Температура пластовая, оC': 78.0,
            'Давление пластовое, атм': 200.0,
            'CO2, % мол,': 2.2,
            'рН воды, ед': 5.0,
            'Cредняя обводненность, %': 85.0,
        })
        self.assertEqual(len(rates), 3)
        self.assertLessEqual(rates[0], rates[1])
        self.assertLessEqual(rates[1], rates[2])
        self.assertEqual(details['model'], 'de_waard_milliams_adj')

    def test_append_physics_features_preserves_tabpfn_categorical_prefix(self):
        row = np.full((1, len(FEATURE_COLUMNS)), np.nan, dtype=object)
        for idx in range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS)):
            row[0, idx] = f'cat_{idx}'
        row[0, FEATURE_COLUMNS.index('Температура пластовая, оC')] = 65.0
        row[0, FEATURE_COLUMNS.index('Давление пластовое, атм')] = 140.0
        row[0, FEATURE_COLUMNS.index('CO2, % мол,')] = 1.1
        row[0, FEATURE_COLUMNS.index('рН воды, ед')] = 6.2
        row[0, FEATURE_COLUMNS.index('Cредняя обводненность, %')] = 75.0

        hybrid = append_physics_features(row)
        self.assertEqual(hybrid.shape, (1, len(FEATURE_COLUMNS) + len(PHYSICS_FEATURE_NAMES)))

        reordered = tabpfn_columns(hybrid)
        self.assertEqual(reordered.shape, hybrid.shape)
        # First N_CATEGORICAL columns must remain strictly the categorical features
        for i in range(N_CATEGORICAL):
            self.assertTrue(str(reordered[0, i]).startswith('cat_'))
        # Last 6 columns must be numeric physics outputs (non-NaN for CO2 & DWM)
        self.assertGreater(float(reordered[0, -6]), 0.0)

    def test_real_workbook_resolves_94_percent_90_day_bias(self):
        book_path = Path(__file__).resolve().parent.parent / 'input-data' / 'NKT case.xlsx'
        if not book_path.is_file():
            self.skipTest('NKT case.xlsx not available')
        records = search_book(book_path.read_bytes(), None)
        with_fc = [r for r in records if r['forecast'] is not None]
        self.assertEqual(len(with_fc), 1035)
        self.assertTrue(all(r['forecast']['rateModel'] == 'physics_dwm' for r in with_fc))

        le_90 = sum(1 for r in with_fc if r['forecast']['daysToLimit'] is not None and r['forecast']['daysToLimit'] <= 90)
        gt_365 = sum(1 for r in with_fc if r['forecast']['daysToLimit'] is None or r['forecast']['daysToLimit'] > 365)
        zeros_90 = sum(1 for r in with_fc if r['forecast']['result']['scenarios'][0]['wall_at_horizon_mm'] == 0)
        rates = [r['forecast']['rate'] for r in with_fc]
        self.assertLess(le_90 / len(with_fc), 0.10)
        self.assertGreater(gt_365 / len(with_fc), 0.75)
        self.assertEqual(zeros_90, 0)
        self.assertGreaterEqual(min(rates), 0.03)
        self.assertLessEqual(max(rates), 8.0)

        pos_rates = [r['forecast']['rate'] for r in with_fc if r['corrosionObserved'] is True]
        neg_rates = [r['forecast']['rate'] for r in with_fc if r['corrosionObserved'] is False]
        self.assertGreater(median(pos_rates), median(neg_rates) * 3)


if __name__ == '__main__':
    unittest.main()
