"""Definition and sampling of the parameter space of a study."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np


@dataclass
class ParameterSpace:
    """A set of named parameters, each either a list of values or a [min, max] range.

    Example (YAML)::

        parameters:
          aoa_deg: {range: [-2, 12]}
          gap_mm:  {values: [8, 10, 12, 14]}
    """

    ranges: Dict[str, tuple] = field(default_factory=dict)
    values: Dict[str, List[float]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, spec: Dict[str, dict]) -> "ParameterSpace":
        space = cls()
        for name, item in spec.items():
            if not isinstance(item, dict):
                raise ValueError(f"parameter '{name}' must be a mapping with 'range' or 'values'")
            if "values" in item:
                vals = list(item["values"])
                if not vals:
                    raise ValueError(f"parameter '{name}' has an empty 'values' list")
                space.values[name] = vals
            elif "range" in item:
                lo, hi = item["range"]
                if hi <= lo:
                    raise ValueError(f"parameter '{name}': range max must be > min")
                space.ranges[name] = (float(lo), float(hi))
            else:
                raise ValueError(f"parameter '{name}' needs 'range' or 'values'")
        return space

    @property
    def names(self) -> List[str]:
        return list(self.values) + list(self.ranges)

    def grid(self, points_per_range: int = 5) -> List[Dict[str, float]]:
        """Full-factorial grid. Ranges are discretised with ``points_per_range`` points."""
        axes: Dict[str, Sequence[float]] = dict(self.values)
        for name, (lo, hi) in self.ranges.items():
            axes[name] = np.linspace(lo, hi, points_per_range).tolist()
        names = list(axes)
        return [dict(zip(names, combo, strict=True)) for combo in itertools.product(*axes.values())]

    def lhs(self, n: int, seed: Optional[int] = None) -> List[Dict[str, float]]:
        """Latin hypercube sample of ``n`` points.

        Continuous ranges are stratified; discrete ``values`` are drawn with the same
        stratification and mapped to the nearest list index.
        """
        if n < 1:
            raise ValueError("n must be >= 1")
        rng = np.random.default_rng(seed)
        names = self.names
        # one stratified, shuffled column per parameter, values in [0, 1)
        u = (rng.permuted(np.tile(np.arange(n), (len(names), 1)), axis=1).T
             + rng.random((n, len(names)))) / n
        samples = []
        for row in u:
            point = {}
            for j, name in enumerate(names):
                if name in self.values:
                    vals = self.values[name]
                    point[name] = vals[min(int(row[j] * len(vals)), len(vals) - 1)]
                else:
                    lo, hi = self.ranges[name]
                    point[name] = float(lo + row[j] * (hi - lo))
            samples.append(point)
        return samples
