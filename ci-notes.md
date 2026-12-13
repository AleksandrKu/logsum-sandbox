# CI notes

## CI configuration
- Workflow file: `.github/workflows/ci.yml` (27 lines).
- Runs on GitHub Actions, on an Ubuntu runner (`ubuntu-latest`).
- Uses Python 3.11 through `actions/setup-python`.
- Permissions are minimal: `contents: read`. No secrets, no Docker.
- Ruff and pytest are installed with pip. They are not pinned to a version.

## Trigger conditions
- Every `push`.
- Every `pull_request`.

## Automated checks
1. `ruff check .` (lint)
2. `pytest -v` (tests)

The steps run in this order. If lint fails, the test step is skipped.

## Failed pipeline
- Commit `84f70b1` failed at the **Lint** step with exit code 1.
- Ruff reported 5 errors. The test step never ran.

## Root cause
Classification: **linting issue**. The tests were fine. The code broke Ruff's rules:

| File | Rule | Problem |
|---|---|---|
| `src/logsum.py` | UP017 | `timezone.utc` should be `datetime.UTC` |
| `tests/test_logsum.py` | PLW1510 | `subprocess.run` had no explicit `check=` |
| `tests/test_logsum.py` | RUF059 (3 times) | Unpacked variable `out` was never used |

I had not run Ruff locally before the first push. It was not installed in the project environment.

## Fix applied
Commit `519cc99`, only in `src/logsum.py` and `tests/test_logsum.py`:
- `timezone.utc` replaced with `UTC`.
- `check=False` added to `subprocess.run`. Behaviour is the same.
- `out` renamed to `_out` in 3 places.

No test was removed or weakened. No lint rule was changed. CI checks and `spec.md` were not touched.

## Final result
- Local, before pushing: `ruff check .` passed and `pytest -v` showed 128 passed.
- On GitHub, the runs for `519cc99` finished with conclusion `success`.

## CI evidence
Failed runs (commit `84f70b1`):
- https://github.com/AleksandrKu/logsum-sandbox/actions/runs/49146239913
- https://github.com/AleksandrKu/logsum-sandbox/actions/runs/49146304048

Passing runs (commit `519cc99`):
- https://github.com/AleksandrKu/logsum-sandbox/actions/runs/49147023332
- https://github.com/AleksandrKu/logsum-sandbox/actions/runs/49147027674
