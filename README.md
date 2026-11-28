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
| `Department_Optimization_Core.py` | Solver, input validation, and a terminal `main()` for testing. |
| `Department_Optimization_App.py` | Streamlit interface. It imports the solver from the Core file and does not redefine the model. |
| `requirements.txt` | Python dependencies (used locally and by Streamlit Community Cloud). |

Both Python files must stay in the same folder so the app can import the solver.

## Setup

Python 3.11 is recommended.

```
python -m pip install -r requirements.txt
```

## Run

Standalone solver (terminal prompts):

```
python Department_Optimization_Core.py
```

Streamlit app:

```
python -m streamlit run Department_Optimization_App.py
```

## Deployment

Push the repository to GitHub, then create an app on
[Streamlit Community Cloud](https://share.streamlit.io) with branch `main` and
main file `Department_Optimization_App.py`. The cloud reads `requirements.txt`
to install dependencies.

## Data

Use only fictional or permitted data. Do not commit confidential records to a
public repository.
