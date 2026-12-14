"""foamsweep: parametric OpenFOAM studies without the shell-script spaghetti."""

from .analysis import pareto_front, summarize
from .case import render_case
from .params import ParameterSpace
from .results import read_force_coeffs
from .runner import Runner

__all__ = [
    "ParameterSpace",
    "render_case",
    "Runner",
    "read_force_coeffs",
    "summarize",
    "pareto_front",
]

__version__ = "0.1.0"
