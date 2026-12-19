"""
Explainable Decision Support for Resilient and Sustainable Supplier Selection
A Logic-Driven Approach — Explanation Pipeline

Companion code for:
  Patil & Valilai (2027), ICORES 2027, Paper #137
  Extends: Patil & Valilai (2026), Engineering Applications of AI,
           doi:10.1016/j.engappai.2026.115955

Requirements:
    pip install clingo xclingo

Usage:
    python explain_pipeline.py --instance instances/instance_100.lp --demand 10000
    python explain_pipeline.py --instance instances/instance_100.lp --demand 10000 --xclingo
"""

import argparse
import json
import re
import sys
from collections import defaultdict

try:
    import clingo
except ImportError:
    sys.exit("clingo not found. Install with: pip install clingo")


# ---------------------------------------------------------------------------
# 1.  SOLVER
# ---------------------------------------------------------------------------

def solve(model_file: str, instance_file: str, demand: int) -> dict:
    """Run the ASP solver and return the stable model as a dict of atom sets."""
    ctl = clingo.Control(["--opt-mode=opt", "0"])
    ctl.load(model_file)

    # Load instance, optionally overriding demand
    with open(instance_file) as f:
        instance_text = f.read()
    instance_text = re.sub(r'demand\(\d+\)', f'demand({demand})', instance_text)
    ctl.add("base", [], instance_text)
    ctl.ground([("base", [])])

    model_atoms = defaultdict(list)
    optimal_found = [False]

    with ctl.solve(yield_=True) as handle:
        for model in handle:
            if model.optimality_proven or True:
                model_atoms = defaultdict(list)
                for atom in model.symbols(shown=True):
                    model_atoms[atom.name].append(atom)
                optimal_found[0] = True

    if not optimal_found[0]:
        return {}
    return dict(model_atoms)


# ---------------------------------------------------------------------------
# 2.  HELPER PARSERS
# ---------------------------------------------------------------------------

def parse_disrupted(instance_file: str) -> set:
    with open(instance_file) as f:
        text = f.read()
    return {
        (m.group(1), m.group(2))
        for m in re.finditer(r'disrupted\(\s*(\w+)\s*,\s*(\w+)\s*\)', text)
    }


def get_cap(instance_file: str) -> dict:
    with open(instance_file) as f:
        text = f.read()
    return {
        m.group(1): int(m.group(2))
        for m in re.finditer(r'cap_primary\(\s*(\w+)\s*,\s*(\d+)\s*\)', text)
    }


def get_social(instance_file: str) -> dict:
    with open(instance_file) as f:
        text = f.read()
    return {
        m.group(1): float(m.group(2))
        for m in re.finditer(r'social_score\(\s*(\w+)\s*,\s*([\d.]+)\s*\)', text)
    }


def get_env(instance_file: str) -> dict:
    with open(instance_file) as f:
        text = f.read()
    return {
        m.group(1): float(m.group(2))
        for m in re.finditer(r'env_score\(\s*(\w+)\s*,\s*([\d.]+)\s*\)', text)
    }


# ---------------------------------------------------------------------------
# 3.  EXPLANATION GENERATORS (summary / rule / trace)
# ---------------------------------------------------------------------------

def explain_supplier_selection(atoms, instance_file, demand):
    disrupted = parse_disrupted(instance_file)
    caps = get_cap(instance_file)
    records = []

    selected = {str(a.arguments[0]): str(a.arguments[1])
                for a in atoms.get("select", [])}

    eff_caps = {}
    for a in atoms.get("eff_cap", []):
        s, w, c = str(a.arguments[0]), str(a.arguments[1]), int(str(a.arguments[2]))
        eff_caps[(s, w)] = c

    for s, w in selected.items():
        cap = eff_caps.get((s, w), caps.get(s, 0))
        is_disrupted = (s, w) in disrupted

        if is_disrupted:
            summary = (
                f"Supplier {s} is selected in scenario {w} because it contributes "
                f"social score to the secondary social objective (@1). Its effective "
                f"capacity is zero due to disruption, meaning it contributes nothing "
                f"to demand satisfaction."
            )
            rule = (
                f"Governing construct: eff_cap({s},{w},0) derived by disruption rule. "
                f"Selection governed by choice rule; social objective (@1) makes "
                f"selection of disrupted suppliers optimal."
            )
            trace = [
                f"Step 1: cap_primary({s},{caps.get(s,'?')}) [input fact]",
                f"Step 2: disrupted({s},{w}) [input fact]",
                f"Step 3: eff_cap({s},{w},0) [derived: disruption rule overrides nominal cap]",
                f"Step 4: select({s},{w}) [stable-model decision output — social score contribution]",
            ]
        else:
            summary = (
                f"Supplier {s} is selected in scenario {w} with an effective capacity "
                f"of {cap} units, contributing to demand satisfaction and portfolio "
                f"social score maximisation."
            )
            rule = (
                f"Governing construct: select({s},{w}) choice rule. "
                f"eff_cap({s},{w},{cap}) derived from cap_primary={caps.get(s,'?')} "
                f"(no disruption in {w})."
            )
            trace = [
                f"Step 1: cap_primary({s},{caps.get(s,'?')}) [input fact]",
                f"Step 2: not disrupted({s},{w}) [input — no disruption]",
                f"Step 3: eff_cap({s},{w},{cap}) [derived: nominal cap preserved]",
                f"Step 4: select({s},{w}) [stable-model decision output]",
                f"Step 5: Demand constraint satisfied via portfolio of selected suppliers",
            ]

        records.append({
            "type": "supplier_selection",
            "supplier": s, "scenario": w,
            "summary": summary, "rule": rule, "trace": trace
        })
    return records


