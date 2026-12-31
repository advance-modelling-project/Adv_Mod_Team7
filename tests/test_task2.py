"""Hand-calculated Task 2 examples and data quality checks."""
import unittest

import numpy as np
import pandas as pd

from analysis.evaluate_task2 import paired_summary
from analysis.run_task2 import design
from analysis.task2_kpis import CORE, core_kpis, validate_grid
from task2_inputs.shared_core_kpi import _orders_to_rti


class CoreKPITests(unittest.TestCase):
    def setUp(self):
        self.tables = {
            'Stock': pd.DataFrame([
                (0, 'POOL_UNWASHED', 9000), (1, 'POOL_WASHED', 40), (1, 'POOL_UNWASHED', 20),
                (1, 'POOL_BUFFER', 20), (1, 'PRO_1', 20), (2, 'POOL_WASHED', 10),
                (2, 'POOL_UNWASHED', 30), (2, 'PRO_1', 10), (2, 'PRO_2', 30), (2, 'RDC_REVERSE', 20),
            ], columns=['Step', 'Warehouse', 'Quantity']),
            'Backorders': pd.DataFrame([
                (0, 'PRO_1', 9000), (1, 'POOL_WASHED', 200), (1, 'PRO_1', 5),
                (2, 'POOL_WASHED', 200), (2, 'POOL_UNWASHED', 400),
            ], columns=['Step', 'Warehouse', 'Quantity']),
            'Flows': pd.DataFrame([
                (0, 'PRO_1', 'RDC', 9000), (1, 'PRO_1', 'RDC', 10), (2, 'PRO_2', 'RDC', 30),
                (1, 'POOL', 'PRO_1', 200), (2, 'RDC', 'POOL', 400), (2, 'RDC', 'RPOS', 10),
            ], columns=['Step', 'Origin', 'Destination', 'Quantity']),
        }

    def test_ten_metrics_exclude_day_zero_and_use_daily_shares(self):
        result = core_kpis(self.tables)
        self.assertEqual(list(result), CORE)
        self.assertEqual(list(result.values()), [805, 400, 5, 2, 60, 25, .5, 30, 73, 2])

    def test_zero_denominators_and_empty_backlog(self):
        for frame in self.tables.values():
            frame['Quantity'] = 0
        self.tables['Backorders'] = self.tables['Backorders'].iloc[:0]
        result = core_kpis(self.tables)
        for key in ('POOL_Unwashed_Stock_Share', 'RTI_Circulation_Intensity', 'Reverse_Closure_Ratio'):
            self.assertTrue(np.isnan(result[key]))
        self.assertEqual(result['Total_Backorders_RTI'], 0)
        self.assertEqual(result['Total_Backorder_Days'], 0)

    def test_empty_horizon_rejected(self):
        self.tables['Stock'] = self.tables['Stock'].iloc[:1]
        with self.assertRaisesRegex(ValueError, 'No operating days'):
            core_kpis(self.tables)

    def test_orders_convert_ul_once(self):
        orders = pd.DataFrame({'UoM': ['UL', 'RTI'], 'Quantity': [33, 25]})
        self.assertEqual(_orders_to_rti(orders).tolist(), [6600, 25])

    def test_duplicate_and_missing_cells_rejected(self):
        keys = ['Step', 'Warehouse']
        expected = pd.MultiIndex.from_product([[0, 1], ['PRO_1']])
        grid = pd.DataFrame([(0, 'PRO_1', 0), (1, 'PRO_1', 0)], columns=keys + ['Quantity'])
        validate_grid(grid, keys, expected)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            validate_grid(pd.concat([grid, grid.iloc[:1]]), keys, expected)
        with self.assertRaisesRegex(ValueError, 'Missing'):
            validate_grid(grid.iloc[:1], keys, expected)

    def test_pilot_seeds_are_a_prefix_of_the_full_design(self):
        self.assertEqual(design(3), design(20)[:3])
        self.assertEqual(len(set(seed for _, seed in design(20))), 20)

    def test_paired_differences_effects_and_zero_baselines(self):
        base = pd.DataFrame({key: [0, 10, 20, 30] for key in CORE})
        rfid = pd.DataFrame({key: [1, 12, 23, 34] for key in CORE})
        rfid[CORE[1]] = base[CORE[1]]
        diffs, summary = paired_summary(base, rfid)
        self.assertEqual(diffs[CORE[0]].tolist(), [1, 2, 3, 4])
        self.assertTrue(np.isnan(diffs[CORE[0] + '_relative_pct'].iloc[0]))
        self.assertEqual(summary.loc[0, 'mean_delta'], 2.5)
        self.assertEqual(summary.loc[0, 'iqr_delta'], 1.5)
        self.assertEqual(summary.loc[0, 'sign_p'], .125)
        self.assertEqual(summary.loc[0, 'holm_p'], 1)
        self.assertEqual(summary.loc[0, 'sign_effect'], 1)
        self.assertEqual(summary.loc[1, 'ties'], 4)
        self.assertTrue(np.isnan(summary.loc[1, 'dz']))
        self.assertTrue(np.isnan(summary.loc[1, 'sign_p']))
        with self.assertRaisesRegex(ValueError, 'Unmatched'):
            paired_summary(base, rfid.iloc[::-1])
