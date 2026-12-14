"""Command line interface: ``foamsweep {plan,run,collect,pareto}``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

import yaml

from .analysis import pareto_front, summarize
from .case import case_name, render_case
from .params import ParameterSpace
from .runner import Runner, write_status


def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for key in ("template", "study_dir", "parameters", "steps"):
        if key not in cfg:
            raise SystemExit(f"config is missing '{key}'")
    base = Path(path).parent
    cfg["template"] = (base / cfg["template"]).resolve()
    cfg["study_dir"] = (base / cfg["study_dir"]).resolve()
    return cfg


def design_points(cfg: dict) -> List[dict]:
    space = ParameterSpace.from_dict(cfg["parameters"])
    sampling = cfg.get("sampling", {"method": "grid"})
    method = sampling.get("method", "grid")
    if method == "grid":
        return space.grid(sampling.get("points_per_range", 5))
    if method == "lhs":
        return space.lhs(sampling["n"], seed=sampling.get("seed"))
    raise SystemExit(f"unknown sampling method '{method}' (use grid or lhs)")


def cmd_plan(cfg: dict, args) -> int:
    points = design_points(cfg)
    study = cfg["study_dir"]
    study.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(points):
        render_case(cfg["template"], study / case_name(i), p, overwrite=args.overwrite)
    print(f"{len(points)} cases written to {study}")
    return 0


def cmd_run(cfg: dict, args) -> int:
    study = cfg["study_dir"]
    cases = sorted(study.glob("case_*"))
    if not cases:
        print("no cases found, run 'foamsweep plan' first", file=sys.stderr)
        return 1

    def report(res):
        mark = "ok " if res.ok else "FAIL"
        extra = f" at '{res.failed_step}'" if res.failed_step else ""
        print(f"[{mark}] {res.case.name} ({res.seconds:.0f}s){extra}", flush=True)

    runner = Runner(cfg["steps"], jobs=args.jobs, dry_run=args.dry_run,
                    timeout=cfg.get("timeout_s"), on_done=report)
    results = runner.run(cases)
    write_status(study, results)
    failed = sum(not r.ok for r in results)
    print(f"done: {len(results) - failed} ok, {failed} failed")
    return 1 if failed else 0


def cmd_collect(cfg: dict, args) -> int:
    df = summarize(cfg["study_dir"], window=args.window)
    out = cfg["study_dir"] / "summary.csv"
    df.to_csv(out, index=False)
    print(df.to_string(index=False))
    print(f"\nwritten {out}")
    return 0


def cmd_pareto(cfg: dict, args) -> int:
    df = summarize(cfg["study_dir"], window=args.window)
    objectives = cfg.get("objectives", {"Cl": "min", "Cd": "min"})
    names = list(objectives)
    front = pareto_front(df, names, [objectives[n] == "max" for n in names])
    out = cfg["study_dir"] / "pareto.csv"
    front.to_csv(out, index=False)
    print(front.to_string(index=False))
    print(f"\n{len(front)} non-dominated cases, written {out}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="foamsweep", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("plan", help="generate one case per design point")
    p.add_argument("config")
    p.add_argument("--overwrite", action="store_true")

    p = sub.add_parser("run", help="run the pipeline steps in every case")
    p.add_argument("config")
    p.add_argument("-j", "--jobs", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")

    for name, help_ in (("collect", "build summary.csv"), ("pareto", "find non-dominated cases")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("config")
        p.add_argument("--window", type=int, default=100,
                       help="iterations averaged at the end of each run")

    args = parser.parse_args(argv)
    cfg = load_config(Path(args.config))
    return {"plan": cmd_plan, "run": cmd_run, "collect": cmd_collect,
            "pareto": cmd_pareto}[args.command](cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())