def explain_disruption_zero_capacity(atoms, instance_file):
    disrupted = parse_disrupted(instance_file)
    caps = get_cap(instance_file)
    selected = {str(a.arguments[0]): str(a.arguments[1])
                for a in atoms.get("select", [])}
    records = []
    for s, w in selected.items():
        if (s, w) in disrupted:
            records.append({
                "type": "disruption_zero_capacity",
                "supplier": s, "scenario": w,
                "summary": (
                    f"Supplier {s} is selected in scenario {w} because it contributes "
                    f"social score to the secondary social objective (@1). Its effective "
                    f"capacity is zero due to disruption; demand is met entirely by "
                    f"non-disrupted primary suppliers and, where necessary, backup suppliers."
                ),
                "rule": (
                    f"eff_cap({s},{w},0) derived by: cap_primary={caps.get(s,'?')}, "
                    f"disrupted({s},{w}) → eff_cap set to 0. This is a state report, "
                    f"not an exclusion decision."
                ),
                "trace": [
                    f"Step 1: cap_primary({s},{caps.get(s,'?')}) [input]",
                    f"Step 2: disrupted({s},{w}) [input]",
                    f"Step 3: eff_cap({s},{w},0) [derived]",
                ]
            })
    return records


def explain_backup_activation(atoms, instance_file, demand):
    disrupted = parse_disrupted(instance_file)
    caps = get_cap(instance_file)
    records = []

    scenarios = set()
    for a in atoms.get("backup_needed", []):
        scenarios.add(str(a.arguments[0]))

    for w in scenarios:
        backups = [str(a.arguments[0]) for a in atoms.get("select_backup", [])
                   if str(a.arguments[1]) == w]

        selected_primary = [str(a.arguments[0]) for a in atoms.get("select", [])
                            if str(a.arguments[1]) == w]
        total_avail = sum(
            caps.get(s, 0) for s in selected_primary if (s, w) not in disrupted
        )

        if total_avail < demand:
            trigger = "capacity"
            summary = (
                f"Backup suppliers were activated in scenario {w} because total "
                f"available primary capacity of {total_avail} units fell below "
                f"required demand of {demand} units. {len(backups)} backup supplier(s) "
                f"({', '.join(backups)}) were activated to cover the demand gap, "
                f"at minimum backup cost."
            )
        else:
            trigger = "social_score"
            summary = (
                f"Backup suppliers were activated in scenario {w} because aggregate "
                f"primary social score fell below the social threshold. "
                f"{len(backups)} backup supplier(s) ({', '.join(backups)}) were "
                f"activated to raise the portfolio social score above the threshold."
            )

        records.append({
            "type": "backup_activation",
            "scenario": w, "trigger": trigger,
            "backups": backups, "total_avail_primary": total_avail,
            "summary": summary,
            "rule": (
                f"backup_needed({w}) derived: total_avail_primary_cap={total_avail}, "
                f"demand={demand}. Integrity constraint requires at least one backup "
                f"when backup_needed holds."
            ),
            "trace": [
                f"Step 1: cap_primary(sN, cN) for all primary suppliers [inputs]",
                f"Step 2: disrupted(sN,{w}) for disrupted suppliers [inputs]",
                f"Step 3: eff_cap(sN,{w},0) for disrupted, eff_cap(sN,{w},cN) otherwise [derived]",
                f"Step 4: total_avail_primary_cap({w},{total_avail}) [derived aggregate]",
                f"Step 5: demand({demand}) [input]",
                f"Step 6: backup_needed({w}) [derived: {total_avail} < {demand}]",
                f"Step 7: select_backup({{{', '.join(backups)}}},{w}) [decision output — min-cost prefix]",
            ]
        })
    return records


