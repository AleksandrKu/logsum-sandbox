## Provenance

### Tool and model
- **AI client:** Claude Code (CLI).
- **Model:** Sonnet 5.5, model ID `claude-sonnet-5-5`. This is the ID stated in the session's system prompt. I can't verify it independently.

### Context loaded
- **Repository rules:** the global `~/.claude/CLAUDE.md` and the project `CLAUDE.md`. The project rules include Python 3.11 stdlib only, Ruff, Pytest, ask before adding dependencies, synthetic data only, and never overwrite `spec.md` after sign-off without asking.
- **Specification:** `spec.md`, read in full.
- **Source files:** `src/logsum.py`, read in full (156 lines before the change).
- **Test files:** `tests/test_logsum.py` was **not read in full**. I read lines 1–60 (helpers), the function-name index, and lines 530–555 (usage-error tests). I also grepped it for `min.count`/`--min`, which found nothing before my edit.
- **Other context:**
  - `.github/workflows/ci.yml` (read only; CI runs `ruff check .` and `pytest -v` on Python 3.11).
  - The first 20 lines of `test-notes.md`.
  - `git status` and the recent commits supplied by the harness.
  - The `refactor-notes.md` excerpt supplied by the IDE. I did not use it for this change. It is the only source of the "128 passed" baseline.
- **Not read:** `data/`, other notes files, and the git history beyond the snapshot.

### Task scope
- **Approved requirements:**
  - Add the optional flag `--min-count N`.
  - N must be a positive integer.
  - Zero, negative, and non-integer values are rejected with exit code 2.
  - Filtering happens after aggregation.
  - Groups with count equal to N are included.
  - If no groups match, the output is the CSV header only.
  - Behaviour is unchanged when the flag is omitted.
  - Backward-compatibility regression tests are added.
  - `spec.md` may be updated for this feature only.
- **Explicit boundaries:**
  - Only `src/logsum.py`, `spec.md`, and `tests/test_logsum.py` may be modified.
  - No new dependencies.
  - No unrelated refactoring.
  - No CI changes.
  - No weakening of existing tests.
  - Minimal diff.
  - No commit or push.

### Files changed
| File | Description | Reason |
|---|---|---|
| `src/logsum.py` (+16) | Adds a `positive_int` argparse type, a `--min-count` argument (default 1), and one filter line in `main()` between `summarise()` and `write_summary()`. | This implements the feature. Using an `argparse` type function gives exit 2 for invalid values through the existing usage-error path. |
| `spec.md` (+8/−3) | Updates the invocation line, adds a CLI table row and a behaviour paragraph, adds invalid `--min-count` values to the exit-2 row, narrows "filtering" in Out of scope, and adds a dated amendment note under "Signed off". | The signed-off spec said "No other flags exist" and listed filtering as out of scope. The edit was explicitly approved. |
| `tests/test_logsum.py` (+136, 0 deleted) | Appends 22 tests: backward-compatibility, filtering, boundary, and invalid-value tests. | These cover the new behaviour and guard against regressions. No existing test was edited. |

### Plan deviations
- The behaviour paragraph is in the CLI section of `spec.md`. The plan said "one sentence in Edge cases/Outputs".
- The plan had a final `git diff -- .github pyproject.toml` check. I did not run it. `git status -s` showed only the three allowed files instead.
- The plan's manual `cmp` checks and `pytest -k min_count` were not run. The equivalent checks exist as tests, and the full suite was run.
- I added invalid-value test inputs the plan did not list (`1e3`, `0x2`, a single space).
- All other behaviour follows the approved plan and the human decisions below.

### Human decisions
- Approved the plan and its sections.
- Allowed a minimal amendment of the signed-off `spec.md` for this feature only.
- Chose to reject values below 1 with exit 2 (zero, negative, and non-integer values).
- Required filtering after aggregation, an inclusive boundary, a header-only output when nothing matches, and unchanged default behaviour.
- Required regression tests, and that nothing be committed or pushed.

### Verification
| Command | Result |
|---|---|
| `.venv/bin/ruff check .` | `All checks passed!` |
| `.venv/bin/pytest -q` | 150 passed |
| `.venv/bin/pytest -v` (run twice) | 150 passed, 0 failed. The count of `PASSED` lines was 150. |
| `git status -s` / `git diff --stat` | Only the three allowed files were modified. `git diff -U0` on the tests shows no deleted lines. |

- **Passed:** 150. **Failed:** 0. **Skipped:** none reported.
- Of the 150, 22 are new, assuming the earlier 128 count. The 128 comes from `refactor-notes.md`. I did not run the suite before my change, so the baseline is **unverified**.

### Untested items
- **Not verified:**
  - The new tests have not been checked to fail when the filter line is removed (no mutation check).
  - CI was not run. Only the local `.venv` was used.
  - The Python version inside `.venv` was not checked, so 3.11 is **unconfirmed**.
  - No platform other than macOS was tried.
- **Known limitation:** `int()` also accepts `+2`, `1_0`, and Unicode digits. The spec says "decimal integer", so these would be accepted but are not covered by a test. An ASCII-digits check would close this gap.
- **Remaining risks:**
  - `argparse` prefix matching means `--min` now resolves to `--min-count`. This is unverified.
  - I did not read most of the existing test file, so a collision with an existing test I didn't see is unlikely but not ruled out. The full suite passed.
  - The code and tests were written in one session, and no separate review pass has been done.
