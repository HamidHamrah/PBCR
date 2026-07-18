import argparse
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from candidate_snapshot import (
    collect_candidate_snapshot,
    load_router_inventory,
    load_test_prefixes,
    save_candidate_snapshot,
)

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
RUNS_DIR = RESULTS_DIR / "N_runs"


def run_cmd(cmd, *, check=True):
    printable = " ".join(cmd)
    print(f"\n$ {printable}")
    return subprocess.run(cmd, cwd=BASE_DIR, check=check)


def ensure_router_inventory():
    inventory_path = BASE_DIR / "all_routers.txt"

    if inventory_path.exists():
        entries = [line.strip() for line in inventory_path.read_text().splitlines() if line.strip()]
        has_r1 = any(name.endswith("r1") for name in entries)
        has_r2 = any(name.endswith("r2") for name in entries)
        if has_r1 and has_r2:
            return

    routers = sorted(
        path.stem for path in BASE_DIR.glob("*.startup") if path.stem.endswith(("r1", "r2"))
    )
    if not routers:
        raise FileNotFoundError(
            f"Could not rebuild {inventory_path.name} because no GEANT *.startup files were found."
        )

    inventory_path.write_text("\n".join(routers) + "\n")
    print(
        f"Rebuilt {inventory_path.name} from the GEANT startup files "
        f"({len(routers)} routers)."
    )


def existing_subject_files(subject):
    return {path.resolve() for path in RESULTS_DIR.glob(f"*_{subject}.csv")}


def move_new_subject_files(subject, destination, before_files):
    destination.mkdir(parents=True, exist_ok=True)
    after_files = {path.resolve() for path in RESULTS_DIR.glob(f"*_{subject}.csv")}
    new_files = sorted(after_files - before_files)

    if not new_files:
        raise FileNotFoundError(f"No new CSV files were created for subject '{subject}'.")

    for path in new_files:
        target = destination / path.name
        shutil.move(str(path), str(target))

    print(f"Moved {len(new_files)} '{subject}' CSV files to {destination}")


def reset_lab(*, show_info=False):
    # `lclean` may fail when nothing is running; that's fine for a clean start.
    run_cmd(["kathara", "lclean"], check=False)
    run_cmd(["kathara", "lstart", "--noterminals"])
    if show_info:
        run_cmd(["kathara", "linfo"])


def run_snapshot(subject, destination):
    before_files = existing_subject_files(subject)
    run_cmd([sys.executable, str(BASE_DIR / "snapshot_main.py"), subject])
    move_new_subject_files(subject, destination, before_files)


def run_python_script(script_name, *script_args):
    run_cmd([sys.executable, str(BASE_DIR / script_name), *script_args])


def build_pbcr_cli_args(
    *,
    pbcr_max_extra_hops: int | None = None,
    pbcr_one_hop_gain: float | None = None,
    pbcr_two_hop_gain: float | None = None,
    pbcr_per_hop_gain: float | None = None,
    pbcr_hop_regret_weight: float | None = None,
) -> list[str]:
    args: list[str] = []
    if pbcr_max_extra_hops is not None:
        args.extend(["--max-extra-hops", str(pbcr_max_extra_hops)])
    if pbcr_per_hop_gain is not None:
        args.extend(["--per-hop-gain", str(pbcr_per_hop_gain)])
    else:
        if pbcr_one_hop_gain is not None:
            args.extend(["--one-hop-gain", str(pbcr_one_hop_gain)])
        if pbcr_two_hop_gain is not None:
            args.extend(["--two-hop-gain", str(pbcr_two_hop_gain)])
    if pbcr_hop_regret_weight is not None:
        args.extend(["--hop-regret-weight", str(pbcr_hop_regret_weight)])
    return args


def build_shared_candidate_snapshot(destination: Path) -> Path:
    inventory = load_router_inventory(BASE_DIR)
    ebgp_routers = inventory["ebgp"]
    v6testlist = load_test_prefixes("v6", BASE_DIR)

    print("\nCollecting shared baseline candidate-path snapshot...")
    snapshot = collect_candidate_snapshot(ebgp_routers, v6testlist, base_dir=BASE_DIR)
    save_candidate_snapshot(snapshot, destination)
    print(f"Saved shared candidate-path snapshot to {destination}")
    return destination


