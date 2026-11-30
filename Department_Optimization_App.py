"""Streamlit interface for the plant expansion capital allocation optimizer.

All optimization logic lives in Department_Optimization_Core.py. This file only
gathers inputs and displays results.
"""

import math

import pandas as pd
import streamlit as st

# Model code and result helpers from the core module.
from Department_Optimization_Core import (
    Department,
    baseline_equal_split,
    optimize_expansion,
    results_to_rows,
    solver_info,
)

# ---------------------------------------------------------------------------
# Constants: default budget and the expected table layout
# ---------------------------------------------------------------------------
DEFAULT_CAPITAL = 1_000_000.0

# Column headers used in the editable table and in uploaded files.
COL_NAME = "Department"
COL_BASE = "Base flow (products/day)"
COL_LABEL = "Expansion unit (what is being added to the department)"
COL_COST = "Cost per unit ($)"
COL_GAIN = "Flow increase per unit (products/day)"
REQUIRED_COLUMNS = [COL_NAME, COL_BASE, COL_LABEL, COL_COST, COL_GAIN]

# Example data shown on first load and offered as the sample CSV download.
DEFAULT_DEPARTMENTS = pd.DataFrame(
    [
        ["Cutting", 120, "new machine", 50_000.0, 20],
        ["Assembly", 100, "new workstation", 30_000.0, 15],
        ["Painting", 140, "new booth", 40_000.0, 25],
    ],
    columns=REQUIRED_COLUMNS,
)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------
def _num(value):
    """Convert a table cell to float; blanks/invalid become NaN (caught by the solver's validation)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def frame_to_departments(frame):
    """Turn the editable table into Department objects for the shared solver."""
    # Guard against a table that lost required columns.
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    departments = []
    for _, row in frame.iterrows():
        name = row[COL_NAME]
        label = row[COL_LABEL]
        # Blank text cells arrive as NaN; map them to "" so validation reports them.
        departments.append(Department(
            name="" if pd.isna(name) else str(name),
            base_flow=_num(row[COL_BASE]),
            unit_label="" if pd.isna(label) else str(label),
            cost_per_unit=_num(row[COL_COST]),
            gain_per_unit=_num(row[COL_GAIN]),
        ))
    return departments


def read_upload(uploaded):
    """Read an uploaded CSV or Excel file into a DataFrame."""
    if uploaded.name.lower().endswith(".csv"):
        return pd.read_csv(uploaded)
    return pd.read_excel(uploaded, engine="openpyxl")


# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Plant Expansion Optimizer", layout="wide")
st.title("Plant Expansion Capital Allocation")
st.write(
    "Choose how many expansion units to buy in each department to maximize "
    "plant throughput (set by the lowest volume department) within the capital budget."
)

# ---- Sidebar: template download and optional upload ----
with st.sidebar:
    st.header("Department data")
    # Lets users grab a correctly formatted template to fill in.
    st.download_button(
        "Download sample CSV",
        data=DEFAULT_DEPARTMENTS.to_csv(index=False),
        file_name="departments_sample.csv",
        mime="text/csv",
    )
    uploaded = st.file_uploader(
        "Upload departments (CSV or Excel)", type=["csv", "xlsx"],
        help="Required columns: " + ", ".join(REQUIRED_COLUMNS),
    )

# Choose the table's starting data: the uploaded file if given, else the defaults.
if uploaded is not None:
    try:
        source = read_upload(uploaded)
        # Stop with a clear message if the file lacks any expected column.
        absent = [c for c in REQUIRED_COLUMNS if c not in source.columns]
        if absent:
            st.error("Uploaded file is missing required columns: " + ", ".join(absent))
            st.stop()
        source = source[REQUIRED_COLUMNS]  # drop extras and fix column order
    except Exception as exc:  # unreadable or corrupt file
        st.error(f"Could not read the uploaded file: {exc}")
        st.stop()
else:
    source = DEFAULT_DEPARTMENTS

# ---- Inputs ----
# A form means nothing reruns until "Run optimization" is clicked.
with st.form("expansion_parameters"):
    capital = st.number_input(
        "Total investment capital ($)", min_value=0.0, value=DEFAULT_CAPITAL, step=10_000.0,
    )
    st.subheader("Departments")
    # Editable table; users can add/delete rows. The key changes per uploaded
    # file so the editor resets to the new data instead of keeping old edits.
    edited = st.data_editor(
        source,
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        key=f"departments_{uploaded.file_id if uploaded is not None else 'default'}",
        column_config={
            COL_BASE: st.column_config.NumberColumn(min_value=0, step=1),
            COL_COST: st.column_config.NumberColumn(min_value=0.0),
            COL_GAIN: st.column_config.NumberColumn(min_value=0, step=1),
        },
    )
    submitted = st.form_submit_button("Run optimization")

# ---- Solve and display ----
if submitted:
    try:
        departments = frame_to_departments(edited)
        with st.spinner("Solving... (running CBC)"):
            # Optimal plan plus the naive equal-split plan for comparison.
            result = optimize_expansion(capital, departments)
            baseline = baseline_equal_split(capital, departments)
    except ValueError as exc:  # invalid user input from validation
        st.error(str(exc))
        st.stop()
    except Exception as exc:  # solver failure
        st.error(f"Solver error: {exc}")
        st.stop()

    # Infeasible/unbounded etc.: nothing to display beyond a warning.
    if result.status != "Optimal":
        st.warning(f"No proven optimal solution (solver status: {result.status}).")
        st.stop()

    st.success("Solver status: Optimal")
    for note in result.notes:
        st.warning(note)
    # Headline numbers.
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Throughput before (units/day)", f"{result.throughput_before:,.0f}")
    c2.metric("Throughput after (units/day)", f"{result.throughput_after:,.0f}")
    c3.metric("Capital spent ($)", f"{result.total_spent:,.0f}")
    c4.metric("Unspent capital ($)", f"{result.unspent_capital:,.0f}")

    # Per-department plan as a table and a bar chart of units to buy.
    table = pd.DataFrame(results_to_rows(result))
    st.dataframe(table, hide_index=True, width="stretch")
    st.bar_chart(table.set_index("Department")[["Units to buy"]])

    # ---- Comparison with the baseline ----
    st.subheader("Comparison with equal-split baseline")
    st.caption(
        "Baseline: the capital is divided equally among departments and each buys "
        "as many whole units as its share affords, ignoring the bottleneck."
    )
    # Absolute and percentage improvement over the baseline (NaN if baseline is 0).
    gain_units = result.throughput_after - baseline.throughput_after
    gain_pct = (gain_units / baseline.throughput_after * 100
                if baseline.throughput_after > 0 else math.nan)
    b1, b2, b3 = st.columns(3)
    b1.metric("Baseline throughput (units/day)", f"{baseline.throughput_after:,.0f}")
    b2.metric("Optimized throughput (units/day)", f"{result.throughput_after:,.0f}",
              delta=f"{gain_units:+,.0f} units/day"
              + ("" if math.isnan(gain_pct) else f" ({gain_pct:+.1f}%)"))
    b3.metric("Baseline capital spent ($)", f"{baseline.total_spent:,.0f}")
    if gain_units == 0:
        st.info("No improvement: the baseline already reaches the optimal throughput.")
    st.dataframe(pd.DataFrame(results_to_rows(baseline)), hide_index=True, width="stretch")
    # Export the optimal plan for use elsewhere.
    st.download_button(
        "Download results (CSV)",
        data=table.to_csv(index=False),
        file_name="optimal_expansion_plan.csv",
        mime="text/csv",
    )

# ---- Reproducibility info ----
# Always shown (even before running) so results can be reproduced later.
with st.expander("Software versions and solver settings"):
    st.json(solver_info())
    st.write("Model: integer linear program, CBC branch-and-cut, default settings, "
             "no time limit. Two solves: maximize throughput, then minimize spend at that throughput.")
