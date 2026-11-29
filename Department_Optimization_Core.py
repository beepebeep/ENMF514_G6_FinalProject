"""Plant expansion capital allocation optimizer.

Decides how many expansion units to buy in each department so that plant
throughput (limited by the slowest department) is maximized within a budget.

Model (integer program):
    x_i  integer >= 0   expansion units bought in department i
    z    integer >= 0   plant throughput, units/day
    maximize z
    s.t. z <= base_i + gain_i * x_i        for every department i (bottleneck)
         sum(cost_i * x_i) <= capital      (budget)

A second solve fixes z at its optimum and minimizes spend, so money is not
spent on units that do not raise throughput.
"""

from dataclasses import dataclass, field
import math

import pulp


@dataclass
class Department:
    name: str
    base_flow: float      # units/day before expansion
    unit_label: str       # what one expansion unit means (display only)
    cost_per_unit: float  # $ per expansion unit
    gain_per_unit: float  # units/day added per expansion unit


@dataclass
class DepartmentResult:
    name: str
    unit_label: str
    units_bought: int
    spend: float
    base_flow: float
    new_flow: float
    is_bottleneck: bool   # True if this department limits the final throughput


@dataclass
class OptimizationResult:
    status: str
    throughput_before: float = 0.0
    throughput_after: float = 0.0
    total_spent: float = 0.0
    unspent_capital: float = 0.0
    departments: list = field(default_factory=list)  # list[DepartmentResult]
    notes: list = field(default_factory=list)        # warnings the user should see


def _is_whole(value):
    return float(value).is_integer()


def validate_inputs(capital, departments):
    """Return a list of human-readable error strings (empty if inputs are OK)."""
    errors = []
    if capital is None or not math.isfinite(capital) or capital < 0:
        errors.append("Total investment capital must be a number >= 0.")
    if not departments:
        errors.append("At least one department is required.")

    seen = set()
    for i, d in enumerate(departments, start=1):
        label = d.name.strip() or f"Department #{i}"
        if not d.name.strip():
            errors.append(f"Department #{i}: name cannot be empty.")
        elif d.name.strip().lower() in seen:
            errors.append(f"Department name '{d.name}' is used more than once.")
        seen.add(d.name.strip().lower())

        for attr, text in (("base_flow", "base flow rate"),
                           ("cost_per_unit", "cost per unit"),
                           ("gain_per_unit", "flow increase per unit")):
            v = getattr(d, attr)
            if v is None or not math.isfinite(v):
                errors.append(f"{label}: {text} must be a number.")
        if errors and any(label in e and "must be a number." in e for e in errors):
            continue
        if d.base_flow < 0:
            errors.append(f"{label}: base flow rate must be >= 0.")
        if d.cost_per_unit <= 0:
            errors.append(f"{label}: cost per unit must be > 0.")
        if d.gain_per_unit <= 0:
            errors.append(f"{label}: flow increase per unit must be > 0.")
        if not _is_whole(d.base_flow):
            errors.append(f"{label}: base flow rate must be a whole number "
                          "(throughput is measured in whole units/day).")
        if not _is_whole(d.gain_per_unit):
            errors.append(f"{label}: flow increase per unit must be a whole number "
                          "(throughput is measured in whole units/day).")
    return errors


def optimize_expansion(capital, departments):
    """Solve the allocation problem. Raises ValueError on invalid inputs."""
    errors = validate_inputs(capital, departments)
    if errors:
        raise ValueError("\n".join(errors))

    n = len(departments)
    before = min(d.base_flow for d in departments)

    def build(fix_z=None):
        prob = pulp.LpProblem("plant_expansion", pulp.LpMinimize if fix_z is not None
                              else pulp.LpMaximize)
        x = [pulp.LpVariable(f"x_{i}", lowBound=0, cat="Integer") for i in range(n)]
        z = pulp.LpVariable("z", lowBound=0, cat="Integer")
        spend = pulp.lpSum(departments[i].cost_per_unit * x[i] for i in range(n))
        prob += spend if fix_z is not None else z
        for i, d in enumerate(departments):
            prob += z <= d.base_flow + d.gain_per_unit * x[i], f"bottleneck_{i}"
        prob += spend <= capital, "budget"
        if fix_z is not None:
            prob += z == fix_z, "fix_throughput"
        return prob, x, z

    # Pass 1: maximize throughput.
    prob, x, z = build()
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    status = pulp.LpStatus[prob.status]
    if status != "Optimal":
        return OptimizationResult(status=status, throughput_before=before)

    z_star = round(pulp.value(z))

    # Pass 2: same throughput, minimum spend.
    prob2, x2, _ = build(fix_z=z_star)
    prob2.solve(pulp.PULP_CBC_CMD(msg=False))
    notes = []
    status2 = pulp.LpStatus[prob2.status]
    if status2 == "Optimal":
        x = x2
    else:
        notes.append(
            "The second solve (minimize spend at the optimal throughput) ended with "
            f"status '{status2}'. The plan shown reaches the optimal throughput but may "
            "spend more than necessary."
        )

    units = [int(round(pulp.value(v))) for v in x]
    result = _build_result(status, capital, departments, units)
    result.notes = notes
    return result


