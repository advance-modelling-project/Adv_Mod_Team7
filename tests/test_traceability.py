"""Live modular RFID decisions and the shared screening accounting contract."""
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from Modularized_Code import agents, config, traceability
from Modularized_Code.config import CrateType, OrderLine, UnitLoad
from Modularized_Code.model import CLSC_Model


T1, T2, T3, T4 = CrateType


class TraceabilityTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(
            agents, INIT_POOL_WASHED_UL=0, INIT_POOL_UNWASHED_UL=0,
            INIT_PRO_UL=0, INIT_RDC_UL=0, INIT_RPOS_RTI=0,
            RDC_DAILY_DEMAND_MEAN=0, RDC_DAILY_DEMAND_STD=0, PRO_REORDER_POINT=-1000,
        ))
        self.model = CLSC_Model(scenario='traceability')
        self.pool = self.model.pool_agent
        self.model.steps = 10

    def load(self, crate=T1, age=0, dirty_tags=0, washed=False, size=4):
        rtis = [agents.RTI_Agent(self.model, crate, washed=washed,
                                product=self.model.products[3] if i < dirty_tags else None)
                for i in range(size)]
        for rti in rtis:
            rti.detention_time = age
        return UnitLoad(crate_type=crate, rtis=rtis)

    def order(self, crate, quantity, washed=True, due=11):
        return OrderLine('PRO_1', self.pool.pool_id, str(len(self.pool.order_book)),
                         crate, quantity, 'UL', 1, due - 1, needs_washed=washed)

    def test_strict_order_excludes_unwashed_and_uses_oldest_washed(self):
        clean = self.load(age=99)
        new, old = self.load(washed=True), self.load(age=4, washed=True)
        self.pool.unwashed_stock_pool[T1].append(clean)
        self.pool.washed_stock_pool[T1].extend([new, old])
        self.assertEqual(self.pool.extract_uls(T1, True, 3), [old, new])
        self.assertEqual(self.pool.unwashed_stock_pool[T1], [clean])

    def test_flexible_prefers_no_dirty_tag_then_dirty_then_washed(self):
        new, old = self.load(), self.load(age=3)
        dirty, washed = self.load(age=8, dirty_tags=1), self.load(age=10, washed=True)
        old.rtis[0].dirty = old.rtis[0].broken = True
        self.pool.unwashed_stock_pool[T1].extend([dirty, new, old])
        self.pool.washed_stock_pool[T1].append(washed)
        self.assertEqual(self.pool.extract_uls(T1, False, 4), [old, new, dirty, washed])
        self.assertFalse(self.pool.unwashed_stock_pool[T1] or self.pool.washed_stock_pool[T1])

    def test_history_survives_return_and_clears_after_recovery_or_reissue(self):
        screened, bypassed = self.load(dirty_tags=3), self.load(dirty_tags=1)
        self.enterContext(patch.object(config, 'POOL_SCREENING_CAPACITY', 1))
        self.pool.receive_uls([bypassed, screened])
        self.assertEqual(traceability.dirty_history_count(bypassed), 1)
        self.assertEqual(self.pool.processing_buffer, [screened])
        self.pool.process_uls()
        self.assertEqual(self.pool.processing_buffer, [screened])
        self.model.steps += 1
        self.pool.process_uls()
        self.assertEqual(traceability.dirty_history_count(screened), 0)
        self.assertTrue(all(r.washed for r in screened.rtis))
        self.model.producers[0].receive_uls(self.pool.extract_uls(T1, False, 1))
        self.assertEqual(traceability.dirty_history_count(bypassed), 0)

    def test_producer_uses_node_detention_and_preserves_tie_order(self):
        producer = self.model.producers[0]
        new, old, tied = [self.load(age=age).rtis[0] for age in (1, 5, 5)]
        producer.forward_stock_pro[T1].extend([new, old, tied])
        self.assertEqual(producer.extract_rtis(2, T1), [old, tied])
        self.assertEqual(producer.forward_stock_pro[T1], [new])

    def test_retail_and_rdc_ship_oldest_and_preserve_full_batches(self):
        retail = self.model.r_pos_agents[0]
        new, old = self.load(size=1), self.load(age=5, size=config.UL_SIZE)
        retail.reverse_stock_rpos[T1].extend(new.rtis + old.rtis)
        retail.extract_rtis()
        self.assertEqual(retail.reverse_stock_rpos[T1], new.rtis)
        self.model.steps += 1
        rdc = self.model.rdc_agent
        self.assertEqual(rdc.reverse_stock_rdc[T1][0].rtis, old.rtis)
        older = self.load(age=3, size=config.UL_SIZE)
        rdc.reverse_stock_rdc[T1].append(older)
        newest = self.load(T2, size=config.UL_SIZE)
        rdc.reverse_stock_rdc[T2].append(newest)
        with patch.object(agents, 'TRUCK_CAPACITY', 2):
            rdc.extract_uls()
        self.assertEqual(rdc.reverse_stock_rdc[T2], [newest])
        self.assertIn(older, self.pool.processing_buffer)
        self.assertEqual(sum(map(len, rdc.reverse_stock_rdc.values())), 1)

    def test_deficits_exclude_flexible_and_future_orders_and_net_available_supply(self):
        orders = [self.order(T1, 8), self.order(T1, 9, False), self.order(T1, 12, due=12),
                  self.order(T2, 3, due=9)]
        self.pool.washed_stock_pool[T1].append(self.load(washed=True))
        deficits = traceability.washed_deficits(orders, self.pool.washed_stock_pool, [self.load()], 11)
        self.assertEqual(deficits, {T1: 6, T2: 3, T3: 0, T4: 0})

    def test_shortages_share_capacity_and_outrank_history(self):
        loads = [self.load(ct) for ct in (T3, T4) for _ in range(4)]
        loads.append(self.load(T1, age=9, dirty_tags=4))
        selected = traceability.select_shortage_aware_uls(loads, {T3: 4, T4: 4}, 4)
        self.assertEqual([ul.crate_type for ul in selected], [T4, T3, T4, T3])
        self.assertEqual(len(loads), 9)

    def test_no_deficit_ranks_dirty_signal_then_mean_detention(self):
        older = self.load(T3, age=8, dirty_tags=1)
        younger = self.load(T3, age=2, dirty_tags=1)
        clean = self.load(T4, age=9)
        self.assertEqual(traceability.select_shortage_aware_uls(
            [clean, younger, older, older], {}, 3), [older, younger, clean])

    def test_capacity_is_shared_across_batches_backlog_and_empty_calls(self):
        backlog = self.load(T1, dirty_tags=4)
        self.pool.unwashed_stock_pool[T1].append(backlog)
        arrivals = [self.load(T2) for _ in range(24)]
        self.pool.receive_uls(arrivals[:7])
        self.pool.receive_uls(arrivals[7:])
        self.pool.screen_uls([], self.model.steps)
        log = self.model.daily_log['screening']
        self.assertEqual((log['arrived_uls'], log['screened_uls'], log['screened_backlog_uls'],
                          log['bypassed_uls']), (24, 19, 1, 5))
        self.assertEqual(len(self.pool.processing_buffer), 20)
        self.assertEqual(len(self.pool.processing_times), 20)
        self.assertEqual(len(self.pool.unwashed_stock_pool[T2]), 5)
        self.assertFalse(self.pool.unwashed_stock_pool[T1])

    def test_backlog_only_and_repeated_scan(self):
        self.enterContext(patch.object(config, 'POOL_SCREENING_CAPACITY', 1))
        ul = self.load()
        self.pool.receive_uls([ul, ul])
        state = random.getstate()
        self.pool.receive_uls([ul])
        self.assertEqual(random.getstate(), state)
        self.assertEqual(self.model.daily_log['screening']['arrived_uls'], 1)
        self.assertEqual(self.pool.processing_buffer, [ul])
        self.pool.unwashed_stock_pool[T1].append(self.load())
        self.model.steps += 1
        self.model.reset_daily_log()
        self.pool.step()
        log = self.model.daily_log['screening']
        self.assertEqual((log['processed_uls'], log['screened_backlog_uls'], log['arrived_uls']), (1, 1, 0))

    def test_workbook_schema_and_backlog_utilization(self):
        with tempfile.TemporaryDirectory() as directory:
            schemas = []
            for scenario in ('baseline', 'traceability'):
                model = CLSC_Model(scenario=scenario, results_dir=directory, run_timestamp=scenario)
                ul = UnitLoad(crate_type=T1, rtis=[agents.RTI_Agent(model, T1, washed=False)])
                model.pool_agent.unwashed_stock_pool[T1].append(ul)
                model.step()
                model.export_to_excel()
                sheets = pd.read_excel(Path(directory) / f'sim_log_{scenario}.xlsx', sheet_name=None)
                schemas.append({name: list(frame) for name, frame in sheets.items()})
                row = sheets['Screening'].iloc[-1]
                self.assertEqual(row.screened_backlog_uls, int(scenario == 'traceability'))
                self.assertEqual(row.utilization_pct, 5 if scenario == 'traceability' else 0)
                self.assertTrue(pd.isna(row.bypass_rate_pct))
            self.assertEqual(*schemas)

    def test_live_screening_uses_open_strict_order_before_history(self):
        self.enterContext(patch.object(config, 'POOL_SCREENING_CAPACITY', 1))
        self.pool.receive_orders(self.order(T4, 1))
        dirty_backlog = self.load(T1, age=8, dirty_tags=4)
        self.pool.unwashed_stock_pool[T1].append(dirty_backlog)
        clean_arrival = self.load(T4, size=config.UL_SIZE)
        self.pool.receive_uls([clean_arrival])
        self.assertEqual(self.pool.processing_buffer, [clean_arrival])
        self.assertEqual(self.pool.unwashed_stock_pool[T1], [dirty_backlog])
        self.assertEqual(self.pool.extract_uls(T4, True, 1), [])
        self.model.steps += 1
        self.model.reset_daily_log()
        self.pool.process_uls()
        self.assertEqual(self.pool.extract_uls(T4, True, 1), [clean_arrival])

    def test_seeded_runs_match_except_generated_ids(self):
        self.enterContext(patch.multiple(agents, INIT_POOL_WASHED_UL=1, INIT_POOL_UNWASHED_UL=2,
                                         INIT_PRO_UL=1, INIT_RDC_UL=1, TRUCK_CAPACITY=2,
                                         RDC_DAILY_DEMAND_MEAN=600, PRO_REORDER_POINT=100))
        self.addCleanup(random.setstate, random.getstate())
        for scenario in ('baseline', 'traceability'):
            snapshots = []
            for _ in range(2):
                random.seed(42)
                model = CLSC_Model(scenario=scenario)
                for _ in range(5):
                    model.step()
                snapshots.append((model.datacollector.get_model_vars_dataframe(), random.getstate()))
            pd.testing.assert_frame_equal(snapshots[0][0], snapshots[1][0])
            self.assertEqual(snapshots[0][1], snapshots[1][1])

    def test_invalid_scenario_is_rejected(self):
        with self.assertRaises(ValueError):
            CLSC_Model(scenario='typo')
