# Explainable Decision Support for Resilient and Sustainable Supplier Selection

**Companion repository for:**

> Patil, O. & Valilai, O. F. (2027). *Explainable Decision Support for Resilient and Sustainable Supplier Selection: A Logic-Driven Approach.* ICORES 2027, Paper #137.

**Extends:**

> Patil, O. & Valilai, O. F. (2026). *Logic-driven resilient and sustainable supplier selection.* Engineering Applications of Artificial Intelligence. doi:[10.1016/j.engappai.2026.115955](https://doi.org/10.1016/j.engappai.2026.115955)

---

## Overview

This repository contains the ASP model, supplier instances, and explanation pipeline used in the paper. The pipeline reads Clingo stable model output directly and generates structured explanation records at three stakeholder levels (summary, rule, trace) for four decision types:

| Decision type | Description |
|---|---|
| `supplier_selection` | Primary supplier chosen in a disruption scenario |
| `disruption_zero_capacity` | Disrupted supplier selected for social score; zero effective capacity |
| `backup_activation` | Backup supplier activated due to capacity or social-score shortfall |
| `esg_constraint_state` | ESG threshold binding/non-binding status and headroom |

---

## Repository structure

```
asp_supplier_explanation/
├── model.lp                  # ASP supplier selection model (from Patil & Valilai 2026)
├── explain_pipeline.py       # Explanation generation pipeline (this paper)
├── references.bib            # BibTeX references
├── instances/
│   ├── instance_100.lp       # 100-supplier instance
│   ├── instance_500.lp       # 500-supplier instance
│   └── instance_1000.lp      # 1000-supplier instance
└── README.md
```

---

## Requirements

```bash
pip install clingo
# Optional — for xclingo comparison (Section 4.4 of the paper):
pip install xclingo==2.0b24
```

Tested with Python 3.10+, Clingo 5.8.x.

---

## Usage

### Run the explanation pipeline

```bash
# 100-supplier instance, demand=10000
python explain_pipeline.py \
    --instance instances/instance_100.lp \
    --demand 10000 \
    --output explanations_100_D10000.json

# 500-supplier instance
python explain_pipeline.py \
    --instance instances/instance_500.lp \
    --demand 10000 \
    --output explanations_500_D10000.json

# With xclingo comparison (Section 4.4)
python explain_pipeline.py \
    --instance instances/instance_100.lp \
    --demand 10000 \
    --xclingo
```

### Output format

Each record in the output JSON carries:

```json
{
  "type": "backup_activation",
  "scenario": "w1",
  "trigger": "capacity",
  "backups": ["b01", "b02", "..."],
  "summary": "Backup suppliers were activated in scenario w1 because...",
  "rule": "backup_needed(w1) derived: total_avail_primary_cap=8569, demand=10000...",
  "trace": [
    "Step 1: cap_primary(sN, cN) for all primary suppliers [inputs]",
    "Step 2: disrupted(sN,w1) for disrupted suppliers [inputs]",
    "..."
  ]
}
```

---

## Scope of explainability

The pipeline explains **what was derived and why the derivation rules fired** (e.g., why `backup_needed(w1)` holds). It reports **what was selected** as a stable-model decision output — it does not explain why the optimiser preferred one feasible model over another. This distinction is characterised formally via xclingo comparison in Section 4.4 of the paper.

---

## Reproducing the paper's experiments

| Experiment | Command |
|---|---|
| E1: Coverage (all 9 instances) | Run pipeline on each instance file, `demand=10000` |
| E2: Structural consistency | Compare JSON output across instance sizes |
| E3: Trace fidelity + xclingo | Add `--xclingo` flag on 100-supplier instance |
| E4: ESG sensitivity | Vary `--demand` from 8000 to 12000 |

The nine instances cover three sizes (100, 500, 1000 suppliers) × three disruption scenarios (w1, w2, w3). Scenarios are encoded within each instance file; a single solver invocation covers all three.

---

## ASP model notes

The model (`model.lp`) uses Clingo's `#minimize` with two priority levels:
- `@2` (primary): minimise procurement cost
- `@1` (secondary): maximise social score

Run with `--opt-mode=opt` (not `-n 1`) to obtain the true optimal stable model. Disrupted suppliers **are** selected in the true optimal because each contributes social score at priority `@1` regardless of effective capacity.

---

## Citation

```bibtex
@inproceedings{patil_explainable_2027,
  author    = {Patil, Omkar and Valilai, Omid Fatahi},
  title     = {Explainable Decision Support for Resilient and Sustainable
               Supplier Selection: A Logic-Driven Approach},
  booktitle = {Proceedings of the 16th International Conference on
               Operations Research and Enterprise Systems (ICORES 2027)},
  year      = {2027}
}

@article{patil_logic_2026,
  author  = {Patil, Omkar and Valilai, Omid Fatahi},
  title   = {Logic-driven resilient and sustainable supplier selection},
  journal = {Engineering Applications of Artificial Intelligence},
  year    = {2026},
  doi     = {10.1016/j.engappai.2026.115955}
}
```