def _build_result(status, capital, departments, units):
    """Assemble an OptimizationResult from a purchase plan (units per department)."""
    new_flows = [d.base_flow + d.gain_per_unit * u for d, u in zip(departments, units)]
    throughput = min(new_flows)
    results = []
    total_spent = 0.0
    for d, u, new_flow in zip(departments, units, new_flows):
        spend = d.cost_per_unit * u
        total_spent += spend
        results.append(DepartmentResult(
            name=d.name, unit_label=d.unit_label, units_bought=u, spend=spend,
            base_flow=d.base_flow, new_flow=new_flow,
            is_bottleneck=(new_flow == throughput),
        ))
    return OptimizationResult(
        status=status,
        throughput_before=min(d.base_flow for d in departments),
        throughput_after=throughput,
        total_spent=total_spent,
        unspent_capital=capital - total_spent,
        departments=results,
    )


def baseline_equal_split(capital, departments):
    """Feasible baseline: split capital equally across departments.

    Each department gets capital / n and buys as many whole units as that share
    affords. This mimics a simple "fair share" budgeting rule that ignores which
    department is the bottleneck. It is always feasible (spend <= capital).
    Raises ValueError on invalid inputs.
    """
    errors = validate_inputs(capital, departments)
    if errors:
        raise ValueError("\n".join(errors))
    share = capital / len(departments)
    # small epsilon guards against float error such as 0.3 / 0.1 = 2.999...
    units = [int(math.floor(share / d.cost_per_unit + 1e-9)) for d in departments]
    return _build_result("Baseline (equal split)", capital, departments, units)


def solver_info():
    """Versions of Python, PuLP and the CBC solver, for reproducibility."""
    import platform
    try:
        cbc = pulp.PULP_CBC_CMD(msg=False)
        cbc_path = cbc.path
    except Exception:  # solver binary not found
        cbc_path = "not found"
    return {
        "Python": platform.python_version(),
        "PuLP": pulp.__version__,
        "Solver": f"CBC (bundled with PuLP) at {cbc_path}",
    }


def results_to_rows(result):
    """List of dicts suitable for st.dataframe / pandas.DataFrame."""
    return [{
        "Department": r.name,
        "Expansion unit": r.unit_label,
        "Units to buy": r.units_bought,
        "Spend ($)": r.spend,
        "Base flow (units/day)": r.base_flow,
        "New flow (units/day)": r.new_flow,
        "Bottleneck": r.is_bottleneck,
    } for r in result.departments]


# ===== Terminal interface (standalone testing; the Streamlit app does not use this) =====
def _ask(prompt, cast, check=None, err="Invalid value, try again."):
    while True:
        raw = input(prompt).strip()
        try:
            v = cast(raw)
            if check is None or check(v):
                return v
        except ValueError:
            pass
        print(err)


def collect_inputs_from_terminal():
    capital = _ask("Total investment capital ($): ", float,
                   lambda v: math.isfinite(v) and v >= 0, "Enter a number >= 0.")
    n = _ask("Number of departments: ", int, lambda v: v >= 1,
             "Enter a whole number >= 1.")
    departments = []
    names = set()
    for i in range(1, n + 1):
        print(f"\n--- Department {i} ---")
        name = _ask("Name: ", str,
                    lambda v: v and v.lower() not in names,
                    "Name must be non-empty and unique.")
        names.add(name.lower())
        base = _ask("Base product flow rate (units/day): ", float,
                    lambda v: math.isfinite(v) and v >= 0 and v.is_integer(),
                    "Enter a whole number >= 0.")
        label = _ask("What is one unit of expansion (e.g. 'new machine'): ", str,
                     lambda v: bool(v), "Cannot be empty.")
        cost = _ask("Cost per unit of expansion ($): ", float,
                    lambda v: math.isfinite(v) and v > 0, "Enter a number > 0.")
        gain = _ask("Flow rate increase per unit of expansion (units/day): ", float,
                    lambda v: math.isfinite(v) and v > 0 and v.is_integer(),
                    "Enter a whole number > 0.")
        departments.append(Department(name, base, label, cost, gain))
    return capital, departments


def main():
    capital, departments = collect_inputs_from_terminal()
    result = optimize_expansion(capital, departments)
    print(f"\nSolver status: {result.status}")
    if result.status != "Optimal":
        return
    for note in result.notes:
        print(f"WARNING: {note}")
    print(f"Plant throughput: {result.throughput_before:g} -> "
          f"{result.throughput_after:g} units/day")
    print(f"Spent ${result.total_spent:,.2f}; unspent ${result.unspent_capital:,.2f}\n")
    for row in results_to_rows(result):
        print(f"{row['Department']:<20} buy {row['Units to buy']:>4} x "
              f"{row['Expansion unit']:<18} ${row['Spend ($)']:>12,.2f}  "
              f"{row['Base flow (units/day)']:g} -> {row['New flow (units/day)']:g}"
              f"{'  <- bottleneck' if row['Bottleneck'] else ''}")


if __name__ == "__main__":
    main()
# ===== END terminal interface =====
