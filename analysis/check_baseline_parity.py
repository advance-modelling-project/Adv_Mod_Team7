"""Compare the assignment and modular models, and audit the modular workbook.

Run from the repository root with PYTHONHASHSEED=0:
    python -m analysis.check_baseline_parity --output <new output directory>
"""
import argparse
import os
import random
from collections import Counter
from pathlib import Path
from time import perf_counter

import pandas as pd

from Baseline_Code import Assignment_code_baseline as assignment
from Modularized_Code import agents, config
from Modularized_Code.model import CLSC_Model
from dashboard.build_data import build_run, find_run_files


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def order_fields(order):
    return (order.issuer, order.supplier, order.crate_type.name, order.quantity,
            order.uom, order.creation_step, order.lead_time, order.needs_washed,
            order.product.name if order.product else None)


class Run:
    def __init__(self, model_type, rti_type, seed, **kwargs):
        self.rti_type = rti_type
        random.seed(seed)
        self.model = model_type(**kwargs)
        self.rng = random.getstate()
        self.order_index = 0
        self.orders = {}
        self.deliveries = Counter()
        self.on_time = Counter()
        self.late = Counter()
        self.last_delivery = {}
        self.daily = []
        self.collect()

    def step(self):
        random.setstate(self.rng)
        self.model.step()
        self.rng = random.getstate()
        self.collect()

    def collect(self):
        model = self.model
        day = model.steps
        new_orders = model.all_orders[self.order_index:]
        self.order_index = len(model.all_orders)
        for order in new_orders:
            self.orders[order.order_id] = order
        remaining = {
            order.order_id: order.quantity
            for supplier in [model.pool_agent, *model.producers]
            for order in supplier.order_book
        }
        shipments = []
        for order_id, order in self.orders.items():
            previous = self.deliveries[order_id]
            shipped = order.quantity - remaining.get(order_id, 0)
            if shipped == previous:
                continue
            due = order.creation_step + order.lead_time
            require(day >= due and previous < shipped <= order.quantity,
                    f'Invalid order movement on day {day}: {order_id}')
            multiplier = config.UL_SIZE if order.uom == 'UL' else 1
            quantity = (shipped - previous) * multiplier
            self.deliveries[order_id] = shipped
            (self.on_time if day == due else self.late)[order_id] += quantity
            self.last_delivery[order_id] = day
            shipments.append((order_fields(order), quantity, due))
        self.daily.append((tuple(map(order_fields, new_orders)), tuple(shipments)))

    def snapshot(self):
        model = self.model
        reporters = model.datacollector.model_vars
        state = {key: values[-1] for key, values in reporters.items()
                 if key.startswith(('Stock|', 'Flow|', 'Backorders|'))}
        state['Order generation'] = self.daily[-1][0]
        state['Order fulfillment'] = self.daily[-1][1]
        state['Python RNG'] = self.rng
        return state


def first_difference(expected, actual):
    for key in dict.fromkeys([*expected, *actual]):
        if key not in expected or key not in actual or expected[key] != actual[key]:
            if key == 'Python RNG':
                return 'Python RNG states differ'
            left, right = expected.get(key), actual.get(key)
            if isinstance(left, tuple) and isinstance(right, tuple):
                for index, (a, b) in enumerate(zip(left, right)):
                    if a != b:
                        return f'{key}[{index}]: assignment={a!r}, modular={b!r}'
                return f'{key}: assignment count={len(left)}, modular count={len(right)}'
            return f'{key}: assignment={left!r}, modular={right!r}'
    return None


def rti_pairs(original, modular):
    left = (a for a in original.model.agents if isinstance(a, original.rti_type))
    right = (a for a in modular.model.agents if isinstance(a, modular.rti_type))
    return zip(left, right, strict=True)


def first_rti_difference(original, modular, attributes):
    for a, b in rti_pairs(original, modular):
        require(a.unique_id == b.unique_id, 'RTI creation sequences differ')
        for field in attributes:
            x, y = getattr(a, field), getattr(b, field)
            if field in ('crate_type', 'location', 'product'):
                x, y = (value.name if value is not None else None for value in (x, y))
            if x != y:
                return (f'RTI #{a.unique_id} ({a.crate_type.name}, {a.location.name}) '
                        f'{field}: assignment={x!r}, modular={y!r}')
    return None


