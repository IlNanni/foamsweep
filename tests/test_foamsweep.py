import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from foamsweep import (
    ParameterSpace,
    Runner,
    pareto_front,
    read_force_coeffs,
    render_case,
    summarize,
)
from foamsweep.case import MissingParameterError, substitute
from foamsweep.cli import main
from foamsweep.results import converged_mean, find_coeff_file

DATA = Path(__file__).parent / "data"


# ---------- parameters ----------

def test_grid_size_and_bounds():
    space = ParameterSpace.from_dict({"aoa": {"range": [0, 10]}, "gap": {"values": [8, 12]}})
    pts = space.grid(points_per_range=3)
    assert len(pts) == 6
    assert {p["aoa"] for p in pts} == {0.0, 5.0, 10.0}


def test_lhs_is_stratified_and_reproducible():
    space = ParameterSpace.from_dict({"aoa": {"range": [0, 10]}})
    a = space.lhs(10, seed=1)
    assert a == space.lhs(10, seed=1)
    bins = sorted(int(p["aoa"]) for p in a)  # one sample per unit-wide stratum
    assert bins == list(range(10))


def test_bad_parameter_spec():
    with pytest.raises(ValueError):
        ParameterSpace.from_dict({"aoa": {"range": [5, 1]}})
    with pytest.raises(ValueError):
        ParameterSpace.from_dict({"aoa": {}})


# ---------- case rendering ----------

def test_substitute():
    assert substitute("angle {{ aoa }};", {"aoa": 4.5}) == "angle 4.5;"
    with pytest.raises(MissingParameterError):
        substitute("{{missing}}", {})


def test_render_case(tmp_path):
    tpl = tmp_path / "tpl"
    (tpl / "system").mkdir(parents=True)
    (tpl / "system" / "controlDict").write_text("endTime {{iters}};\n")
    (tpl / "postProcessing").mkdir()  # must not be copied
    (tpl / "wing.stl").write_bytes(b"\x00\xff{{iters}}")  # binary, untouched

    out = render_case(tpl, tmp_path / "case_0000", {"iters": 500})
    assert (out / "system" / "controlDict").read_text() == "endTime 500;\n"
    assert not (out / "postProcessing").exists()
    assert (out / "wing.stl").read_bytes() == b"\x00\xff{{iters}}"
    assert json.loads((out / "foamsweep.json").read_text()) == {"iters": 500}

    with pytest.raises(FileExistsError):
        render_case(tpl, out, {"iters": 1})


# ---------- results ----------

def test_read_force_coeffs():
    df = read_force_coeffs(DATA / "coefficient.dat")
    assert list(df.columns[:5]) == ["Time", "Cd", "Cd(f)", "Cd(r)", "Cl"]
    assert len(df) == 4
    m = converged_mean(df, window=2)
    assert m["Cd"] == pytest.approx(0.25)
    assert m["Cl"] == pytest.approx(-2.0)
    assert m["Cd_relstd"] == pytest.approx(0.0)


def _fake_case(study, name, params, coeff_file=True, start_time="0"):
    case = study / name
    case.mkdir(parents=True)
    (case / "foamsweep.json").write_text(json.dumps(params))
    if coeff_file:
        d = case / "postProcessing" / "forceCoeffs" / start_time
        d.mkdir(parents=True)
        shutil.copy(DATA / "coefficient.dat", d / "coefficient.dat")
    return case


def test_find_coeff_file_prefers_latest_restart(tmp_path):
    case = _fake_case(tmp_path, "case_0000", {}, start_time="0")
    later = case / "postProcessing" / "forceCoeffs" / "500"
    later.mkdir()
    shutil.copy(DATA / "coefficient.dat", later / "coefficient.dat")
    assert find_coeff_file(case).parent.name == "500"


def test_summarize_keeps_missing_cases(tmp_path):
    _fake_case(tmp_path, "case_0000", {"aoa": 2.0})
    _fake_case(tmp_path, "case_0001", {"aoa": 4.0}, coeff_file=False)
    df = summarize(tmp_path, window=2)
    assert list(df["status"]) == ["ok", "missing"]
    assert df.loc[0, "L_over_D"] == pytest.approx(8.0)


# ---------- pareto ----------

def test_pareto_front():
    df = pd.DataFrame({"downforce": [1, 2, 3, 2], "drag": [1, 1, 3, 2]})
    front = pareto_front(df, ["downforce", "drag"], [True, False])
    assert sorted(front.index.tolist()) == [1, 2]


# ---------- runner + cli ----------

def test_runner_stops_at_failing_step(tmp_path):
    case = tmp_path / "case_0000"
    case.mkdir()
    res = Runner(["true", "false", "touch never"]).run_case(case)
    assert not res.ok and res.failed_step == "false"
    assert not (case / "never").exists()


def test_cli_end_to_end(tmp_path, capsys):
    tpl = tmp_path / "template"
    (tpl / "system").mkdir(parents=True)
    (tpl / "system" / "controlDict").write_text("aoa {{aoa}};\n")
    pp = "postProcessing/forceCoeffs/0"
    cfg = {
        "template": "template",
        "study_dir": "study",
        "parameters": {"aoa": {"values": [0, 5]}},
        # stand-in for blockMesh/simpleFoam: drop a coefficient file in place
        "steps": [f"mkdir -p {pp} && cp {DATA / 'coefficient.dat'} {pp}/"],
    }
    import yaml
    (tmp_path / "sweep.yaml").write_text(yaml.safe_dump(cfg))
    cfg_path = str(tmp_path / "sweep.yaml")

    assert main(["plan", cfg_path]) == 0
    assert main(["run", cfg_path, "-j", "2"]) == 0
    assert main(["collect", cfg_path, "--window", "2"]) == 0
    summary = pd.read_csv(tmp_path / "study" / "summary.csv")
    assert len(summary) == 2 and (summary["status"] == "ok").all()
    assert main(["pareto", cfg_path, "--window", "2"]) == 0


def test_runner_fills_step_placeholders(tmp_path):
    case = tmp_path / "case_0000"
    case.mkdir()
    (case / "foamsweep.json").write_text(json.dumps({"aoa": 3.5}))
    assert Runner(["echo {{aoa}} > out.txt"]).run_case(case).ok
    assert (case / "out.txt").read_text().strip() == "3.5"
