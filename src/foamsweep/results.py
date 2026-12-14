"""Read OpenFOAM ``forceCoeffs`` function-object output."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

CANDIDATE_FILES = ("coefficient.dat", "forceCoeffs.dat")


def find_coeff_file(case: Path, function_name: str = "forceCoeffs") -> Optional[Path]:
    """Return the newest coefficient file of ``function_name`` in ``case``, if any.

    Handles restarts: when several time directories exist under
    ``postProcessing/<function_name>/``, the one with the largest start time wins.
    """
    base = Path(case) / "postProcessing" / function_name
    if not base.is_dir():
        return None
    time_dirs = sorted((d for d in base.iterdir() if d.is_dir()), key=_time_key)
    for d in reversed(time_dirs):
        for name in CANDIDATE_FILES:
            if (d / name).is_file():
                return d / name
    return None


def _time_key(path: Path) -> float:
    try:
        return float(path.name)
    except ValueError:
        return float("-inf")


def _parse_header(lines: List[str]) -> Optional[List[str]]:
    header = None
    for line in lines:
        if not line.startswith("#"):
            break
        tokens = line.lstrip("#").split()
        if tokens and tokens[0] == "Time":
            header = tokens
    return header


def read_force_coeffs(path: Path) -> pd.DataFrame:
    """Parse a ``coefficient.dat`` / ``forceCoeffs.dat`` file into a DataFrame.

    Column names come from the last ``# Time ...`` comment line, so files from both
    the old (``forceCoeffs.dat``) and the current (``coefficient.dat``) OpenFOAM
    layouts work.
    """
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    header = _parse_header(lines)
    if header is None:
        raise ValueError(f"no '# Time ...' header found in {path}")
    rows = [line.split() for line in lines if line.strip() and not line.startswith("#")]
    rows = [r for r in rows if len(r) == len(header)]
    if not rows:
        raise ValueError(f"no data rows in {path}")
    df = pd.DataFrame(rows, columns=header).apply(pd.to_numeric, errors="coerce")
    return df.dropna(how="all")


def converged_mean(df: pd.DataFrame, window: int = 100,
                   columns=("Cd", "Cl", "CmPitch")) -> Dict[str, float]:
    """Mean of the last ``window`` iterations plus relative std as a convergence hint."""
    tail = df.tail(window)
    out: Dict[str, float] = {}
    for col in columns:
        if col in tail:
            mean = float(tail[col].mean())
            out[col] = mean
            std = float(tail[col].std(ddof=0))
            out[f"{col}_relstd"] = std / abs(mean) if mean else float("nan")
    return out
