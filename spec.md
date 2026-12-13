# logsum specification

## Goal
`logsum` is a command-line tool that reads a synthetic event log `events.csv` and writes `summary.csv`, which has one row per group of equivalent events. Each group reports how many events it contains and when the first and last of them occurred.

Constraints:
- Python 3.11 standard library only. No third-party dependencies.
- Deterministic: the same input bytes always produce the same output bytes.
- Synthetic data only. No real or production logs.

## Inputs
A single CSV file, passed as a path (see CLI).

File format:
- Encoding: UTF-8. A leading UTF-8 BOM is ignored. Any byte sequence that is not valid UTF-8 is an input error (exit 1).
- Parsed with Python's `csv` module defaults (comma delimiter, `"` quote character, quoted fields may contain commas, doubled quotes and newlines).
- The first record is the header. Header names are matched exactly and case-sensitively.
- Required columns: `timestamp`, `level`, `service`, `message`. Column order does not matter. Extra columns are ignored.
- A required column name that appears more than once in the header is an input error (exit 1).
- Blank lines (no characters other than the line terminator) are not records. They are ignored silently and are not counted as skipped.
- Records are numbered from 1 in file order, counting the header as record 1 and not counting blank lines.

Record schema (all values are strings before normalisation):

| Column | Meaning | Missing value (empty or whitespace-only) |
|--------|---------|-------------------------------------------|
| `timestamp` | Event time, see accepted format below | Row is malformed and is skipped |
| `level` | Severity label | Becomes `UNKNOWN` |
| `service` | Emitting service name | Stays as the empty string |
| `message` | Event text | Stays as the empty string |

Accepted timestamp format (after trimming whitespace at both ends):

`YYYY-MM-DDTHH:MM:SS[.f{1,6}][Z|+HH:MM|-HH:MM]`

- `T` is the only date/time separator. The letter `T` must be uppercase.
- `.f{1,6}` is an optional fraction of 1 to 6 digits.
- Suffix `Z` means UTC. `+HH:MM` and `-HH:MM` are fixed UTC offsets. With no suffix the value is naive and is treated as UTC.
- All fields are fixed-width numeric as shown. The date must exist in the calendar. Hours are 00-23, minutes 00-59, seconds 00-59 (a seconds value of 60 is rejected). Offset hours are 00-23 and offset minutes 00-59.
- Anything else is malformed. That includes date-only values, a space instead of `T`, a lowercase `z`, basic format such as `20260301T100000`, and Unix epoch numbers.

## Outputs
A single CSV file, `summary.csv` by default.

Schema, exactly these columns in this order:

`level,service,message,count,first_seen,last_seen`

| Column | Type and format |
|--------|-----------------|
| `level` | Normalised level (see Normalisation rules) |
| `service` | Normalised service |
| `message` | Normalised message |
| `count` | Integer, decimal digits only, at least 1 |
| `first_seen` | Earliest timestamp in the group, formatted `YYYY-MM-DDTHH:MM:SSZ` |
| `last_seen` | Latest timestamp in the group, formatted `YYYY-MM-DDTHH:MM:SSZ` |

File format:
- UTF-8 without BOM.
- Written with Python's `csv` module, default quoting (`QUOTE_MINIMAL`), line terminator `\n`. Every record, including the last, ends with `\n`.
- The header row is always written, even when there are no data rows.
- An existing output file is replaced.
- The output file is written only after the whole input has been read and processed without error. On exit code 1 the output file is not created and an existing one is left unchanged.

Row order (total and deterministic):
1. `count` descending (numeric).
2. then `level` ascending.
3. then `service` ascending.
4. then `message` ascending.

