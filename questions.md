# Kata 5.8: code questions with citations

Method: every claim is tied to a `file:line` I read in this session. Line numbers come from numbered file reads, not from memory. Source code is the primary evidence. Tests and `spec.md` are supporting evidence only. No source, test or config file was modified.

Commands I ran, for evidence only (they change no tracked file):
- `.venv/bin/ruff check .` returned `All checks passed!` (ruff 0.17.7).
- `.venv/bin/python -m pytest -v -q` returned `128 passed in 9.03s` (Python 3.14.6).
- `git status --short` was empty afterwards.

---

## Question 1: Where is the grouping rule implemented?

### Files read
- `src/logsum.py` (whole file)
- `spec.md` (whole file)
- `tests/test_logsum.py` (whole file)
- `data/sample_events.csv`, `data/summary.csv` (worked-example data)
- `CLAUDE.md` (project instructions, given in context)

### Answer
The rule lives in one place: the `summarise()` function in `src/logsum.py`. For each valid record it builds a key from three normalised strings: level, service and message. Records with equal keys go into the same dictionary entry. The entry holds a count and the earliest and latest timestamp.

The timestamp is not part of the key. It is used only to reject unparsable rows before grouping and to update first/last. `main()` calls `summarise()`. `write_summary()` then writes one output row per dictionary entry.

`spec.md` states the same rule as the intended behaviour. The code matches it as far as I could read.

### Evidence

| Citation | What it proves |
|---|---|
| `src/logsum.py:82-86` | `summarise` is the grouping function. Its docstring says it groups records by normalised `(level, service, message)`. |
| `src/logsum.py:87` | `groups = {}` is the store. Each key is one group. |
| `src/logsum.py:93-96` | A row with an unparsable timestamp is skipped (`continue`) and never reaches the grouping step. |
| `src/logsum.py:97-99` | The three key parts are normalised here: level is trimmed, upper-cased, and falls back to `UNKNOWN`. Service is trimmed and lower-cased. Message has whitespace runs collapsed. |
| `src/logsum.py:100` | **The grouping rule itself.** The key is the tuple `(level, service, message)`. The value is `[0, instant, instant]`. |
| `src/logsum.py:101-103` | The group count goes up by one, and first/last are updated with `min`/`max` of the instant. |
| `src/logsum.py:142` | `main()` calls `summarise(records, columns)`. |
| `src/logsum.py:108, 113-116` | `write_summary` turns each group into exactly one output row. It sorts by count descending, then by the key parts. |
| `spec.md:85-86` | The spec's grouping rule: key is `(level, service, message)` of normalised values, the timestamp is not part of the key, and each group gives one output row. |
| `tests/test_logsum.py:97-114` | A test where the key parts differ in message, service and level and gives separate groups. A same-key row on another day still joins its group (`INFO,db,Connected` count `"2"`). The test also asserts 4 output rows. |
| `tests/test_logsum.py:73-94` | The spec's worked example produces the expected `summary.csv`. |
| `data/sample_events.csv:2-3,7` and `data/summary.csv:2` | Three input rows with different case/spacing collapse into `ERROR,api,Timeout on /login,3,...`. |

Snippet (`src/logsum.py:97-103`):

```python
level = row[columns["level"]].strip().upper() or "UNKNOWN"
service = row[columns["service"]].strip().lower()
message = " ".join(row[columns["message"]].split())
group = groups.setdefault((level, service, message), [0, instant, instant])
group[0] += 1
group[1] = min(group[1], instant)
group[2] = max(group[2], instant)
```

- Lines 97-99 prove how each key part is normalised.
- Line 100 proves the key has exactly three parts and that `instant` is only a value in the group record.
- Line 101 proves the count increments per record.
- Lines 102-103 prove first/last are compared as datetime instants, not as text.

### Unverified items
- I did not trace every `str.strip()` and `str.split()` edge case against the spec's wording ("any character for which `str.isspace()` is true", `spec.md:76`). I did not run code to confirm that both treat exactly the same characters. The tests at `tests/test_logsum.py:213-223` pass, but they use only a few whitespace characters.
- The test file claims to be written from the spec alone (`tests/test_logsum.py:3`, `test-notes.md:9-14`). I read those statements, but I cannot prove how the tests were written.
- `spec.md:177` says the tool is run as `python -m logsum` with "the package located under `src/`". The code is a single module, `src/logsum.py`, not a package directory. The tests run it with `-m logsum` and pass, so it works for them. I did not check any other way of invoking it.

---

## Question 2: How is a missing level handled?

