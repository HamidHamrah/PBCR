# PBCR: Pareto-Based Carbon Routing for GEANT

This repository contains the code, lab scripts, notebooks, and plots used to design, run, and analyze **PBCR**.

PBCR is the main contribution in this project. The other policies in the repository are comparison baselines used to evaluate PBCR:

- Traditional BGP
- Low-Carb BGP

The lab workflow is built around **Kathara** and **FRRouting**. Each experiment collects a shared candidate-route snapshot from BGP, then reuses that same snapshot when evaluating the other policies so the comparison stays fair.

## What This Repo Does

The repository supports:

1. Running PBCR in the GEANT lab.
2. Comparing PBCR against BGP and other carbon-aware policies.
3. Sweeping PBCR thresholds and hop budgets.
4. Repeating runs to check stability.
5. Producing tables, plots, and route-level examples for the thesis.

## Requirements

- Python 3.13
- `uv` for dependency management and execution
- Kathara
- FRRouting inside the lab containers
- Jupyter for notebook-based analysis
- Node.js only if you use the optional visualisation app

Install Python dependencies with:

```bash
uv sync
```

## PBCR Workflow

The PBCR experiment flow is:

1. Start a clean Kathara lab.
2. Let baseline BGP converge.
3. Collect a shared candidate-route snapshot from FRRouting.
4. Apply PBCR using that shared snapshot.
5. Snapshot the resulting routes as CSV files.
6. Analyze the output in Python or in Jupyter.

That shared snapshot is what makes PBCR comparisons meaningful: PBCR reranks the same available routes rather than discovering a different route set.

## PBCR Core Idea

PBCR ranks candidate routes using a trade-off between:

- total carbon intensity metric (`TCIM`)
- path length / hop count

The implementation:

1. Filters dominated routes using Pareto dominance.
2. Applies an extra-hop budget (`h_max`).
3. Applies a carbon-gain rule for extra hops.
4. Scores the remaining candidates with a regret-based metric.
5. Converts the final ranking to local-preference values for FRRouting.

The PBCR configuration used to produce the paper's results is:

- `h_max = 3`
- a generalized per-hop gain rule with `γ = 7%`, i.e. each extra hop requires at least `7%` more carbon reduction per hop beyond the shortest candidate (`Gain(c) ≥ γ · HopExtra(c)`)
- hop-regret weight (`λ`) of `0.9`

These values were chosen via sweeps over `h_max` and `γ` (see the appendix of the paper): `h_max = 3` gives most of the achievable carbon reduction without the added latency of larger hop budgets, and `γ = 7%` sits in the stable middle of the threshold sweep. The `--max-extra-hops 3 --per-hop-gain 0.07` flags in the Quick Start commands below reproduce this configuration.

Note: the class-level defaults hardcoded in `lab/geant_lab/pbcr_cfg_class.py` (`MAX_EXTRA_HOPS = 2`, tiered `ONE_HOP_GAIN = 5%` / `TWO_HOP_GAIN = 15%`) predate this tuning and are only used if a script is run without explicit CLI flags. Always pass `--max-extra-hops 3 --per-hop-gain 0.07` (or equivalent) to match the paper.

The code also supports:

- tiered one-hop/two-hop carbon-gain thresholds (the pre-tuning scheme above)
- threshold sweeps
- `h_max` sweeps
- repeated-run stability analysis

## Main PBCR Scripts

### Run PBCR

- `lab/geant_lab/pbcr_cfg_main.py`
  - configures PBCR on the lab routers
  - can use a shared candidate snapshot instead of live received routes

- `lab/geant_lab/run_pbcr_custom_repeated.py`
  - repeats one fixed PBCR configuration across many runs
  - useful for 30-run stability experiments

- `lab/geant_lab/run_until_stable.py`
  - repeats the full policy suite until the cumulative averages stabilize

### PBCR sweeps

- `lab/geant_lab/pbcr_threshold_sweep.py`
  - sweeps the one-hop and two-hop carbon-gain thresholds

- `lab/geant_lab/pbcr_hmax_sweep.py`
  - sweeps `h_max` under a generalized per-hop gain rule

- `lab/geant_lab/pbcr_hmax3_threshold_sweep.py`
  - sweeps independent +1, +2, and +3 hop thresholds with `h_max = 3`

### PBCR analysis

- `lab/geant_lab/repeated_run_analysis.py`
  - analyzes repeated-run batches and generates summary tables and plots

- `lab/geant_lab/find_policy_divergence_example.py`
  - finds route-level examples where the policies choose different paths

- `lab/geant_lab/list_policy_routes.py`
  - lists the chosen route per policy for a given source/destination pair

- `lab/geant_lab/explain_pair.py`
  - explains one source-AS to destination-prefix route in detail

- `lab/geant_lab/top_transited_ases.py`
  - summarizes the top transited ASes per policy

## Comparison Policies

PBCR is the focus of the repository, but the following policies are kept for comparison:

- `lab/geant_lab/gps_cfg_main.py` for Low-Carb BGP
- `lab/geant_lab/run_all_policies.py` for the full BGP + Low-Carb BGP + PBCR experiment

## Result Folders

Repeated-run scripts create batch folders under `lab/geant_lab/results/`.

Common output folders include:

- `lab/geant_lab/results/N_runs/`
- `lab/geant_lab/results/pbcr_custom_runs/`
- `lab/geant_lab/results/pbcr_threshold_sweeps/`
- `lab/geant_lab/results/pbcr_hmax_sweeps/`
- `lab/geant_lab/results/pbcr_hmax3_threshold_sweeps/`

Typical run folders contain:

- `baseline_run/`
- `pbcr_run/`
- `shared_candidate_snapshot.json`
- `gps_run/` when comparison policies are included

Typical analysis folders contain:

- summary CSV files
- convergence reports in Markdown
- PDF plots for carbon reduction, hop increase, latency change, and variability
- route-level comparison tables

## Notebook Workflow

Repeated-run PBCR analysis notebooks build on a shared helper module:

- `lab/geant_lab/notebook/repeated_run_notebook_helper.py`

The notebook helper can build the same kinds of tables and plots as the command-line analysis, including:

- cumulative average carbon reduction
- run-to-run relative change
- cumulative hop increase
- carbon-vs-hop and carbon-vs-latency trade-off plots
- reachability and per-AS summaries

## Quick Start

Run the full policy suite once:

```bash
uv run python lab/geant_lab/run_all_policies.py --run-name demo_run
```

Repeat PBCR for 30 runs with a generalized 7% per-hop gain rule:

```bash
uv run python lab/geant_lab/run_pbcr_custom_repeated.py \
  --batch-name pbcr_hmax3_30runs \
  --num-runs 30 \
  --max-extra-hops 3 \
  --per-hop-gain 0.07
```

Analyze an existing PBCR threshold sweep:

```bash
uv run python lab/geant_lab/pbcr_threshold_sweep.py \
  --analyze-only \
  --batch-name pbcr_sweep_1to10_1to20
```

Analyze an existing PBCR h-max sweep:

```bash
uv run python lab/geant_lab/pbcr_hmax_sweep.py \
  --analyze-only \
  --batch-name pbcr_hmax_2to6 \
  --per-hop-gain 0.07
```

## Notes

- The current lab workflow is Kathara-based, not MongoDB-based.
- The shared candidate snapshot is the key object that keeps comparisons fair.
- Most analysis scripts support `--analyze-only`, so saved results can be reprocessed without rerunning the lab.
- Some historical folders and figures still use older names such as `gps_run/` for Low-Carb BGP.