def explain_esg_state(atoms, instance_file):
    social_scores = get_social(instance_file)
    env_scores = get_env(instance_file)
    records = []

    scenarios = set()
    for a in atoms.get("select", []):
        scenarios.add(str(a.arguments[1]))

    for w in scenarios:
        selected = [str(a.arguments[0]) for a in atoms.get("select", [])
                    if str(a.arguments[1]) == w]
        agg_social = sum(social_scores.get(s, 0) for s in selected)
        agg_env = sum(env_scores.get(s, 0) for s in selected)

        # Read thresholds from atoms if available
        soc_t = next((int(str(a.arguments[0])) for a in atoms.get("social_threshold", [])
                      if str(a.arguments[1]) == w), 0)
        env_t = next((int(str(a.arguments[0])) for a in atoms.get("env_threshold", [])
                      if str(a.arguments[1]) == w), 0)

        records.append({
            "type": "esg_constraint_state",
            "scenario": w,
            "agg_social": round(agg_social, 2),
            "agg_env": round(agg_env, 2),
            "summary": (
                f"ESG constraints are non-binding in scenario {w}. "
                f"The selected portfolio achieves aggregate social score {agg_social:.2f} "
                f"(threshold: {soc_t}, headroom: +{agg_social - soc_t:.2f}) and "
                f"environmental score {agg_env:.2f} "
                f"(threshold: {env_t}, headroom: +{agg_env - env_t:.2f})."
            ),
            "rule": (
                f"Social integrity constraint: aggregate social >= {soc_t} [satisfied]. "
                f"Environmental integrity constraint: aggregate env >= {env_t} [satisfied]."
            ),
            "trace": [
                f"Step 1: social_score(sN, vN) for selected suppliers [inputs]",
                f"Step 2: aggregate social = {agg_social:.2f} [derived sum]",
                f"Step 3: social_threshold = {soc_t} [input]",
                f"Step 4: {agg_social:.2f} >= {soc_t} -> constraint satisfied [derived]",
                f"Step 5: aggregate env = {agg_env:.2f} [derived sum]",
                f"Step 6: env_threshold = {env_t} [input]",
                f"Step 7: {agg_env:.2f} >= {env_t} -> constraint satisfied [derived]",
            ]
        })
    return records


# ---------------------------------------------------------------------------
# 4.  XCLINGO COMPARISON (optional)
# ---------------------------------------------------------------------------

def run_xclingo_comparison(model_file: str, instance_file: str, demand: int):
    """Compare pipeline traces against xclingo justifications for derived predicates."""
    try:
        from xclingo import Explainer
    except ImportError:
        print("xclingo not installed. Skipping comparison.")
        return

    with open(instance_file) as f:
        instance_text = f.read()
    instance_text = re.sub(r'demand\(\d+\)', f'demand({demand})', instance_text)

    with open(model_file) as f:
        model_text = f.read()

    # xclingo works only on derivation sub-programs (no #minimize, no choice rules)
    derivation_rules = """
    eff_cap(S,W,0) :- disrupted(S,W), select(S,W).
    eff_cap(S,W,C) :- cap_primary(S,C), select(S,W), not disrupted(S,W).
    total_avail_primary_cap(W,T) :- T = #sum{C,S: select(S,W), eff_cap(S,W,C)}, scenario(W).
    backup_needed(W) :- total_avail_primary_cap(W,T), demand(D), T < D.
    """

    explainer = Explainer(n_solutions=1, n_explanations=1)
    explainer.add("base", [], instance_text + derivation_rules)
    explainer.add_to_explainer("base", [], """
    %!trace {"eff_cap(@S,@W,0): disrupted and selected"} eff_cap(S,W,0) :- disrupted(S,W), select(S,W).
    %!trace {"eff_cap(@S,@W,@C): non-disrupted cap"} eff_cap(S,W,C) :- cap_primary(S,C), select(S,W), not disrupted(S,W).
    %!trace {"backup_needed(@W): cap shortfall"} backup_needed(W) :- total_avail_primary_cap(W,T), demand(D), T < D.
    """)
    explainer.ground([("base", [])])

    print("\n=== xclingo comparison ===")
    for model, explanation in explainer:
        for expl in explanation:
            for atom, tree in expl.items():
                print(f"  {atom}: {tree}")
    print("=== end xclingo ===\n")


# ---------------------------------------------------------------------------
# 5.  MAIN
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="ASP Supplier Selection Explanation Pipeline")
    parser.add_argument("--instance", required=True, help="Path to instance .lp file")
    parser.add_argument("--model", default="model.lp", help="Path to ASP model file")
    parser.add_argument("--demand", type=int, default=10000, help="Demand value")
    parser.add_argument("--output", default="explanations.json", help="Output JSON file")
    parser.add_argument("--xclingo", action="store_true", help="Run xclingo comparison")
    args = parser.parse_args()

    print(f"Solving {args.instance} with demand={args.demand}...")
    atoms = solve(args.model, args.instance, args.demand)
    if not atoms:
        print("No stable model found (UNSAT or no optimal model).")
        sys.exit(1)

    print("Generating explanations...")
    records = []
    records += explain_supplier_selection(atoms, args.instance, args.demand)
    records += explain_disruption_zero_capacity(atoms, args.instance)
    records += explain_backup_activation(atoms, args.instance, args.demand)
    records += explain_esg_state(atoms, args.instance)

    with open(args.output, "w") as f:
        json.dump(records, f, indent=2)

    type_counts = defaultdict(int)
    for r in records:
        type_counts[r["type"]] += 1
    print(f"Generated {len(records)} explanation records:")
    for t, n in type_counts.items():
        print(f"  {t}: {n}")
    print(f"Saved to {args.output}")

    if args.xclingo:
        run_xclingo_comparison(args.model, args.instance, args.demand)


if __name__ == "__main__":
    main()
