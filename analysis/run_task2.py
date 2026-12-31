"""Run Task 2 using the existing modular model and explicit, resumable pairs."""
import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter

import mesa
import pandas as pd

from Modularized_Code import config
from Modularized_Code.model import CLSC_Model

SCENARIOS = ('baseline', 'traceability')
REPO = Path(__file__).resolve().parents[1]


def design(count):
    # Same seed generation as multiple_runs.py, isolated from the model RNG.
    rng = random.Random(42)
    seeds = [rng.randint(0, 999999) for _ in range(count)]
    if len(set(seeds)) != count:
        raise ValueError('Duplicate replication seeds')
    return list(enumerate(seeds, 1))


def metadata():
    git = ['git', '-c', f'safe.directory={REPO.as_posix()}']
    revision = subprocess.check_output([*git, 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
    if subprocess.check_output([*git, 'status', '--porcelain', '--', 'Modularized_Code',
                                'fulfillment_metrics.py'], cwd=REPO):
        raise ValueError('Simulation sources differ from the recorded revision')
    parameters = {k: v for k, v in vars(config).items() if k.isupper() and k != 'ALL_CRATE_TYPES'}
    return dict(revision=revision, hash_seed=os.environ['PYTHONHASHSEED'], python=platform.python_version(),
                mesa=mesa.__version__, pandas=pd.__version__, parameters=parameters, master_seed=42)


def workbook(root, scenario, replication, seed):
    return root / scenario / f'sim_log_rep{replication:02d}_seed{seed}.xlsx'


def simulate(root, scenario, replication, seed):
    path = workbook(root, scenario, replication, seed)
    receipt = path.with_suffix('.json')
    if receipt.exists():
        if json.loads(receipt.read_text())['sha256'] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError(f'Workbook changed: {path}')
        return
    if path.exists():
        raise ValueError(f'Unverified workbook: {path}')
    start = perf_counter()
    random.seed(seed)
    model = CLSC_Model(scenario=scenario, results_dir=path.parent, run_timestamp=path.stem[8:])
    for _ in range(config.SIMULATION_STEPS):
        model.step()
    model.export_to_excel()
    info = dict(scenario=scenario, replication=replication, seed=seed, seconds=round(perf_counter()-start, 2),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(info, indent=2))
    print(f'Completed {scenario} pair {replication} seed {seed} in {info["seconds"]}s', flush=True)


def run_and_validate(root, scenario, rep, seed, info):
    from analysis.task2_kpis import evaluate_run
    simulate(root, scenario, rep, seed)
    return evaluate_run(root, scenario, rep, seed, info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--pairs', type=int, default=3, choices=range(3, 31))
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    if os.environ.get('PYTHONHASHSEED') != '0':
        parser.error('Start Python with PYTHONHASHSEED=0')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / 'experiment.json'
    info = metadata()
    if manifest.exists() and json.loads(manifest.read_text()) != info:
        raise ValueError('Experiment metadata differs')
    manifest.write_text(json.dumps(info, indent=2))
    for scenario in SCENARIOS:
        (root / scenario).mkdir(exist_ok=True)
    pairs = design(args.pairs)
    if args.pairs > 3:
        pilot = root / 'pilot_validated.json'
        expected = dict(pairs=[list(item) for item in pairs[:3]], revision=info['revision'])
        if not pilot.exists() or json.loads(pilot.read_text()) != expected:
            parser.error('Validate the first three pairs before extending the experiment')
    from analysis.task2_kpis import save_pairs, validate_batch
    if args.validate_only:
        validate_batch(root, pairs, info)
        return
    results, schema = {}, None
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run_and_validate, root, scenario, rep, seed, info): (rep, scenario)
                for rep, seed in pairs for scenario in SCENARIOS}
        for job in as_completed(jobs):
            rep, scenario = jobs[job]
            row, columns = job.result()
            if schema is None:
                schema = columns
            if columns != schema:
                raise ValueError(f'Schema mismatch: {scenario} pair {rep}')
            results.setdefault(rep, {})[scenario] = row
            if len(results[rep]) == 2:
                save_pairs(root, results, info)
                print(f'Validated pair {rep}, seed {row["seed"]}', flush=True)


if __name__ == '__main__':
    main()
