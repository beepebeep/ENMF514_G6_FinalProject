# Plant Expansion Capital Allocation Optimizer

ENMF 514 (Integrated Manufacturing Systems) term project, Group 6.

Decides how many expansion units to buy in each department so that plant
throughput, which is limited by the slowest department, is maximized within a
capital budget.

## Model

Integer linear program solved with CBC (via PuLP):

- `x_i` (integer, >= 0): expansion units bought in department `i`
- `z` (integer, >= 0): plant throughput, units/day
- Maximize `z`
- Subject to:
  - `z <= base_i + gain_i * x_i` for every department (bottleneck)
  - `sum(cost_i * x_i) <= capital` (budget)

A second solve fixes `z` at its optimum and minimizes spend, so money is not
spent on units that do not raise throughput.

## Files

| File | Purpose |
|------|---------|
| `Department_Optimization_Core.py` | Solver (`optimize_expansion`), equal-split baseline (`baseline_equal_split`), input validation, and a terminal `main()`. |
| `Department_Optimization_App.py` | Streamlit interface. It imports the solver from the Core file and does not redefine the model. |
| `data/departments_sample.csv` | Sample input (the default case study data). Same format the app accepts for upload. |
| `tests/test_model.py` | Automated checks: hand-verified case, brute-force cross-check, baseline, scenario variations, invalid inputs. |
| `requirements.txt` | Pinned Python dependencies (used locally and by Streamlit Community Cloud). |

Both Python files must stay in the same folder so the app can import the solver.

## Setup

Tested with Python 3.11.9 on Windows 11.

```
python -m pip install -r requirements.txt
```

Pinned versions: streamlit 1.67.0, PuLP 3.3.2 (bundles the CBC solver), pandas 2.3.3, openpyxl 3.1.2.
The app's "Software versions and solver settings" panel shows the versions in use.
Solver settings: CBC branch-and-cut with default settings and no time limit.

## Run

Streamlit app (opens at http://localhost:8501):

```
python -m streamlit run Department_Optimization_App.py
```

Standalone solver (terminal prompts):

```
python Department_Optimization_Core.py
```

Tests:

```
python -m pip install pytest
python -m pytest tests -v
```

## How to use the app

1. Enter the **total investment capital ($)**.
2. Edit the **department table**: one row per department with base flow (units/day),
   the expansion unit (label only), cost per unit ($) and flow increase per unit (units/day).
   Rows can be added or deleted. Alternatively, upload a CSV/Excel file with the same
   five columns (use "Download sample CSV" in the sidebar for a template).
3. Click **Run optimization**. A spinner shows while the solver runs.
4. Read the results:
   - solver status (green "Optimal" means a proven optimal result);
   - throughput before/after, capital spent and unspent;
   - units to buy per department, and which department is the bottleneck;
   - a comparison with the equal-split baseline;
   - a CSV download of the plan.

Invalid inputs (negative or non-numeric values, non-whole base flow or gain, empty or
duplicate names, missing columns, unreadable files) show a red error message and no
result is displayed. Fix the input and run again. A non-optimal solver status shows
a yellow warning instead of results.

## Reproducing the reported cases

The default data (Cutting / Assembly / Painting, $1,000,000) is **synthetic**, created
for this project. Base case: load the app with defaults and click Run. Variations:
change the capital (e.g. $500,000, $1,500,000) or edit a cost or gain in the table.
Expected default result: throughput 100 -> 280 units/day, equal-split baseline 240.

## Known limitations

- Throughput is the minimum over departments (serial flow line); no buffers or product mix.
- Expansion gains are linear per unit; no fixed costs, lead times or diminishing returns.
- Base flow and flow gain must be whole numbers (decisions and throughput are integers).
- A feasible plan always exists (buy nothing), so "infeasible" results do not occur
  for valid inputs; invalid inputs are rejected by validation instead.
- The baseline is one simple heuristic (equal budget split), not the only possible one.
- PuLP 3.x warns that `PULP_CBC_CMD` is deprecated for PuLP 4.0; dependencies are pinned below 4.

## Deployment

Push the repository to GitHub, then create an app on
[Streamlit Community Cloud](https://share.streamlit.io) with branch `main` and
main file `Department_Optimization_App.py`. The cloud reads `requirements.txt`
to install dependencies.

## Data

Use only fictional or permitted data. Do not commit confidential records to a
public repository.

## Deployment Link


(https://enmf514-g6-finalproject.streamlit.app)
