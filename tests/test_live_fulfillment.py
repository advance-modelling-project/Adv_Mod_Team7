"""Exercise order accounting through the modular agents and workbook export."""
import tempfile
import unittest
from copy import copy
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from Modularized_Code import agents
from Modularized_Code.config import CrateType, OrderLine
from Modularized_Code.model import CLSC_Model
from fulfillment_metrics import OrderTracker


class LiveFulfillmentTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.multiple(
            agents, INIT_POOL_WASHED_UL=1, INIT_POOL_UNWASHED_UL=1,
            INIT_PRO_UL=0, INIT_RDC_UL=0, INIT_RPOS_RTI=0,
            PRO_REORDER_POINT=-1000, RDC_DAILY_DEMAND_MEAN=0, RDC_DAILY_DEMAND_STD=0,
        ))
        self.model = CLSC_Model(results_dir=directory, run_timestamp='fulfillment')
        self.workbook = Path(directory) / 'sim_log_fulfillment.xlsx'

    def test_partial_shipments_reconcile_with_daily_flows_and_audit(self):
        model = self.model
        producer = model.producers[0]
        pool = model.pool_agent
        crate = CrateType.TYPE_1
        ul_order = OrderLine(producer.producer_id, pool.pool_id, 'ul', crate, 2, 'UL', 1, 0,
                             needs_washed=True)
        rti_order = OrderLine(model.rdc_agent.rdc_id, producer.producer_id, 'rti',
                              crate, 250, 'RTI', 2, 0, product=producer.product)
        for supplier, order in [(pool, ul_order), (producer, rti_order)]:
            supplier.receive_orders(order)
            model.all_orders.append(copy(order))

        model.step()
        self.assertEqual(ul_order.quantity, 1)
        pool.screen_uls([pool.unwashed_stock_pool[crate].pop()], model.steps)
        model.step()
        self.assertEqual(rti_order.quantity, 50)
        model.step()
        self.assertEqual(pool.order_book, [])
        self.assertEqual(producer.order_book, [])
        model.export_to_excel()

        sheets = pd.read_excel(self.workbook, sheet_name=None)
        self.assertEqual(list(sheets), [
            'Stock', 'Flows', 'Backorders', 'Orders', 'Screening', 'Fulfillment', 'OrderAudit',
        ])
        daily = sheets['Fulfillment']
        self.assertEqual(list(daily), ['Step'] + [
            f'{stream}_{metric}' for stream in ('producer', 'pooler')
            for metric in OrderTracker.STAT_NAMES
        ])
        self.assertEqual(daily['Step'].tolist(), [0, 1, 2, 3])
        self.assertEqual(daily['pooler_on_time_rtis'].tolist(), [0, 200, 200, 200])
        self.assertEqual(daily['pooler_late_rtis'].tolist(), [0, 0, 200, 200])
        self.assertEqual(daily['pooler_outstanding_due_rtis'].tolist(), [0, 200, 0, 0])
        self.assertEqual(daily['producer_on_time_rtis'].tolist(), [0, 0, 200, 200])
        self.assertEqual(daily['producer_late_rtis'].tolist(), [0, 0, 0, 50])
        self.assertEqual(daily['producer_outstanding_due_rtis'].tolist(), [0, 0, 50, 0])
        self.assertEqual(daily['producer_not_yet_due_rtis'].tolist(), [0, 250, 0, 0])
        self.assertTrue(pd.isna(daily.loc[0, 'producer_on_time_fill_rate_pct']))
        self.assertEqual(daily.loc[3, 'producer_on_time_fill_rate_pct'], 80)
        self.assertEqual(daily.loc[3, 'pooler_on_time_fill_rate_pct'], 50)

        flows = sheets['Flows']
        for stream, origin, destination in [
            ('pooler', 'POOL', producer.producer_id),
            ('producer', producer.producer_id, 'RDC'),
        ]:
            due = daily[f'{stream}_due_rtis']
            delivered = daily[f'{stream}_on_time_rtis'] + daily[f'{stream}_late_rtis']
            self.assertListEqual(
                due.tolist(), (delivered + daily[f'{stream}_outstanding_due_rtis']).tolist()
            )
            self.assertListEqual(
                daily[f'{stream}_created_rtis'].tolist(),
                (due + daily[f'{stream}_not_yet_due_rtis']).tolist(),
            )
            shipments = flows.loc[
                flows['Origin'].eq(origin) & flows['Destination'].eq(destination)
            ].groupby('Step')['Quantity'].sum().reindex(daily['Step'], fill_value=0)
            self.assertListEqual(delivered.tolist(), shipments.cumsum().tolist())

        audit = sheets['OrderAudit'].set_index('Order ID')
        orders = sheets['Orders'].set_index('Order ID')
        self.assertEqual(list(audit), [
            'Stream', 'Issuer', 'Supplier', 'Crate Type', 'Created Step', 'Due Step',
            'Original Quantity', 'UoM', 'Original RTIs', 'On Time RTIs', 'Late RTIs',
            'Outstanding RTIs', 'Last Delivery Step', 'Status',
        ])
        self.assertEqual(orders['Quantity'].to_dict(), {'ul': 2, 'rti': 250})
        self.assertEqual(audit['Original Quantity'].to_dict(), orders['Quantity'].to_dict())
        self.assertEqual(audit['Original RTIs'].to_dict(), {'ul': 400, 'rti': 250})
        self.assertEqual(audit['Created Step'].to_dict(), {'ul': 0, 'rti': 0})
        self.assertEqual(audit['Due Step'].to_dict(), {'ul': 1, 'rti': 2})
        self.assertEqual(audit['Last Delivery Step'].to_dict(), {'ul': 2, 'rti': 3})
        self.assertEqual(audit['Status'].to_dict(), {'ul': 'complete', 'rti': 'complete'})
        self.assertTrue(audit['Original RTIs'].eq(
            audit['On Time RTIs'] + audit['Late RTIs'] + audit['Outstanding RTIs']
        ).all())

    def test_no_orders_still_exports_daily_fulfillment(self):
        self.model.export_to_excel()
        sheets = pd.read_excel(self.workbook, sheet_name=None)
        self.assertEqual(sheets['Fulfillment']['Step'].tolist(), [0])
        self.assertEqual(sheets['Fulfillment']['pooler_created_rtis'].tolist(), [0])
        self.assertNotIn('OrderAudit', sheets)


if __name__ == '__main__':
    unittest.main()