def first_reference_detention_difference(original, modular):
    for a, b in rti_pairs(original, modular):
        require(a.unique_id == b.unique_id, 'RTI creation sequences differ')
        expected, actual = a.detention_time, b.reference_detention_time
        if expected != actual:
            return (f'RTI #{a.unique_id} ({a.crate_type.name}, {a.location.name}): '
                    f'assignment={expected}, reference metric={actual}')
    return None


def inventory_membership(model):
    def ids(rtis):
        return tuple(rti.unique_id for rti in rtis)

    def stocks(inventory):
        return tuple(ids(rtis) for rtis in inventory.values())

    def loads(inventory):
        return tuple(tuple(ids(ul.rtis) for ul in uls) for uls in inventory.values())

    pool = model.pool_agent
    rdc = model.rdc_agent
    return {
        'Pooler washed inventory': loads(pool.washed_stock_pool),
        'Pooler unwashed inventory': loads(pool.unwashed_stock_pool),
        'Pooler processing buffer': tuple((ids(ul.rtis), pool.processing_times[ul.id])
                                          for ul in pool.processing_buffer),
        'Producer inventory': tuple(stocks(p.forward_stock_pro) for p in model.producers),
        'Producer inventory on order': tuple(tuple(p.on_order_from_pool.values()) for p in model.producers),
        'RDC reverse inventory': loads(rdc.reverse_stock_rdc),
        'RDC forward buffer': ids(rdc.forward_rtis_received_this_step),
        'Retail inventories': tuple((ids(p.displayed_rtis_rpos), stocks(p.reverse_stock_rpos))
                                    for p in model.r_pos_agents),
    }


