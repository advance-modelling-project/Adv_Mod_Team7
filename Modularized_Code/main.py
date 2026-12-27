import argparse
import os
import random
from datetime import datetime

# Import constants and the model
from Modularized_Code.config import SIMULATION_STEPS
from Modularized_Code.model import CLSC_Model

if __name__ == "__main__":
    print("\nSimulation starting...\n")

    parser = argparse.ArgumentParser(description="Run the Team 7 closed-loop supply chain.")
    parser.add_argument("--scenario", choices=("baseline", "traceability"), default="baseline")
    parser.add_argument("--seed", type=int, help="Python random seed for simulation decisions")
    args = parser.parse_args()
    if args.seed is not None:
        random.seed(args.seed)
    print(f"Scenario: {args.scenario}, seed: {args.seed}")

    current_timestamp = datetime.now().strftime("%Y.%m.%d_%H.%M")
    run_folder = f"run_{args.scenario}_{current_timestamp}"
    os.makedirs(run_folder, exist_ok=True)

    model = CLSC_Model(results_dir=run_folder, run_timestamp=current_timestamp, scenario=args.scenario)

    for i in range(SIMULATION_STEPS):
        model.step()

        progress_pct = ((i + 1) / SIMULATION_STEPS) * 100
        bar_length = 70
        filled = int(bar_length * (i + 1) / SIMULATION_STEPS)
        bar = '█' * filled + '░' * (bar_length - filled)
        print(f"\r[{bar}] {progress_pct:.1f}% | Step (Day) {i + 1:3d}/{SIMULATION_STEPS}", end='', flush=True)

    print("\n\nSimulation completed.")
    model.export_to_excel()