### Files read
- `src/logsum.py` (whole file)
- `spec.md` (whole file)
- `tests/test_logsum.py` (whole file)
- `data/sample_events.csv`, `data/summary.csv`

### Answer
In the data, "missing level" means a row whose `level` field is empty or whitespace-only. The row is **kept**, and its level becomes the string `UNKNOWN`. No error and no skipped-row message is produced.

This happens in one expression: the level is trimmed, upper-cased, and replaced with `UNKNOWN` if the result is empty. A real level written as `unknown` in any case also becomes `UNKNOWN`, so those rows share a group with the missing-level rows.

Two other situations look similar but are handled differently:
- A **missing `level` column in the header** is a file-level error: `error: missing column: level` and exit code 1.
- A row with **too few fields** (so its level is not there at all) is skipped as `wrong field count`. It never gets to the level handling.

### Evidence

| Citation | What it proves |
|---|---|
| `src/logsum.py:97` | **The missing-level rule.** `.strip()` turns whitespace-only into `""`, and `"" or "UNKNOWN"` gives `"UNKNOWN"`. This is also where `unknown`/`Unknown` become `UNKNOWN`. |
| `src/logsum.py:89-104` | No `skipped.append(...)` is reached on the level path, so the row is not reported as skipped. The only skip conditions are the field count (line 90-92) and the timestamp (line 94-96). |
| `src/logsum.py:100` | The substituted `UNKNOWN` is used in the group key, so these rows form or join an `UNKNOWN` group. |
| `src/logsum.py:73-75` | A header without a `level` column raises `LogsumError("missing column: level")`. |
| `src/logsum.py:144-146` | `main()` catches `LogsumError`, prints `error: ...` to stderr and returns 1. |
| `src/logsum.py:90-92` | A row whose field count differs from the header is skipped with `wrong field count`, before level handling. |
| `spec.md:25-26` | Spec table: a missing `level` "Becomes `UNKNOWN`". |
| `spec.md:78` | Spec rule: trim, upper-case, and use `UNKNOWN` if empty. |
| `spec.md:83` | Spec: literal `unknown` in any case shares a group with missing-level rows. |
| `spec.md:104` | Spec edge case: "Row kept with level `UNKNOWN`. No message." |
| `tests/test_logsum.py:246-251` | Level values `""`, `"   "` and a quoted blank `" \t "` all give output level `UNKNOWN`, count 1, and **empty stderr** (line 251). |
| `tests/test_logsum.py:254-262` | Missing, `unknown` and `Unknown` levels merge into one group with count 3. |
| `tests/test_logsum.py:446-464` | A header missing `level` (and case/space variants) gives `error: missing column: level` and exit code 1. |
| `data/sample_events.csv:5` and `data/summary.csv:4` | The row `2026-03-01T10:03:00,,db,Connected` produced `UNKNOWN,db,Connected,1,...`. |

Snippet (`src/logsum.py:97`):

```python
level = row[columns["level"]].strip().upper() or "UNKNOWN"
```

- It proves the fallback applies after trimming, so whitespace-only counts as missing.
- It proves the fallback is applied to the already upper-cased value, so the literal `unknown` gets the same result.

Snippet (`src/logsum.py:73-75`):

```python
for name in REQUIRED_COLUMNS:
    if name not in header:
        raise LogsumError(f"missing column: {name}")
```

- It proves a missing `level` column is a different case, handled as a file-level error.

### Unverified items
- The `UNKNOWN` fallback depends on `str.strip()` treating the same characters as whitespace as the spec. I confirmed the tested cases (empty, spaces, tab) only through the passing tests, not by exhaustive checks (for example NBSP or other Unicode spaces for the `level` column).
- I did not check how a row with a level but a **bad timestamp** and a missing level behaves beyond reading the code. Reading lines 93-96, the timestamp check comes first, so that row is skipped. No test combines the two, as far as I read.
- I did not check what happens with a header-only or BOM-only file beyond `spec.md`. `test-notes.md:86` lists those as untested spec gaps.

---

## Question 3: How do I run tests and CI checks locally?

### Files read
- `.github/workflows/ci.yml` (whole file)
- `tests/test_logsum.py` (whole file; the helper section matters most)
- `src/logsum.py` (whole file)
- `spec.md` (whole file, CLI section)
- `CLAUDE.md` (project instructions, given in context)
- `.gitignore`
- `ci-notes.md`, `test-notes.md` (secondary, claims not independently confirmed except where noted)
- Directory listing checks: `git ls-files`, `ls` for `pyproject.toml`, `pytest.ini`, `setup.cfg`, `tox.ini`, `ruff.toml`, `.ruff.toml`, `conftest.py`, `tests/conftest.py`. None of these exist.