def verify_workbook(run, workbook):
    sheets = pd.read_excel(workbook, sheet_name=None)
    require(list(sheets) == ['Stock', 'Flows', 'Backorders', 'Orders', 'Screening',
                             'Fulfillment', 'OrderAudit'], 'Unexpected workbook sheets')
    stock, flows = sheets['Stock'], sheets['Flows']
    screening, daily, audit = (sheets[name].set_index(key) for name, key in
                                [('Screening', 'Step'), ('Fulfillment', 'Step'),
                                 ('OrderAudit', 'Order ID')])
    days = pd.RangeIndex(run.model.steps + 1, name='Step')
    require(screening.index.equals(days) and daily.index.equals(days), 'Missing daily rows')
    mass = stock.groupby('Step').Quantity.sum()
    require(mass.index.equals(days) and mass.eq(mass.iloc[0]).all(), 'Stock mass changed')
    require(stock.groupby(['Step', 'Crate Type']).Quantity.sum().unstack().nunique().eq(1).all(),
            'Stock mass by crate type changed')
    arrived, screened, bypassed, processed, capacity = (
        screening[name + '_uls'] for name in ('arrived', 'screened', 'bypassed', 'processed', 'capacity')
    )
    returned = flows.loc[flows.Origin.eq('RDC') & flows.Destination.eq('POOL')].groupby('Step').Quantity.sum()
    buffer = stock.loc[stock.Warehouse.eq('POOL_BUFFER')].groupby('Step').Quantity.sum()
    require(arrived.mul(config.UL_SIZE).eq(returned).all(), 'Screening arrivals disagree with return flow')
    require(arrived.eq(screened + bypassed).all(), 'Screening arrivals do not balance')
    backlog = screening.get('screened_backlog_uls', 0)
    admitted = screened + backlog
    require(capacity.eq(config.POOL_SCREENING_CAPACITY).all() and admitted.le(capacity).all(),
            'Screening capacity violation')
    require(processed.eq(admitted.shift(config.POOL_PROCESSING_TIME, fill_value=0)).all(),
            'Processing lead time does not reconcile')
    require((admitted - processed).cumsum().mul(config.UL_SIZE).eq(buffer).all(),
            'Screening buffer does not reconcile')
    pd.testing.assert_series_equal(screening.utilization_pct, 100 * admitted / capacity,
                                   check_names=False, check_dtype=False)
    pd.testing.assert_series_equal(screening.bypass_rate_pct, 100 * bypassed / arrived.where(arrived.ne(0)),
                                   check_names=False, check_dtype=False)

    orders = sheets['Orders'].set_index('Order ID')
    require(audit.index.is_unique and orders.index.is_unique and
            set(audit.index) == set(orders.index) == set(run.orders), 'Orders and audit IDs do not reconcile')
    cohorts = {stream: {key: Counter() for key in ('created', 'due', 'on_time', 'late')}
               for stream in ('producer', 'pooler')}
    partial_orders = 0
    for order_id, order in run.orders.items():
        row = audit.loc[order_id]
        units = config.UL_SIZE if order.uom == 'UL' else 1
        stream = 'pooler' if order.uom == 'UL' else 'producer'
        due = order.creation_step + order.lead_time
        original = order.quantity * units
        timely, late = run.on_time[order_id], run.late[order_id]
        outstanding = original - timely - late
        status = ('complete' if not outstanding else
                  'not_yet_due' if due > run.model.steps else 'outstanding_due')
        expected = {'Stream': stream, 'Created Step': order.creation_step, 'Due Step': due,
                    'Original Quantity': order.quantity, 'UoM': order.uom, 'Original RTIs': original,
                    'On Time RTIs': timely, 'Late RTIs': late, 'Outstanding RTIs': outstanding, 'Status': status}
        require(all(row[key] == value for key, value in expected.items()), f'Audit mismatch: {order_id}')
        order_row = orders.loc[order_id]
        require(order_row.Quantity == order.quantity and order_row.UoM == order.uom and
                order_row.Step + order_row['Lead Time'] == due, f'Orders mismatch: {order_id}')
        last = run.last_delivery.get(order_id)
        require(pd.isna(row['Last Delivery Step']) if last is None else row['Last Delivery Step'] == last,
                f'Last delivery mismatch: {order_id}')
        cohorts[stream]['created'][order.creation_step] += original
        cohorts[stream]['due'][due] += original
        cohorts[stream]['on_time'][due] += timely
        partial_orders += bool((timely and late) or ((timely or late) and outstanding))

    for day, (_, shipments) in enumerate(run.daily):
        for fields, amount, due in shipments:
            if day > due:
                cohorts['pooler' if fields[4] == 'UL' else 'producer']['late'][day] += amount
    for stream, counters in cohorts.items():
        expected = {key: pd.Series([counter[day] for day in days], index=days)
                    for key, counter in counters.items()}
        totals = {key: series.cumsum() for key, series in expected.items()}
        delivered = totals['on_time'] + totals['late']
        columns = {**{key + '_rtis': value for key, value in totals.items()},
                   'outstanding_due_rtis': totals['due'] - delivered,
                   'not_yet_due_rtis': totals['created'] - totals['due'],
                   'due_today_rtis': expected['due'],
                   'on_time_due_today_rtis': expected['on_time'],
                   'on_time_fill_rate_pct': (100 * totals['on_time'] / totals['due'].where(totals['due'].ne(0))).round(6),
                   'due_today_fill_rate_pct': (100 * expected['on_time'] / expected['due'].where(expected['due'].ne(0))).round(6)}
        for key, series in columns.items():
            pd.testing.assert_series_equal(daily[f'{stream}_{key}'], series, check_names=False, check_dtype=False)
        selected = flows.Origin.eq('POOL') if stream == 'pooler' else flows.Destination.eq('RDC') & flows.Origin.str.startswith('PRO_')
        observed = flows.loc[selected].groupby('Step').Quantity.sum().reindex(days, fill_value=0)
        require(observed.cumsum().eq(delivered).all(), f'{stream} shipments disagree with Flows')
        warehouses = sheets['Backorders'].Warehouse
        selected = warehouses.str.startswith('POOL_') if stream == 'pooler' else warehouses.str.startswith('PRO_')
        observed = sheets['Backorders'].loc[selected].groupby('Step').Quantity.sum().reindex(days, fill_value=0)
        require(observed.eq(columns['outstanding_due_rtis']).all(), f'{stream} outstanding disagrees with Backorders')
        print(f'{stream}: {int(delivered.iloc[-1]):,} delivered RTIs, '
              f'{int(columns["outstanding_due_rtis"].iloc[-1]):,} outstanding due RTIs', flush=True)
    print(f'Screening passed: {int(arrived.sum()):,} arrived, {int(screened.sum()):,} screened, '
          f'{int(bypassed.sum()):,} bypassed, {int(processed.sum()):,} processed ULs. '
          f'Capacity {config.POOL_SCREENING_CAPACITY} ULs/day.', flush=True)
    print(f'Fulfillment and audit passed: {len(audit):,} orders, '
          f'{partial_orders:,} with mixed timing or an outstanding remainder after delivery.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--days', type=int, choices=(5, 30, 365), default=365)
    args = parser.parse_args()
    require(os.environ.get('PYTHONHASHSEED') == '0', 'Start Python with PYTHONHASHSEED=0')
    parameters = {key: value for key, value in vars(config).items()
                  if key.isupper() and key != 'ALL_CRATE_TYPES'}
    require(all(getattr(assignment, key) == value for key, value in parameters.items()),
            'Assignment and modular simulation parameters differ')
    started = perf_counter()
    folder = args.output / 'run_baseline_parity'
    folder.mkdir(parents=True, exist_ok=False)
    original = Run(assignment.CLSC_Model, assignment.RTI_Agent, 42)
    modular = Run(CLSC_Model, agents.RTI_Agent, 42, results_dir=folder, run_timestamp='parity')
    require([tuple(c.name for c in p.compatible_crates) for p in original.model.producers] ==
            [tuple(c.name for c in p.compatible_crates) for p in modular.model.producers],
            'Producer crate set iteration differs')
    physical_fields = (
        'crate_type', 'location', 'product', 'washed', 'is_filled', 'dirty', 'broken',
        'under_processing', 'goes_to_stock_after_processing', 'transported_this_step',
    )
    checkpoints = {0, 5, 30, 365}
    operational_mismatch = None
    detention_mismatch = None
    elapsed_difference = None
    for day in range(args.days + 1):
        if day:
            if operational_mismatch is None:
                original.step()
            modular.step()
        if operational_mismatch is None:
            operational_mismatch = first_difference(original.snapshot(), modular.snapshot())
            if operational_mismatch is None and (day <= 5 or day in checkpoints):
                operational_mismatch = first_rti_difference(original, modular, physical_fields)
                expected = inventory_membership(original.model)
                actual = inventory_membership(modular.model)
                operational_mismatch = operational_mismatch or next(
                    (key for key in expected if expected[key] != actual[key]), None
                )
            if operational_mismatch:
                print(f'First operational mismatch on day {day}: {operational_mismatch}. '
                      'Continuing modular export only.', flush=True)
        if operational_mismatch is None and detention_mismatch is None:
            detention_mismatch = first_reference_detention_difference(original, modular)
            if detention_mismatch:
                print(f'First reference detention mismatch on day {day}: {detention_mismatch}', flush=True)
        if operational_mismatch is None and elapsed_difference is None and (day <= 5 or day in checkpoints):
            elapsed_difference = first_rti_difference(original, modular, ('detention_time',))
            if elapsed_difference:
                print(f'Elapsed-clock difference on day {day}: {elapsed_difference}', flush=True)
        if day in checkpoints:
            operational = 'passed' if operational_mismatch is None else 'failed'
            detention = 'failed' if detention_mismatch else 'passed' if operational_mismatch is None else 'incomplete'
            print(f'Day {day}: operational/RNG parity {operational}; reference detention parity {detention} '
                  f'({perf_counter() - started:.1f}s elapsed)', flush=True)

    modular.model.export_to_excel()
    workbook = folder / 'sim_log_parity.xlsx'
    verify_workbook(modular, workbook)
    require(find_run_files(args.output) == {'baseline': workbook}, 'ORBIT did not discover the workbook')
    orbit = build_run('baseline', workbook)
    require(orbit['days'] == args.days and orbit['has_screening'] and orbit['has_fulfillment'],
            'ORBIT did not ingest the expected KPI worksheets')
    print(f'ORBIT ingestion passed. Total runtime: {perf_counter() - started:.1f}s', flush=True)
    return int(operational_mismatch is not None or detention_mismatch is not None)


if __name__ == '__main__':
    raise SystemExit(main())
