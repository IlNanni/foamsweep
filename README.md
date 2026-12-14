# foamsweep

**Parametric OpenFOAM studies without the shell-script spaghetti.**

Most student teams and small labs that use OpenFOAM run design studies the same way:
copy a case folder by hand, edit a few numbers in `blockMeshDict` or `0/U`, launch it,
repeat, then paste force coefficients into a spreadsheet. It is slow, error-prone and
nobody can reproduce it a month later.

`foamsweep` turns that into one YAML file and four commands:

```bash
foamsweep plan    sweep.yaml          # one case per design point, from a template
foamsweep run     sweep.yaml -j 4     # mesh + solve every case, logs per step
foamsweep collect sweep.yaml          # summary.csv: parameters + averaged Cl, Cd, L/D
foamsweep pareto  sweep.yaml          # non-dominated designs (e.g. downforce vs drag)
```

> Status: **early alpha (v0.1)**. The core loop works and is tested; it has not yet
> been used on a large production study. Feedback and issues are very welcome.

## Install

```bash
pip install foamsweep            # once published; for now:
pip install git+https://github.com/IlNanni/foamsweep
```

You need a working OpenFOAM installation (ESI `v2xxx` or Foundation) on the machine
that runs the cases. `foamsweep` itself is pure Python and never calls OpenFOAM
directly: it runs whatever commands you list in `steps`.

## How it works

1. **Template case.** Take a case that already runs and replace the values you want
   to vary with placeholders, e.g. in `system/blockMeshDict` or a transform dict:

   ```
   angleOfAttack  {{aoa_deg}};
   ```

2. **Sweep file.**

   ```yaml
   template: template_case
   study_dir: study

   parameters:
     aoa_deg: {range: [-2, 12]}        # continuous
     gap_mm:  {values: [8, 10, 12]}    # discrete

   sampling:
     method: lhs        # or: grid (with points_per_range)
     n: 24
     seed: 42

   steps:
     - blockMesh
     - snappyHexMesh -overwrite
     - simpleFoam

   objectives:          # used by `foamsweep pareto`
     Cl: min            # downforce = negative lift
     Cd: min
   ```

3. **Results.** Each case keeps its parameters in `foamsweep.json` and its logs in
   `logs/`. `collect` reads the `forceCoeffs` function-object output
   (`postProcessing/forceCoeffs/<time>/coefficient.dat`, restarts handled), averages
   the last N iterations and reports the relative standard deviation as a quick
   convergence check. Failed or missing runs stay in the table with their status, so
   nothing disappears silently.

See [`examples/front_wing`](examples/front_wing) for a full sweep file.

## Python API

```python
from foamsweep import ParameterSpace, render_case, Runner, summarize, pareto_front

space = ParameterSpace.from_dict({"aoa_deg": {"range": [0, 10]}})
for i, p in enumerate(space.lhs(16, seed=0)):
    render_case("template_case", f"study/case_{i:04d}", p)
```

## Roadmap

- [ ] SLURM / cluster submission backend (EPFL SCITAS and similar)
- [ ] `foamDictionary`-based edits as an alternative to placeholders
- [ ] Automatic convergence detection from residuals
- [ ] Plots: polar curves and Pareto front (`pip install foamsweep[plot]`)
- [ ] Surrogate model + adaptive sampling for expensive studies
- [ ] Ready-made templates: 2D multi-element airfoil, 3D wing in ground effect

## Contributing

Issues and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
