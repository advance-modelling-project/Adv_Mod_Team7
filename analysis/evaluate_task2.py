"""Paired Task 2 analysis. Run with python -m analysis.evaluate_task2 --input run_task2_f215338."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from analysis.run_task2 import SCENARIOS, design
from analysis.task2_kpis import CORE, require
from task2_inputs.shared_core_kpi import summarize_shared_kpis

KEYS = ['replication', 'seed', 'revision', 'hash_seed']
UNITS = ['RTI-days'] * 3 + ['days', 'RTIs', 'RTIs', 'ratio', 'RTIs', 'cycles/RTI/year', 'ratio']


def paired_summary(baseline, traceability):
    """Two-sided exact sign tests, Holm adjustment and paired percentile intervals."""
    require(baseline.index.is_unique and baseline.index.equals(traceability.index), 'Unmatched run keys')
    require(len(baseline) >= 3, 'At least three validated pairs required')
    rows, differences = [], {}
    n = len(baseline)
    resamples = np.random.default_rng(42).integers(n, size=(50000, n))
    for metric, unit in zip(CORE, UNITS, strict=True):
        base, rfid = baseline[metric], traceability[metric]
        delta = rfid - base
        require(np.isfinite(delta).all(), f'Invalid paired differences for {metric}')
        relative = 100 * delta / base.where(base.ne(0))
        differences[metric] = delta
        differences[metric + '_relative_pct'] = relative
        positive, negative = int(delta.gt(0).sum()), int(delta.lt(0).sum())
        nonzero = positive + negative
        sd = delta.std()
        ci = np.percentile(delta.to_numpy()[resamples].mean(axis=1), [2.5, 97.5])
        rows.append(dict(KPI=metric, unit=unit, pairs=n, mean_delta=delta.mean(),
                         median_delta=delta.median(), sd_delta=sd,
                         iqr_delta=delta.quantile(.75)-delta.quantile(.25),
                         ci95_low=ci[0], ci95_high=ci[1],
                         relative_mean_pct=100*delta.mean()/base.mean() if base.mean() else np.nan,
                         mean_pair_pct=relative.mean(), median_pair_pct=relative.median(),
                         defined_relative_pairs=relative.count(), positive=positive, negative=negative,
                         ties=n-nonzero, dz=delta.mean()/sd if sd else np.nan,
                         sign_effect=(positive-negative)/nonzero if nonzero else np.nan,
                         sign_p=stats.binomtest(positive, nonzero).pvalue if nonzero else np.nan,
                         shapiro_delta_p=stats.shapiro(delta).pvalue if sd else np.nan))
    summary = pd.DataFrame(rows)
    ranked = summary.sign_p.dropna().sort_values()
    summary['holm_p'] = (ranked * (len(CORE)-np.arange(len(ranked)))).cummax().clip(upper=1)
    return pd.DataFrame(differences), summary


def load_runs(root):
    metadata = json.loads((root / 'experiment.json').read_text())
    frames = []
    for scenario in SCENARIOS:
        data = pd.read_csv(root / scenario / 'per_run.csv', dtype={'hash_seed':str})
        require(data.scenario.eq(scenario).all() and data.revision.eq(metadata['revision']).all()
                and data.hash_seed.eq(metadata['hash_seed']).all(), 'Inconsistent run metadata')
        expected = dict(design(int(data.replication.max())))
        require(data.replication.is_unique and data.seed.is_unique and
                data.replication.map(expected).eq(data.seed).all(), 'Invalid or repeated seeds')
        frames.append(data.set_index(KEYS))
    return frames


def charts(base, rfid, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    labels = ['System backorders', 'Washed backorders', 'Producer backorders', 'Backorder days',
              'Total Pooler stock', 'Unwashed stock', 'Unwashed share', 'Producer stock',
              'Circulation intensity', 'Reverse closure']
    fig, axes = plt.subplots(5, 2, figsize=(12, 12), layout='constrained')
    for ax, name, label, unit in zip(axes.flat, CORE, labels, UNITS, strict=True):
        x = (rfid[name] - base[name]).to_numpy()
        ax.axvline(0, color='#566675', lw=1)
        ax.scatter(x, np.arange(len(x)), s=18, c='#176b86', alpha=.85)
        ax.axvline(x.mean(), color='#aa4624', lw=1.6, linestyle='--')
        ax.set_title(label, loc='left', fontsize=11, weight='bold')
        ax.set_xlabel(unit)
        positions = np.unique(np.linspace(0, len(x)-1, min(5, len(x)), dtype=int))
        ax.set_yticks(positions, [base.index[i][0] for i in positions])
        ax.set_ylabel('Replication', fontsize=9)
        ax.spines[['right','top']].set_visible(False)
        ax.ticklabel_format(axis='x', style='plain', useOffset=False)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=unit == 'days'))
        if unit in ('RTI-days', 'RTIs'):
            ax.xaxis.set_major_formatter(lambda value, _: f'{value:,.0f}')
        if np.max(np.abs(x)) >= 1_000_000:
            ax.xaxis.set_major_formatter(lambda value, _: f'{value/1_000_000:g}M')
    fig.suptitle('RFID minus baseline  |  Each dot is a seed pair, dashed line is the mean',
                 fontsize=15, weight='bold')
    fig.savefig(out / 'paired_differences.png', dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), layout='constrained')
    for ax, suffix, title in zip(axes, ['washed_zero_days', 'washed_RTI_days'],
                                 ['Days with zero washed stock', 'Washed backorders (RTI-days)']):
        x = np.arange(4)
        for i, (frame, scenario, color) in enumerate([(base, 'Baseline', '#176b86'), (rfid, 'RFID', '#aa4624')]):
            values = frame[[f'TYPE_{k}_{suffix}' for k in range(1,5)]].mean()
            ax.bar(x + (i-.5)*.36, values, width=.36, label=scenario, color=color)
        ax.set_xticks(x, [f'Type {i}' for i in range(1,5)])
        ax.set_title(title, fontsize=12, weight='bold')
        ax.spines[['right','top']].set_visible(False)
        ax.yaxis.set_major_formatter(lambda value, _: f'{value:,.0f}')
        ax.legend(frameon=False)
    fig.suptitle(f'Pooler shortages by crate type  |  Mean of {len(base)} paired runs', fontsize=14)
    fig.savefig(out / 'washed_shortages.png', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    args = parser.parse_args()
    base, rfid = load_runs(args.input)
    differences, summary = paired_summary(base, rfid)
    out = Path(__file__).parent / 'reports' / 'task2'
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.input / 'experiment.json', out / 'experiment.json')
    for name, frame in zip(SCENARIOS, [base, rfid], strict=True):
        folder = out / name
        folder.mkdir(exist_ok=True)
        frame.to_csv(folder / 'per_run.csv')
        summarize_shared_kpis(frame[CORE]).to_csv(folder / 'summary.csv', index=False)
    differences.to_csv(out / 'paired_differences.csv')
    summary.to_csv(out / 'paired_summary.csv', index=False)
    charts(base, rfid, out)
    print(summary.to_string(index=False))


if __name__ == '__main__':
    main()
