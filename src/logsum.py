"""logsum: summarise a synthetic events.csv into summary.csv (see spec.md)."""

import argparse
import csv
import io
import os
import re
import sys
from datetime import UTC, datetime, timedelta, timezone

REQUIRED_COLUMNS = ("timestamp", "level", "service", "message")
OUTPUT_COLUMNS = ["level", "service", "message", "count", "first_seen", "last_seen"]

# YYYY-MM-DDTHH:MM:SS[.f{1,6}][Z|+HH:MM|-HH:MM]  (ASCII digits only, uppercase T and Z)
TIMESTAMP_RE = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})"
    r"(?:\.(\d{1,6}))?"
    r"(?:Z|([+-])(\d{2}):(\d{2}))?",
    re.ASCII,
)


class LogsumError(Exception):
    """A file-level problem: reported as 'error: ...' with exit code 1."""


def parse_timestamp(text):
    """Return the instant as an aware UTC datetime, or None if text is malformed."""
    match = TIMESTAMP_RE.fullmatch(text.strip())
    if match is None:
        return None
    year, month, day, hour, minute, second = (int(g) for g in match.group(1, 2, 3, 4, 5, 6))
    fraction, offset_sign, offset_hh, offset_mm = match.group(7, 8, 9, 10)
    micro = int((fraction or "").ljust(6, "0"))
    offset = timedelta()
    if offset_sign:
        offset_hours, offset_minutes = int(offset_hh), int(offset_mm)
        if offset_hours > 23 or offset_minutes > 59:
            return None
        offset = timedelta(hours=offset_hours, minutes=offset_minutes)
        if offset_sign == "-":
            offset = -offset
    try:
        local = datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone(offset))
        return local.astimezone(UTC)
    except (ValueError, OverflowError):  # impossible date/time, or out of range
        return None


def format_instant(instant):
    """Floor to whole seconds and format as YYYY-MM-DDTHH:MM:SSZ."""
    return instant.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_records(path):
    """Return the input's non-blank CSV records (header first) as lists of strings."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise LogsumError(str(e)) from e
    if not data:
        raise LogsumError("empty input file")
    try:
        text = data.decode("utf-8-sig")  # also drops a leading BOM
    except UnicodeDecodeError:
        raise LogsumError("input is not valid UTF-8") from None
    return [row for row in csv.reader(io.StringIO(text, newline="")) if row]


def find_columns(header):
    """Map each required column name to its index in the header."""
    for name in REQUIRED_COLUMNS:
        if name not in header:
            raise LogsumError(f"missing column: {name}")
    for name in REQUIRED_COLUMNS:
        if header.count(name) > 1:
            raise LogsumError(f"duplicate column: {name}")
    return {name: header.index(name) for name in REQUIRED_COLUMNS}


def summarise(records, columns):
    """Group records by normalised (level, service, message).

    Returns ({key: [count, first, last]}, [skipped-row messages]).
    """
    groups = {}
    skipped = []
    for number, row in enumerate(records[1:], start=2):  # header is record 1
        if len(row) != len(records[0]):
            skipped.append(f"record {number}: wrong field count")
            continue
        instant = parse_timestamp(row[columns["timestamp"]])
        if instant is None:
            skipped.append(f"record {number}: bad timestamp")
            continue
        level = row[columns["level"]].strip().upper() or "UNKNOWN"
        service = row[columns["service"]].strip().lower()
        message = " ".join(row[columns["message"]].split())
        group = groups.setdefault((level, service, message), [0, instant, instant])
        group[0] += 1
        group[1] = min(group[1], instant)
        group[2] = max(group[2], instant)
    return groups, skipped


def write_summary(path, groups):
    rows = sorted(groups.items(), key=lambda item: (-item[1][0], *item[0]))
    try:
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(OUTPUT_COLUMNS)
            for (level, service, message), (count, first, last) in rows:
                writer.writerow(
                    [level, service, message, count, format_instant(first), format_instant(last)]
                )
    except OSError as e:
        raise LogsumError(str(e)) from e


def positive_int(text):
    """argparse type: a decimal integer >= 1."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid integer: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be an integer >= 1: {text!r}")
    return value


def same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:  # the output file does not exist yet
        return os.path.realpath(a) == os.path.realpath(b)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="logsum", description="Summarise a synthetic events.csv log.")
    parser.add_argument("input", metavar="INPUT", help="path to the input CSV file")
    parser.add_argument(
        "-o", "--output", default="summary.csv", metavar="OUTPUT",
        help="path of the output CSV file (default: summary.csv)",
    )
    parser.add_argument(
        "--min-count", type=positive_int, default=1, metavar="N",
        help="only output groups with count >= N (integer >= 1; default: 1)",
    )
    args = parser.parse_args(argv)

    try:
        records = read_records(args.input)
        columns = find_columns(records[0] if records else [])
        if same_file(args.input, args.output):
            raise LogsumError("output path must differ from input path")
        groups, skipped = summarise(records, columns)
        groups = {key: value for key, value in groups.items() if value[0] >= args.min_count}
        write_summary(args.output, groups)
    except LogsumError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    for message in skipped:
        print(message, file=sys.stderr)
    if skipped:
        print(f"skipped: {len(skipped)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
