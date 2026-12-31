"""Strict Task 2 validation and the shared core KPI definitions."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Modularized_Code import config
from analysis.run_task2 import SCENARIOS, workbook
from fulfillment_metrics import OrderTracker
from task2_inputs import kpi_summary, shared_core_kpi

CORE = shared_core_kpi.SHARED_CORE_KPIS
POOL = ['POOL_WASHED', 'POOL_UNWASHED', 'POOL_BUFFER']
DAYS = pd.RangeIndex(config.SIMULATION_STEPS + 1, name='Step')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def core_kpis(tables):
    """Use the shared formulas on active steps only. Undefined ratios are NaN."""
    stock, flows, backlog = (tables[k].loc[tables[k].Step.gt(0)] for k in ('Stock', 'Flows', 'Backorders'))
    days = pd.Index(sorted(stock.Step.unique()))
    require(len(days) > 0, 'No operating days')
    daily = stock.groupby(['Step', 'Warehouse']).Quantity.sum().unstack(fill_value=0)
    pool = daily.reindex(columns=POOL, fill_value=0).sum(axis=1)
    unwashed = daily.reindex(columns=['POOL_UNWASHED'], fill_value=0).iloc[:, 0]
    pro = daily.loc[:, daily.columns.str.startswith('PRO_')].sum(axis=1)
    total = daily.sum(axis=1).mean()
    outgoing = flows.loc[flows.Origin.eq('POOL') & flows.Destination.str.startswith('PRO_'), 'Quantity'].sum()
    returned = flows.loc[flows.Origin.eq('RDC') & flows.Destination.eq('POOL'), 'Quantity'].sum()
    loaded = flows.loc[flows.Origin.str.startswith('PRO_') & flows.Destination.eq('RDC'), 'Quantity'].sum()
    values = [
        backlog.Quantity.sum(),
        backlog.loc[backlog.Warehouse.eq('POOL_WASHED'), 'Quantity'].sum(),
        backlog.loc[backlog.Warehouse.str.startswith('PRO_'), 'Quantity'].sum(),
        backlog.groupby('Step').Quantity.sum().gt(0).sum(),
        pool.mean(), unwashed.mean(), (unwashed / pool.replace(0, np.nan)).mean(), pro.mean(),
        loaded / total * 365 / len(days) if total else np.nan,
        returned / outgoing if outgoing else np.nan,
    ]
    return dict(zip(CORE, values, strict=True))


def validate_grid(frame, keys, expected):
    require(list(frame) == [*keys, 'Quantity'], f'Bad schema for {keys}')
    require(not frame.duplicated(keys).any(), f'Duplicate records for {keys}')
    require(frame.Quantity.ge(0).all() and frame.Quantity.mod(1).eq(0).all(), 'Bad quantity')
    actual = pd.MultiIndex.from_frame(frame[keys])
    require(len(actual) == len(expected) and actual.difference(expected).empty,
            f'Missing or unexpected records for {keys}')


def validate(tables):
    require(list(tables) == ['Stock', 'Flows', 'Backorders', 'Orders', 'Screening', 'Fulfillment',
                             'OrderAudit'], 'Unexpected workbook sheets')
    stock, flows, backlog, orders, screening, fulfillment, audit = tables.values()
    producers = [p['id'] for p in config.PRODUCERS]
    types = config.CRATE_TYPE_NAMES
    for frame, warehouses in [(stock, POOL + ['RDC_REVERSE', 'RPOS_DISPLAY', 'RPOS_REVERSE'] + producers),
                              (backlog, POOL[:2] + producers)]:
        keys = ['Step', 'Warehouse', 'Crate Type']
        validate_grid(frame, keys, pd.MultiIndex.from_product([DAYS, warehouses, types]))
    routes = [('RDC', 'POOL'), ('RDC', 'RPOS'), ('RPOS', 'RDC')]
    routes += [('POOL', p) for p in producers] + [(p, 'RDC') for p in producers]
    validate_grid(flows, ['Step', 'Origin', 'Destination', 'Crate Type'],
                  pd.MultiIndex.from_tuples([(d, a, b, ct) for d in DAYS for a, b in routes for ct in types]))
    mass = stock.groupby(['Step', 'Crate Type']).Quantity.sum().unstack()
    require(mass.eq(mass.iloc[0]).all().all() and mass.sum(axis=1).eq(322800).all(), 'RTI conservation')
    require(flows.loc[flows.Origin.isin(['POOL', 'RPOS', 'RDC']) & flows.Destination.ne('RPOS')]
            .Quantity.mod(config.UL_SIZE).eq(0).all(), 'Incomplete unit load')
    for frame in (screening, fulfillment):
        require(frame.Step.is_unique and frame.Step.tolist() == list(DAYS), 'Missing daily KPI records')
    sc, fu = screening.set_index('Step'), fulfillment.set_index('Step')
    require(set(fu) == {f'{stream}_{metric}' for stream in OrderTracker.STREAMS
                        for metric in OrderTracker.STAT_NAMES}, 'Fulfillment schema')
    counts = sc[['arrived_uls', 'screened_uls', 'screened_backlog_uls', 'processed_uls', 'bypassed_uls']]
    admitted = sc.screened_uls + sc.screened_backlog_uls
    require(counts.ge(0).all().all() and counts.mod(1).eq(0).all().all() and
            sc.capacity_uls.eq(20).all() and admitted.le(20).all(), 'Screening capacity')
    require(sc.arrived_uls.eq(sc.screened_uls + sc.bypassed_uls).all(), 'Arrival balance')
    arrivals = flows.loc[flows.Destination.eq('POOL')].groupby('Step').Quantity.sum()
    buffer = stock.loc[stock.Warehouse.eq('POOL_BUFFER')].groupby('Step').Quantity.sum()
    require(arrivals.eq(sc.arrived_uls * 200).all() and sc.processed_uls.eq(admitted.shift(1, fill_value=0)).all()
            and buffer.eq((admitted - sc.processed_uls).cumsum() * 200).all(), 'Processing balance')
    require(sc.utilization_pct.eq(admitted * 5).all(), 'Screening utilization')
    np.testing.assert_allclose(sc.bypass_rate_pct, 100 * sc.bypassed_uls / sc.arrived_uls, equal_nan=True)
    require(orders.Step.between(1, DAYS[-1]).all() and orders.UoM.isin(['UL', 'RTI']).all()
            and orders.Quantity.gt(0).all() and orders.Quantity.mod(1).eq(0).all(), 'Invalid orders')
    require(orders['Order ID'].notna().all() and orders['Order ID'].is_unique
            and audit['Order ID'].is_unique, 'Duplicate or missing order IDs')
    orders = orders.set_index('Order ID')
    audit = audit.set_index('Order ID')
    require(set(orders.index) == set(audit.index), 'Missing order or audit record')
    audit = audit.reindex(orders.index)
    for field in ('Issuer', 'Supplier', 'UoM', 'Crate Type'):
        require(orders[field].eq(audit[field]).all(), f'Order {field} mismatch')
    require(audit['Created Step'].eq(orders.Step).all() and
            audit['Due Step'].eq(orders.Step + orders['Lead Time']).all() and
            audit['Original Quantity'].eq(orders.Quantity).all() and
            audit['Original RTIs'].eq(shared_core_kpi._orders_to_rti(orders)).all(), 'Order quantity or date')
    amounts = audit[['On Time RTIs', 'Late RTIs', 'Outstanding RTIs']]
    require(amounts.ge(0).all().all() and amounts.sum(axis=1).eq(audit['Original RTIs']).all(), 'Audit balance')
    require(amounts.loc[orders.UoM.eq('UL')].mod(200).eq(0).all().all(), 'UL conversion')
    require(audit.Stream.eq(orders.UoM.map({'UL': 'pooler', 'RTI': 'producer'})).all(), 'Wrong stream')
    future = audit['Due Step'].gt(DAYS[-1])
    require(amounts.loc[future, ['On Time RTIs', 'Late RTIs']].eq(0).all().all(), 'Early shipment')
    require(audit.loc[audit['Late RTIs'].gt(0), 'Last Delivery Step'].gt(
            audit.loc[audit['Late RTIs'].gt(0), 'Due Step']).all(), 'Late delivery date')
    for stream in OrderTracker.STREAMS:
        subset = audit.loc[audit.Stream.eq(stream)]
        cohort = subset.groupby('Due Step')[['Original RTIs', 'On Time RTIs']].sum().reindex(DAYS, fill_value=0)
        created = subset.groupby('Created Step')['Original RTIs'].sum().reindex(DAYS, fill_value=0).cumsum()
        due = cohort['Original RTIs'].cumsum()
        timely = cohort['On Time RTIs'].cumsum()
        shipping = flows.Origin.eq('POOL') if stream == 'pooler' else flows.Origin.str.startswith('PRO_')
        delivered = flows.loc[shipping].groupby('Step').Quantity.sum().cumsum()
        overdue = backlog.loc[backlog.Warehouse.str.startswith('POOL_' if stream == 'pooler' else 'PRO_')]
        outstanding = overdue.groupby('Step').Quantity.sum()
        expected = dict(created_rtis=created, due_rtis=due, on_time_rtis=timely, late_rtis=delivered-timely,
                        outstanding_due_rtis=outstanding, not_yet_due_rtis=created-due,
                        due_today_rtis=cohort['Original RTIs'], on_time_due_today_rtis=cohort['On Time RTIs'],
                        on_time_fill_rate_pct=(100*timely/due).round(6),
                        due_today_fill_rate_pct=(100*cohort['On Time RTIs']/cohort['Original RTIs']).round(6))
        for key, series in expected.items():
            np.testing.assert_allclose(fu[f'{stream}_{key}'], series, equal_nan=True, err_msg=key)
        require(due.eq(delivered + outstanding).all() and
                (delivered-timely).iloc[-1] == subset['Late RTIs'].sum(), 'Shipment reconciliation')
    values = core_kpis(tables)
    require(np.isfinite(list(values.values())).all(), 'Undefined core KPI in full run')
    return values


def diagnostics(tables):
    sc = tables['Screening'].iloc[1:]
    fu = tables['Fulfillment'].iloc[-1]
    admitted = sc.screened_uls + sc.screened_backlog_uls
    data = dict(orders=len(tables['Orders']), screening_utilization_pct=100*admitted.sum()/sc.capacity_uls.sum(),
                full_capacity_days=admitted.eq(20).sum(), backlog_admissions_UL=sc.screened_backlog_uls.sum(),
                bypass_pct=100*sc.bypassed_uls.sum()/sc.arrived_uls.sum() if sc.arrived_uls.sum() else np.nan,
                pooler_fill_pct=fu.pooler_on_time_fill_rate_pct, producer_fill_pct=fu.producer_on_time_fill_rate_pct,
                pooler_late_RTI=fu.pooler_late_rtis, pooler_overdue_RTI=fu.pooler_outstanding_due_rtis,
                producer_due_RTI=fu.producer_due_rtis, pooler_due_RTI=fu.pooler_due_rtis)
    for ct in config.CRATE_TYPE_NAMES:
        stock = tables['Stock']
        bo = tables['Backorders']
        data[f'{ct}_washed_zero_days'] = stock.loc[stock.Step.gt(0) & stock.Warehouse.eq('POOL_WASHED')
                                                   & stock['Crate Type'].eq(ct)].Quantity.eq(0).sum()
        data[f'{ct}_washed_RTI_days'] = bo.loc[bo.Step.gt(0) & bo.Warehouse.eq('POOL_WASHED')
                                               & bo['Crate Type'].eq(ct)].Quantity.sum()
    return data


def evaluate_run(root, scenario, rep, seed, info):
    path = workbook(root, scenario, rep, seed)
    receipt = json.loads(path.with_suffix('.json').read_text())
    require((receipt['scenario'], receipt['replication'], receipt['seed']) == (scenario, rep, seed)
            and receipt['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest(), 'Run metadata mismatch')
    tables = pd.read_excel(path, sheet_name=None)
    columns = {name: list(frame) for name, frame in tables.items()}
    values = validate(tables)
    if rep == 1:
        for reference in (shared_core_kpi.extract_shared_core_kpis, kpi_summary.extract_single_run_kpis):
            expected = reference(str(path))
            np.testing.assert_allclose(list(values.values()), [expected[k] for k in CORE])
    row = dict(**receipt, revision=info['revision'], hash_seed=info['hash_seed'],
               workbook=path.relative_to(root).as_posix(), **values, **diagnostics(tables))
    return row, columns


def save_pairs(root, results, info):
    """Persist only matched, validated pairs, even if a later job fails."""
    reps = sorted(rep for rep, cases in results.items() if set(cases) == set(SCENARIOS))
    for scenario in SCENARIOS:
        target = root / scenario / 'per_run.csv'
        pd.DataFrame([results[rep][scenario] for rep in reps]).to_csv(target.with_suffix('.tmp'), index=False)
        target.with_suffix('.tmp').replace(target)
    if reps == [1, 2, 3]:
        pairs = [(rep, results[rep]['baseline']['seed']) for rep in reps]
        (root / 'pilot_validated.json').write_text(json.dumps(dict(pairs=pairs, revision=info['revision'])))


def validate_batch(root, pairs, info):
    results, schema = {}, None
    for rep, seed in pairs:
        results[rep] = {}
        for scenario in SCENARIOS:
            row, columns = evaluate_run(root, scenario, rep, seed, info)
            if schema is None:
                schema = columns
            require(schema == columns, f'Schema mismatch: {scenario} pair {rep}')
            results[rep][scenario] = row
        save_pairs(root, results, info)
        print(f'Validated pair {rep}, seed {seed}', flush=True)
