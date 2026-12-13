# Test notes: independent testing of logsum (Kata 5.4)

## Isolation method

The tests in `tests/test_logsum.py` were written in a fresh session, started with `/clear`, so no earlier work was in context.

In that session:

- The only source of requirements was the signed-off `spec.md`.
- I did not read `src/logsum.py` or any other file in `src/`.
- I did not read the sample data in `data/`, the existing output files or the Git history.
- I did not run the application before the tests were written.
- I did not change the implementation or the spec.
- All tests call the public CLI (`python -m logsum`) in a subprocess. No implementation function is imported.
- All input files are synthetic and are created in pytest's `tmp_path`.

Limits of this isolation:

- It was enforced by instruction and discipline, not by a technical block. The session could have read the code but did not.
- `src/logsum.py` was open in the IDE at one point. The file was not read.
- The spec has an "Implementation notes" section, which I read as part of `spec.md`. It says skipped-row messages are held back until the output is written. I did not use it as a requirement. I only checked exact stderr text for errors that happen before any row is processed.
- The package location (`src/`) comes from the spec's CLI section. The tests put that folder on `PYTHONPATH`.

## Test coverage

The suite has about 60 test functions. Parametrized cases expand them to 128 test runs.

- **Grouping:** the full worked example from the spec, and the key `(level, service, message)` that ignores the timestamp.
- **Aggregation:**
  - count, first_seen and last_seen;
  - input row order has no effect;
  - first and last are compared as UTC instants, not as text;
  - fractions are floored, never rounded up.
- **Level normalisation:** trim, uppercase, empty becomes `UNKNOWN`, literal `unknown` joins the same group, `WARN` and `WARNING` stay separate.
- **Service and message normalisation:**
  - service is trimmed and lowercased;
  - message is trimmed, whitespace runs become one space (including tabs, newlines and NBSP), and case is kept;
  - numbers and IDs are not masked.
- **Missing values:** empty level, empty service and empty message are kept and produce no stderr message.
- **Malformed timestamps:** 24 bad formats are skipped with `record N: bad timestamp` and `skipped: K`. They include:
  - date-only values, a space instead of `T`, lowercase `t` and `z`;
  - basic format and Unix epoch values;
  - impossible dates, hour 24, minute 60, second 60;
  - 7 fraction digits, bad offsets, and non-fixed-width values.
- **Wrong field count:** the row is skipped, and only that message is written even if the timestamp is also bad.
- **Empty and no-row inputs:** zero bytes (exit 1), header only, header with blank lines, and all rows skipped (header-only output).
- **Invalid input and exit codes:**
  - missing file, directory as input, invalid UTF-8;
  - missing column, duplicate column, output equal to input, unwritable output (exit 1);
  - missing `INPUT`, unknown flag, flag without value (exit 2);
  - an existing output file is kept on error and replaced on success.
- **CLI:** default `summary.csv` in the current directory, `-o` and `--output`, `-h` and `--help`, empty stdout, relative paths, deterministic output.
- **Timestamps and time zones:** `Z`, naive treated as UTC, `+HH:MM` and `-HH:MM`, and rollover across day, month and year. Also leap day, maximum offset, fractions with offsets, and trimmed whitespace.
- **Output ordering:** count descending as a number (10 before 9), then level, service and message. Strings are compared by Unicode code point, and empty strings sort first.
- **CSV and special characters:** minimal quoting of commas, quotes and newlines. Also non-ASCII text, UTF-8 output without BOM, `\n` line endings, the exact header, input BOM, CRLF input, no trailing newline, column order, and extra columns.
- **Blank lines and record numbers:** blank lines are ignored and not counted. A whitespace-only line is a real record. Record numbers count records, not physical lines.

## Test results

Command: `.venv/bin/python -m pytest tests/test_logsum.py -q`

- Passed: **128**
- Failed: **0**
- Run time: 8.18 s

Notes on this run:

- It used Python 3.14.6 from the project's `.venv`. The spec and `CLAUDE.md` name Python 3.11, and I did not test on 3.11.
- The tests ran once, after the suite was written. There was no earlier run and no edit to tests or implementation between writing and running.
- I did not install anything. `pytest` was already in `.venv`.

## Failure analysis

There was no failure. All 128 tests passed on the first run, and I am not inventing one.

The most challenging edge case verified was **first and last time with mixed offsets, fractions and flooring**. The relevant tests are `test_first_last_compare_instants_not_text`, `test_fraction_compared_at_full_precision_then_floored` and the rollover cases in `test_timestamp_conversion_to_utc_and_floor`.

Why it is hard:

- A group can mix `Z`, naive and offset timestamps. For example, `10:00:00+02:00` is `08:00Z`, which is earlier than `09:00:00Z` even though its text sorts later.
- Offsets can move the date across a day, month or year, as in `2026-01-01T00:30:00+01:00`, which is `2025-12-31T23:30:00Z`.
- Times must be compared with full precision, but written floored. `10:00:00.999999Z` must print as `10:00:00Z`.

The implementation handled all of these correctly.

A passing result does not prove the code is correct. It only means these 128 cases matched my reading of the spec. Some points in the spec are unclear, and I did not test them. They are listed in the ambiguity report from the previous step. They include what stderr shows when rows were skipped before a file-level error, and what happens with a header-less file or a file that holds only a BOM.

## Conclusion

Tests written from the spec alone, without looking at the code, found no difference between the spec and the program's behaviour. This covers grouping, normalisation, timestamp handling, ordering, CSV output, error handling and exit codes. The check is limited to what the spec says, and the run used Python 3.14, not 3.11. The listed spec gaps still need an owner decision. Possible next steps are a run on Python 3.11, and a decision on those gaps.