### Answer
CI runs two checks, in this order, from the repository root: `ruff check .` and then `pytest -v`. To reproduce them locally, use the same two commands from the repo root with Python 3.11 (or the project's `.venv`) and Ruff and pytest installed.

```bash
python -m pip install ruff pytest   # CI's install step; only if not already installed
ruff check .                        # CI "Lint" step
pytest -v                           # CI "Test" step
```

In this repo there is a `.venv` with both tools already installed, so I ran:

```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -v
```

Results of my runs: `All checks passed!` and `128 passed in 9.03s`.

The tests do not need `PYTHONPATH` set by you. The test file sets it for itself when it launches the tool in a subprocess. There is no `pyproject.toml`, `pytest.ini` or Ruff config file in the repo, so both tools run with their built-in defaults and settings, found by directory-scan from the root.

CI triggers on every push and pull request. It cannot be run locally as such (it runs on GitHub Actions); the two commands above are its checks.

### Evidence

| Citation | What it proves |
|---|---|
| `.github/workflows/ci.yml:3-5` | CI runs on `push` and `pull_request`. |
| `.github/workflows/ci.yml:12` | Runner is `ubuntu-latest`. |
| `.github/workflows/ci.yml:16-18` | CI uses Python `3.11`. |
| `.github/workflows/ci.yml:20-21` | Install step: `python -m pip install ruff pytest` (no version pins). |
| `.github/workflows/ci.yml:23-24` | Lint step: `ruff check .` |
| `.github/workflows/ci.yml:26-27` | Test step: `pytest -v` |
| `CLAUDE.md` (Utilities to prefer) | The project names Python 3.11, Ruff and Pytest as its tools. |
| `tests/test_logsum.py:17` | `SRC_DIR` points to `src/`, so tests find the module without an install. |
| `tests/test_logsum.py:25-35` | `run_cli` sets `PYTHONPATH` to `src/` (line 27) and runs `python -m logsum` in a subprocess (line 29), using the current interpreter (`sys.executable`). |
| `.gitignore:1-3` | `.venv/`, `__pycache__/` and `.pytest_cache/` are ignored, so a local venv is expected and does not pollute git. |
| `spec.md:177` | The documented way to run the tool itself: `python -m logsum INPUT [-o OUTPUT]`. |
| my command output | `ruff check .` and `pytest -v` pass in this working tree (see top of file). |

Snippet (`.github/workflows/ci.yml:20-27`):

```yaml
- name: Install Ruff and pytest
  run: python -m pip install ruff pytest

- name: Lint
  run: ruff check .

- name: Test
  run: pytest -v
```

- It proves the exact commands CI runs and their order.
- It proves nothing else is run (no format check, no type check, no coverage).

Snippet (`tests/test_logsum.py:27-29`):

```python
env["PYTHONPATH"] = str(SRC_DIR) + os.pathsep + env.get("PYTHONPATH", "")
return subprocess.run(
    [sys.executable, "-m", "logsum", *map(str, args)],
```

- It proves the tests need no manual path setup. They run the real CLI as a subprocess.

### Unverified items
- **Python 3.11 was not run.** CI uses 3.11 (`ci.yml:18`). My local run used Python 3.14.6 from `.venv`. `test-notes.md:68` says the same. Code that passes on 3.14 may still differ on 3.11. The source imports `from datetime import UTC` (`src/logsum.py:9`), which exists from 3.11, so I expect it to import, but I did not test it.
- **Ruff version and rule set.** CI installs the latest Ruff each time (`ci.yml:21`, unpinned). I ran 0.17.7. There is no Ruff config in the repo, so the active rules come from that version's defaults. `ci-notes.md:27-31` says earlier CI failures were rules UP017, PLW1510 and RUF059. I did not find where those rules are enabled from. `--show-settings` lists them as enabled, but I did not trace their source. A different Ruff version could produce different results.
- **I did not see any real CI run.** `ci-notes.md:44-54` claims passing runs and gives URLs. I did not open them, so I cannot confirm those results.
- **Action versions.** `actions/checkout@v7` and `actions/setup-python@v7` (`ci.yml:14,16`) are taken from the file. I did not check that those versions exist.
- **`python -m pip install` in a fresh environment** was not run, since the venv already had the tools. I did not run it to avoid installing anything.
- I did not run the CI workflow itself (for example with `act`). The local equivalence is based on the commands in the workflow file.