String comparison is by Unicode code point (Python's default `str` ordering). Because the grouping key is unique per row, this order is total.

Standard output is always empty. All diagnostics go to standard error.

## Normalisation rules
Applied to every record that has a valid timestamp, before grouping. "Whitespace" means any character for which Python's `str.isspace()` is true. "Trim" removes whitespace from both ends.

1. `level`: trim, then convert with `str.upper()`. If the result is empty, use `UNKNOWN`.
2. `service`: trim, then convert with `str.lower()`. An empty result stays empty.
3. `message`: trim, then replace each run of one or more whitespace characters inside the text with a single ASCII space (U+0020). Case is preserved. An empty result stays empty.
4. `timestamp`: parsed as defined in Inputs and converted to an instant in UTC. Naive values are taken to be UTC. Offsets are applied (`2026-03-01T11:59:00+02:00` is `2026-03-01T09:59:00Z`).

Nothing else is normalised. In particular there is no masking of numbers or IDs, no fuzzy matching, and no mapping between level names (`WARN` and `WARNING` are different levels). A literal level `unknown` in any case becomes `UNKNOWN` and therefore shares a group with rows whose level was missing.

## Grouping rule
The grouping key is the tuple `(level, service, message)` using the normalised values. Two records are in the same group if and only if all three values are equal as strings. The timestamp is not part of the key. Each group produces exactly one output row. Records with an empty `service` or `message` form valid groups of their own.

## Aggregation
For each group, over its valid records:
- `count` = the number of records in the group.
- `first_seen` = the earliest timestamp, comparing full-precision UTC instants (fractions of a second included).
- `last_seen` = the latest timestamp, compared the same way.
- On output, each of the two instants is truncated (floored) to whole seconds and written as `YYYY-MM-DDTHH:MM:SSZ`. Fractions are never rounded up and never written.
- A group with one record has `first_seen` equal to `last_seen`.
- Input row order has no effect on the result.

## Edge cases
Row-level problems (the run continues):

| Case | Behaviour |
|------|-----------|
| `timestamp` empty, whitespace-only, or not in the accepted format | Row skipped. stderr gets `record N: bad timestamp`. |
| Record has a different number of fields than the header | Row skipped. stderr gets `record N: wrong field count`. If the timestamp is also bad, only this message is written. |
| `level` empty or whitespace-only | Row kept with level `UNKNOWN`. No message. |
| `service` or `message` empty or whitespace-only | Row kept with an empty string. No message. |
| Blank line | Ignored. Not a record. Not counted as skipped. |
| Two rows differ only in case or spacing of level, service or message as defined in Normalisation rules | Same group. |

After processing, if at least one row was skipped, stderr gets one final line `skipped: K`, where K is the number of skipped rows. Skipped-row messages appear in record order, before that final line. If no row was skipped, no `skipped:` line is written.

File-level problems (exit code 1, no output file written, one stderr line starting with `error: `):

| Case | Message after `error: ` |
|------|--------------------------|
| Input path does not exist, is a directory, or cannot be read | text describing the OS error |
| Input file has zero bytes | `empty input file` |
| Input is not valid UTF-8 | `input is not valid UTF-8` |
| A required column is missing from the header | `missing column: <name>` (first missing name in the order `timestamp`, `level`, `service`, `message`) |
| A required column name appears more than once | `duplicate column: <name>` (same ordering) |
| Output path resolves to the same file as the input path | `output path must differ from input path` |
| Output file cannot be written | text describing the OS error |

Valid inputs that yield no rows (exit code 0):
- A file containing only a valid header (and optionally blank lines): output is the header row only.
- A file where every data row is skipped: output is the header row only, stderr lists each skipped row and `skipped: K`.

Examples:

Input `events.csv`:
```
timestamp,level,service,message
2026-03-01T10:00:00Z,error,API,Timeout  on /login
2026-03-01T10:05:00Z,ERROR,api,Timeout on /login
2026-03-01T10:02:00+00:00,info,db,Connected
2026-03-01T10:03:00,,db,Connected
not-a-date,INFO,db,Connected
2026-03-01T11:59:00+02:00,error,api," Timeout on /login "
2026-03-01T10:01:30.750Z,warn,web,"Slow, very slow"
2026-03-01T10:04:00Z,info,db,Connected
```

Expected `summary.csv`:
```
level,service,message,count,first_seen,last_seen
ERROR,api,Timeout on /login,3,2026-03-01T09:59:00Z,2026-03-01T10:05:00Z
INFO,db,Connected,2,2026-03-01T10:02:00Z,2026-03-01T10:04:00Z
UNKNOWN,db,Connected,1,2026-03-01T10:03:00Z,2026-03-01T10:03:00Z
WARN,web,"Slow, very slow",1,2026-03-01T10:01:30Z,2026-03-01T10:01:30Z
```

Expected stderr (exit code 0):
```
record 6: bad timestamp
skipped: 1
```

Why this output:
- Records 2, 3 and 7 normalise to `(ERROR, api, Timeout on /login)`. Record 7 is 09:59:00Z after applying the +02:00 offset, so it is the earliest.
- Record 5 has no level, so it becomes `UNKNOWN`. Record 4 and record 9 share `(INFO, db, Connected)`.
- Record 8 has a fraction. It is floored to `10:01:30Z`.
- Record 6 has a bad timestamp and is skipped.
- Order: count 3, then count 2, then the two count-1 groups by level (`UNKNOWN` before `WARN`).

Header-only input `events.csv`:
```
timestamp,level,service,message
```

Expected `summary.csv` (exit code 0, no stderr output):
```
level,service,message,count,first_seen,last_seen
```

Zero-byte input: stderr `error: empty input file`, exit code 1, no output file written.

## CLI
Invocation: `python -m logsum INPUT [-o OUTPUT] [--min-count N]`, with the package located under `src/`.

| Argument | Required | Meaning |
|----------|----------|---------|
| `INPUT` | yes | Path to the input CSV file. |
| `-o OUTPUT`, `--output OUTPUT` | no | Path of the output CSV file. Default: `summary.csv` in the current working directory. |
| `--min-count N` | no | Write only groups whose `count` is greater than or equal to `N`. `N` must be a decimal integer >= 1. Default: 1 (all groups). |
| `-h`, `--help` | no | Print usage to standard output and exit with code 0. |

`--min-count` is applied after aggregation. It does not change counts, `first_seen`, `last_seen`, row order, or the skipped-row messages. If no group qualifies, the output is the header row only (exit code 0). A value that is zero, negative, or not an integer is a usage error (exit code 2). With the flag omitted, behaviour is unchanged.

No other flags exist. Argument parsing uses `argparse`.

Exit codes:

| Code | Meaning |
|------|---------|
| 0 | Success. Includes runs that skipped rows, and inputs that yield only a header row. |
| 1 | Input or output error as listed under Edge cases (file-level problems). |
| 2 | Usage error: missing `INPUT`, unknown flag, a flag missing its value, or an invalid `--min-count` value. Reported by `argparse` on stderr. No output file is written. |

No other exit codes are used.

## Out of scope
- Fuzzy matching, ID or number masking, and any other grouping beyond the key defined in Grouping rule.
- Level validation or mapping (for example `WARN` to `WARNING`).
- Multiple input files, globs, and reading from standard input.
- Writing to standard output.
- Streaming and very large inputs. The whole input may be held in memory.
- Time windows, top-N selection, and any filtering other than `--min-count`.
- Formats other than CSV for input or output.
- Timezone names, DST handling, and conversion to local time. Only `Z`, numeric offsets, and naive-as-UTC are supported.
- A `--strict` mode or any option that changes the exit code for skipped rows.
- Configuration files, environment variables, colour, and progress output.
- Real or production data.
- Third-party dependencies.

## Signed off
Oleksandr Kunup — 2026-12-13

Amendment, 2026-12-13: Oleksandr Kunup approved adding `--min-count N` (CLI section, exit code 2, Out of scope) for this feature only.

## Implementation notes
- Skipped-row messages (`record N: ...`, `skipped: K`) are held in memory and printed only after the output file is written successfully. The spec says an exit-1 run prints one `error: ` line, but it does not say what happens if rows were already skipped before a file-level error such as an output write failure. Holding the messages back keeps that rule true. The cost is that a failed run shows no skipped-row messages.
