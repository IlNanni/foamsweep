"""Collect every case of a study into one table and find the trade-off front."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Sequence

import numpy as np
import pandas as pd

from .results import converged_mean, find_coeff_file, read_force_coeffs


def summarize(study_dir: Path, window: int = 100,
              function_name: str = "forceCoeffs") -> pd.DataFrame:
    """One row per case: its parameters, averaged coefficients and L/D.

    Cases with no coefficient file are kept with ``status = 'missing'`` so failed
    runs stay visible instead of silently disappearing from the table.
    """
    rows = []
    for case in sorted(Path(study_dir).glob("case_*")):
        params_file = case / "foamsweep.json"
        params: Dict = json.loads(params_file.read_text()) if params_file.exists() else {}
        row = {"case": case.name, **params}
        coeff = find_coeff_file(case, function_name)
        if coeff is None:
            row["status"] = "missing"
        else:
            try:
                row.update(converged_mean(read_force_coeffs(coeff), window))
                row["status"] = "ok"
            except ValueError:
                row["status"] = "unreadable"
        rows.append(row)
    df = pd.DataFrame(rows)
    if {"Cl", "Cd"} <= set(df.columns):
        # In motorsport the wing makes downforce, so Cl is usually negative:
        # efficiency is |Cl| / Cd.
        df["L_over_D"] = df["Cl"].abs() / df["Cd"]
    return df


def pareto_front(df: pd.DataFrame, objectives: Sequence[str],
                 maximize: Sequence[bool]) -> pd.DataFrame:
    """Rows of ``df`` not dominated by any other row on ``objectives``."""
    if len(objectives) != len(maximize):
        raise ValueError("objectives and maximize must have the same length")
    data = df.dropna(subset=list(objectives))
    if data.empty:
        return data
    pts = data[list(objectives)].to_numpy(dtype=float)
    signs = np.where(np.asarray(maximize), -1.0, 1.0)  # turn everything into minimisation
    pts = pts * signs
    keep = np.ones(len(pts), dtype=bool)
    for i in range(len(pts)):
        if not keep[i]:
            continue
        dominated = np.all(pts <= pts[i], axis=1) & np.any(pts < pts[i], axis=1)
        if dominated.any():
            keep[i] = False
    return data[keep]