def build_run_name(user_supplied):
    if user_supplied:
        return user_supplied
    return datetime.now().strftime("%Y-%m-%d_%H%M%S")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run baseline, LCB, and PBCR in one GEANT experiment."
    )
    parser.add_argument(
        "--run-name",
        help="Folder name under results/N_runs/. Defaults to a timestamp.",
    )
    parser.add_argument(
        "--baseline-wait",
        type=int,
        default=120,
        help="Seconds to wait after starting a clean lab before taking/applying policies.",
    )
    parser.add_argument(
        "--policy-wait",
        type=int,
        default=90,
        help="Seconds to wait after applying a routing policy before snapshotting.",
    )
    parser.add_argument(
        "--parent-dir",
        default=str(RUNS_DIR),
        help=(
            "Directory where the run folder should be created. "
            "Defaults to results/N_runs/."
        ),
    )
    parser.add_argument(
        "--pbcr-max-extra-hops",
        type=int,
        help="Optional PBCR override for h_max.",
    )
    parser.add_argument(
        "--pbcr-one-hop-gain",
        type=float,
        help="Optional PBCR override for the +1-hop carbon-gain threshold.",
    )
    parser.add_argument(
        "--pbcr-two-hop-gain",
        type=float,
        help="Optional PBCR override for the +2-hop carbon-gain threshold.",
    )
    parser.add_argument(
        "--pbcr-per-hop-gain",
        type=float,
        help="Optional generalized PBCR rule: required carbon gain per extra hop.",
    )
    parser.add_argument(
        "--pbcr-hop-regret-weight",
        type=float,
        help="Optional PBCR override for the hop-regret weight.",
    )
    return parser.parse_args()


def execute_policy_suite(
    *,
    run_name: str | None = None,
    baseline_wait: int = 120,
    policy_wait: int = 90,
    parent_dir: Path = RUNS_DIR,
    pbcr_max_extra_hops: int | None = None,
    pbcr_one_hop_gain: float | None = None,
    pbcr_two_hop_gain: float | None = None,
    pbcr_per_hop_gain: float | None = None,
    pbcr_hop_regret_weight: float | None = None,
) -> Path:
    run_name = build_run_name(run_name)
    run_root = parent_dir / run_name

    if run_root.exists():
        raise FileExistsError(
            f"Run folder already exists: {run_root}. Choose a new --run-name."
        )

    baseline_dir = run_root / "baseline_run"
    gps_dir = run_root / "gps_run"
    pbcr_dir = run_root / "pbcr_run"
    candidate_snapshot_path = run_root / "shared_candidate_snapshot.json"
    pbcr_cli_args = build_pbcr_cli_args(
        pbcr_max_extra_hops=pbcr_max_extra_hops,
        pbcr_one_hop_gain=pbcr_one_hop_gain,
        pbcr_two_hop_gain=pbcr_two_hop_gain,
        pbcr_per_hop_gain=pbcr_per_hop_gain,
        pbcr_hop_regret_weight=pbcr_hop_regret_weight,
    )

    print(f"Creating run folder: {run_root}")
    for path in (baseline_dir, gps_dir, pbcr_dir):
        path.mkdir(parents=True, exist_ok=True)

    ensure_router_inventory()

    print("\n=== Baseline BGP ===")
    reset_lab(show_info=True)
    print(f"Waiting {baseline_wait}s for baseline convergence...")
    time.sleep(baseline_wait)
    build_shared_candidate_snapshot(candidate_snapshot_path)
    run_snapshot("baseline", baseline_dir)

    print("\n=== Low-Carb BGP (gps) ===")
    run_python_script(
        "gps_cfg_main.py",
        "--candidate-snapshot",
        str(candidate_snapshot_path),
    )
    print(f"Waiting {policy_wait}s for gps convergence...")
    time.sleep(policy_wait)
    run_snapshot("gps", gps_dir)

    print("\n=== PBCR ===")
    reset_lab(show_info=False)
    print(f"Waiting {baseline_wait}s for clean baseline convergence...")
    time.sleep(baseline_wait)
    run_python_script(
        "pbcr_cfg_main.py",
        "--candidate-snapshot",
        str(candidate_snapshot_path),
        *pbcr_cli_args,
    )
    print(f"Waiting {policy_wait}s for pbcr convergence...")
    time.sleep(policy_wait)
    run_snapshot("pbcr", pbcr_dir)

    print("\nAll three runs are complete.")
    print(f"Results saved under: {run_root}")
    print(f"- Shared candidate snapshot: {candidate_snapshot_path}")
    print(f"- {baseline_dir}")
    print(f"- {gps_dir}")
    print(f"- {pbcr_dir}")
    return run_root


def main():
    args = parse_args()
    parent_dir = Path(args.parent_dir).expanduser()
    if not parent_dir.is_absolute():
        parent_dir = (BASE_DIR / parent_dir).resolve()

    execute_policy_suite(
        run_name=args.run_name,
        baseline_wait=args.baseline_wait,
        policy_wait=args.policy_wait,
        parent_dir=parent_dir,
        pbcr_max_extra_hops=args.pbcr_max_extra_hops,
        pbcr_one_hop_gain=args.pbcr_one_hop_gain,
        pbcr_two_hop_gain=args.pbcr_two_hop_gain,
        pbcr_per_hop_gain=args.pbcr_per_hop_gain,
        pbcr_hop_regret_weight=args.pbcr_hop_regret_weight,
    )


if __name__ == "__main__":
    main()
