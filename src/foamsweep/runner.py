"""Run the OpenFOAM pipeline of every case, locally and in parallel."""

from __future__ import annotations

import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Sequence

from .case import substitute


@dataclass
class CaseResult:
    case: Path
    ok: bool
    failed_step: Optional[str] = None
    seconds: float = 0.0


@dataclass
class Runner:
    """Runs a list of shell steps (``blockMesh``, ``simpleFoam``...) inside each case.

    Each step's output goes to ``<case>/logs/<n>_<step>.log``. A case stops at its
    first failing step; other cases keep running. ``dry_run`` only writes the plan.
    Steps may contain ``{{param}}`` placeholders, filled from the case's
    ``foamsweep.json``.
    """

    steps: Sequence[str]
    jobs: int = 1
    dry_run: bool = False
    timeout: Optional[float] = None
    on_done: Optional[Callable[[CaseResult], None]] = field(default=None, repr=False)

    def run_case(self, case: Path) -> CaseResult:
        case = Path(case)
        logs = case / "logs"
        logs.mkdir(exist_ok=True)
        start = time.time()
        params_file = case / "foamsweep.json"
        params = json.loads(params_file.read_text()) if params_file.exists() else {}
        steps = [substitute(s, params) for s in self.steps]
        if self.dry_run:
            (logs / "plan.txt").write_text("\n".join(steps) + "\n", encoding="utf-8")
            return CaseResult(case, True, None, 0.0)

        for i, step in enumerate(steps, 1):
            tag = step.split()[0].replace("/", "_")
            log = logs / f"{i:02d}_{tag}.log"
            with log.open("w", encoding="utf-8") as fh:
                try:
                    proc = subprocess.run(step, shell=True, cwd=case, stdout=fh,
                                          stderr=subprocess.STDOUT, timeout=self.timeout)
                    code = proc.returncode
                except subprocess.TimeoutExpired:
                    fh.write(f"\n[foamsweep] timeout after {self.timeout}s\n")
                    code = -1
            if code != 0:
                return CaseResult(case, False, step, time.time() - start)
        return CaseResult(case, True, None, time.time() - start)

    def run(self, cases: Sequence[Path]) -> List[CaseResult]:
        results: List[CaseResult] = []
        with ThreadPoolExecutor(max_workers=max(1, self.jobs)) as pool:
            futures = {pool.submit(self.run_case, c): c for c in cases}
            for fut in as_completed(futures):
                res = fut.result()
                results.append(res)
                if self.on_done:
                    self.on_done(res)
        results.sort(key=lambda r: str(r.case))
        return results


def write_status(study_dir: Path, results: Sequence[CaseResult]) -> Path:
    out = Path(study_dir) / "status.json"
    out.write_text(json.dumps([
        {"case": r.case.name, "ok": r.ok, "failed_step": r.failed_step,
         "seconds": round(r.seconds, 2)} for r in results
    ], indent=2), encoding="utf-8")
    return out
