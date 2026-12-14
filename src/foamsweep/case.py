"""Turn a template OpenFOAM case into one concrete case per design point."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Dict, Iterable

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

# Directories never copied from the template (results of earlier runs).
SKIP_DIRS = {"postProcessing", "processor0", "logs"}
TEXT_SUFFIX_BLACKLIST = {".stl", ".obj", ".gz", ".png", ".jpg", ".vtk", ".vtp"}


class MissingParameterError(KeyError):
    pass


def substitute(text: str, params: Dict[str, float]) -> str:
    """Replace ``{{name}}`` placeholders. Unknown names raise ``MissingParameterError``."""

    def repl(match: re.Match) -> str:
        name = match.group(1)
        if name not in params:
            raise MissingParameterError(name)
        return format_value(params[name])

    return PLACEHOLDER.sub(repl, text)


def format_value(value) -> str:
    if isinstance(value, float):
        return repr(round(value, 10))
    return str(value)


def case_name(index: int, width: int = 4) -> str:
    return f"case_{index:0{width}d}"


def _is_text(path: Path) -> bool:
    if path.suffix.lower() in TEXT_SUFFIX_BLACKLIST:
        return False
    try:
        path.read_text(encoding="utf-8")
        return True
    except (UnicodeDecodeError, OSError):
        return False


def render_case(template: Path, dest: Path, params: Dict[str, float],
                overwrite: bool = False) -> Path:
    """Copy ``template`` to ``dest`` and fill every ``{{param}}`` placeholder.

    Binary files (geometry, images) are copied untouched. The parameters are also
    written to ``dest/foamsweep.json`` so every case directory is self-describing.
    """
    template, dest = Path(template), Path(dest)
    if not template.is_dir():
        raise FileNotFoundError(f"template case not found: {template}")
    if dest.exists():
        if not overwrite:
            raise FileExistsError(f"{dest} already exists (use overwrite=True)")
        shutil.rmtree(dest)

    shutil.copytree(template, dest, ignore=shutil.ignore_patterns(*SKIP_DIRS))
    for path in _iter_files(dest):
        if _is_text(path):
            original = path.read_text(encoding="utf-8")
            if PLACEHOLDER.search(original):
                path.write_text(substitute(original, params), encoding="utf-8")

    (dest / "foamsweep.json").write_text(json.dumps(params, indent=2), encoding="utf-8")
    return dest


def _iter_files(root: Path) -> Iterable[Path]:
    return (p for p in root.rglob("*") if p.is_file())
