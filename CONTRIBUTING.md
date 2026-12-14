# Contributing to foamsweep

Thanks for wanting to help. Bug reports from real studies are the most useful thing
right now: if foamsweep breaks on your case, open an issue with your sweep file and,
if you can, a stripped-down template case.

## Development setup

```bash
git clone https://github.com/IlNanni/foamsweep
cd foamsweep
pip install -e ".[dev]"
pytest
ruff check src tests
```

The test suite does not need OpenFOAM: the solver steps are replaced by small shell
commands that drop a sample `coefficient.dat` in place.

## Pull requests

- One topic per PR, with a test for any behaviour change.
- Keep the core dependency-light (numpy, pandas, pyyaml).
- Good first issues are labelled `good first issue`.
