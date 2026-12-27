# Closed-Loop Supply Chain (CLSC) Simulation

This project is an agent-based simulation model built with [Mesa](https://mesa.readthedocs.io/), designed to simulate and analyze the operations of a closed-loop supply chain involving Returnable Transport Items (RTIs).

## Project Structure

The project has been refactored into a modular structure for better maintainability, scalability, and ease of parameter tuning.

* **`Modularized_Code/config.py`**
  Contains all the global parameters, enums (`CrateType`, `LocationType`), and core data structures (`Product`, `OrderLine`, `UnitLoad`). This is the central file to modify when performing parameter sweeps or scenario testing, keeping the configuration completely isolated from the simulation logic.

* **`Modularized_Code/agents.py`**
  Defines the behavior and logic of all the network nodes (agents) in the supply chain. It includes `RTI_Agent` (the containers), `Pooler_Agent` (washing and pooling facility), `Producer_Agent` (manufacturers), `RDC_Agent` (distribution centers), and `RPOS_Agent` (retail point of sales). 

* **`Modularized_Code/model.py`**
  Houses the `CLSC_Model` class which orchestrates the simulation environment. It handles reading the configuration, initializing all agents, defining the `DataCollector` metrics (Stock, Flow, Backorders), and managing the daily step logic and Excel output exportation.

* **`Modularized_Code/main.py`**
  The entry point of the application. It initializes the model, runs the time-step loop, displays a progress bar in the console, and triggers the final data export upon completion.

* **`Baseline_Code/Assignment_code_baseline.py`**
  This file is the original monolithic Python script provided by the professor. While it served as our starting baseline before we divided the code into the four modules above, it is kept in the repository solely for reference and historical comparison. We will not directly execute or use this file in our current modular workflow.

### Prerequisites

This project requires **Python 3.12**. You can manage the virtual environment and dependencies using either Conda or standard Python tools.

**Option 1: Using Conda (Recommended)**
Create and activate the environment directly from the provided configuration file:

```bash
# Create the environment from the yml file
conda env create -f environment.yml

# Activate the environment
conda activate clsc_sim_env
```

**Option 2: Using pip**
If you prefer pip, ensure you have Python 3.12 installed, create a virtual environment, and install the dependencies:

```bash
# Create a virtual environment
python -m venv venv

# Activate it (Windows)
.\venv\Scripts\activate
# Or on macOS/Linux: source venv/bin/activate

# Install required dependencies
pip install -r requirements.txt
```

## How to Run

Run the baseline simulation from the repository root.

```bash
python -m Modularized_Code.main
```

For a reproducible baseline and RFID pilot, see the [Task 1 traceability rules and results](analysis/reports/task1_traceability.md). The scenario options are `baseline` and `traceability`.

## Outputs
Upon completion, the simulation will automatically create a new timestamped directory (e.g., run_YYYY.MM.DD_HH.MM/). Inside this folder, you will find an Excel file (.xlsx) containing multiple sheets:

- **Stock**: Inventory levels across different nodes.

- **Flows**: Movements of RTIs between nodes.

- **Backorders**: Unfulfilled orders over time.

- **Orders**: A complete log of all generated order lines.
- **Screening**: Daily arrivals, screening, bypasses, processing, and capacity KPIs.
- **Fulfillment**: Daily order-fulfillment KPIs for producers and the Pooler.
- **OrderAudit**: Order-level reconciliation when the run contains orders.
