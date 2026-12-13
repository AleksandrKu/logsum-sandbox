"""Black-box tests for the `logsum` CLI.

Written exclusively from spec.md. The tool is exercised only through
`python -m logsum INPUT [-o OUTPUT]` in a subprocess, using synthetic
fixtures created under pytest's tmp_path.
"""

import csv
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"  # spec: package lives under src/
HEADER = "timestamp,level,service,message"
OUT_HEADER = "level,service,message,count,first_seen,last_seen\n"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def run_cli(*args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "logsum", *map(str, args)],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        timeout=60,
        check=False,
    )


def write_input(tmp_path, text, name="events.csv"):
    p = tmp_path / name
    p.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
    return p


def lines(*rows):
    """Header plus rows, '\n'-terminated."""
    return "\n".join([HEADER, *rows]) + "\n"


def summarise(tmp_path, text, out_name="summary.csv"):
    """Run on `text`; return (proc, output_text_or_None)."""
    src = write_input(tmp_path, text)
    out = tmp_path / out_name
    proc = run_cli(src, "-o", out, cwd=tmp_path)
    return proc, (out.read_bytes().decode("utf-8") if out.exists() else None)


def rows_of(output_text):
    return list(csv.reader(io.StringIO(output_text, newline="")))[1:]


def stderr_lines(proc):
    return proc.stderr.decode("utf-8").splitlines()


def ok(proc):
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    assert proc.stdout == b""


# --------------------------------------------------------------------------
# 1. correct event grouping (spec "Examples" section, verbatim)
# --------------------------------------------------------------------------
def test_spec_worked_example(tmp_path):
    text = (
        "timestamp,level,service,message\n"
        "2026-03-01T10:00:00Z,error,API,Timeout  on /login\n"
        "2026-03-01T10:05:00Z,ERROR,api,Timeout on /login\n"
        "2026-03-01T10:02:00+00:00,info,db,Connected\n"
        "2026-03-01T10:03:00,,db,Connected\n"
        "not-a-date,INFO,db,Connected\n"
        '2026-03-01T11:59:00+02:00,error,api," Timeout on /login "\n'
        '2026-03-01T10:01:30.750Z,warn,web,"Slow, very slow"\n'
        "2026-03-01T10:04:00Z,info,db,Connected\n"
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert out == (
        "level,service,message,count,first_seen,last_seen\n"
        "ERROR,api,Timeout on /login,3,2026-03-01T09:59:00Z,2026-03-01T10:05:00Z\n"
        "INFO,db,Connected,2,2026-03-01T10:02:00Z,2026-03-01T10:04:00Z\n"
        "UNKNOWN,db,Connected,1,2026-03-01T10:03:00Z,2026-03-01T10:03:00Z\n"
        'WARN,web,"Slow, very slow",1,2026-03-01T10:01:30Z,2026-03-01T10:01:30Z\n'
    )
    assert stderr_lines(proc) == ["record 6: bad timestamp", "skipped: 1"]


def test_grouping_key_is_level_service_message_not_timestamp(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,INFO,db,Connected",
        "2026-03-01T10:00:01Z,INFO,db,Disconnected",  # different message
        "2026-03-01T10:00:02Z,INFO,web,Connected",  # different service
        "2026-03-01T10:00:03Z,WARN,db,Connected",  # different level
        "2026-03-02T10:00:03Z,INFO,db,Connected",  # same key, different day
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    got = {(r[0], r[1], r[2]): r[3] for r in rows_of(out)}
    assert got == {
        ("INFO", "db", "Connected"): "2",
        ("INFO", "db", "Disconnected"): "1",
        ("INFO", "web", "Connected"): "1",
        ("WARN", "db", "Connected"): "1",
    }
    assert len(rows_of(out)) == 4  # exactly one row per group


# --------------------------------------------------------------------------
# 2. duplicate event aggregation
# --------------------------------------------------------------------------
def test_aggregation_count_first_last_independent_of_row_order(tmp_path):
    base = [
        "2026-03-01T10:05:00Z,INFO,db,Connected",
        "2026-03-01T10:01:00Z,INFO,db,Connected",
        "2026-03-01T10:09:00Z,INFO,db,Connected",
        "2026-03-01T10:03:00Z,INFO,db,Connected",
    ]
    expected = "INFO,db,Connected,4,2026-03-01T10:01:00Z,2026-03-01T10:09:00Z\n"
    outs = []
    for i, order in enumerate([base, base[::-1], sorted(base)]):
        d = tmp_path / f"run{i}"
        d.mkdir()
        proc, out = summarise(d, lines(*order))
        ok(proc)
        outs.append(out)
    assert outs[0] == outs[1] == outs[2] == OUT_HEADER + expected


def test_single_record_group_first_equals_last(tmp_path):
    proc, out = summarise(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,Once"))
    ok(proc)
    assert out == OUT_HEADER + "INFO,db,Once,1,2026-03-01T10:00:00Z,2026-03-01T10:00:00Z\n"


def test_first_last_compare_instants_not_text(tmp_path):
    # 10:00+02:00 is 08:00Z (earliest) although its text sorts after 09:00Z.
    text = lines(
        "2026-03-01T09:00:00Z,INFO,db,X",
        "2026-03-01T10:00:00+02:00,INFO,db,X",
        "2026-03-01T08:30:00-01:00,INFO,db,X",  # 09:30Z (latest)
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert out == OUT_HEADER + "INFO,db,X,3,2026-03-01T08:00:00Z,2026-03-01T09:30:00Z\n"


def test_fraction_compared_at_full_precision_then_floored(tmp_path):
    # Same whole second, different fractions: nothing is rounded up.
    text = lines(
        "2026-03-01T10:00:00.999999Z,INFO,db,X",
        "2026-03-01T10:00:00.1Z,INFO,db,X",
        "2026-03-01T10:00:05.9Z,INFO,db,X",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert out == OUT_HEADER + "INFO,db,X,3,2026-03-01T10:00:00Z,2026-03-01T10:00:05Z\n"


# --------------------------------------------------------------------------
# 3. level normalisation
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw_level,expected",
    [
        ("error", "ERROR"),
        ("Error", "ERROR"),
        ("  warn \t", "WARN"),
        ("unknown", "UNKNOWN"),
        ("UnKnOwN", "UNKNOWN"),
        ("warn", "WARN"),
        ("warning", "WARNING"),  # no mapping between level names
    ],
)
def test_level_trim_and_uppercase(tmp_path, raw_level, expected):
    proc, out = summarise(tmp_path, lines(f'2026-03-01T10:00:00Z,"{raw_level}",db,m'))
    ok(proc)
    assert [r[0] for r in rows_of(out)] == [expected]


def test_warn_and_warning_are_distinct_levels(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,warn,db,m",
        "2026-03-01T10:00:01Z,WARNING,db,m",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert [(r[0], r[3]) for r in rows_of(out)] == [("WARN", "1"), ("WARNING", "1")]


# --------------------------------------------------------------------------
# 4. service and message normalisation
# --------------------------------------------------------------------------
def test_service_trimmed_and_lowercased(tmp_path):
    text = lines(
        '2026-03-01T10:00:00Z,INFO,"  API ",m',
        "2026-03-01T10:00:01Z,INFO,Api,m",
        "2026-03-01T10:00:02Z,INFO,api,m",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["INFO", "api", "m", "3", "2026-03-01T10:00:00Z", "2026-03-01T10:00:02Z"]]


def test_message_trim_collapse_whitespace_preserve_case(tmp_path):
    text = lines(
        '2026-03-01T10:00:00Z,INFO,db,"  Hello   World  "',
        '2026-03-01T10:00:01Z,INFO,db,"Hello\tWorld"',
        '2026-03-01T10:00:02Z,INFO,db,"Hello \t   World"',  # NBSP is str.isspace()
        "2026-03-01T10:00:03Z,INFO,db,hello World",  # different case => other group
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    got = {r[2]: r[3] for r in rows_of(out)}
    assert got == {"Hello World": "3", "hello World": "1"}


def test_message_internal_newline_collapses_to_single_space(tmp_path):
    text = lines('2026-03-01T10:00:00Z,INFO,db,"line one\n\n  line two"')
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert [r[2] for r in rows_of(out)] == ["line one line two"]


def test_no_masking_of_numbers_or_ids(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,INFO,db,user 1001 logged in",
        "2026-03-01T10:00:01Z,INFO,db,user 1002 logged in",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert len(rows_of(out)) == 2


# --------------------------------------------------------------------------
# 5. missing level / empty service / empty message
# --------------------------------------------------------------------------
@pytest.mark.parametrize("blank", ["", "   ", '" \t "'])
def test_missing_level_becomes_unknown_and_row_is_kept(tmp_path, blank):
    proc, out = summarise(tmp_path, lines(f"2026-03-01T10:00:00Z,{blank},db,m"))
    ok(proc)
    assert rows_of(out) == [["UNKNOWN", "db", "m", "1", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"]]
    assert proc.stderr == b""  # no message, no skipped line


def test_missing_level_shares_group_with_literal_unknown(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,,db,m",
        "2026-03-01T10:01:00Z,unknown,db,m",
        "2026-03-01T10:02:00Z,Unknown,db,m",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["UNKNOWN", "db", "m", "3", "2026-03-01T10:00:00Z", "2026-03-01T10:02:00Z"]]


def test_empty_service_and_message_are_kept_as_empty_groups(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,INFO,,m",
        "2026-03-01T10:01:00Z,INFO,   ,m",
        "2026-03-01T10:02:00Z,INFO,db,",
        "2026-03-01T10:03:00Z,INFO,db,   ",
        "2026-03-01T10:04:00Z,INFO,,",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert proc.stderr == b""
    got = {(r[0], r[1], r[2]): r[3] for r in rows_of(out)}
    assert got == {("INFO", "", "m"): "2", ("INFO", "db", ""): "2", ("INFO", "", ""): "1"}


# --------------------------------------------------------------------------
# 6. malformed timestamps
# --------------------------------------------------------------------------
BAD_TIMESTAMPS = [
    "",
    "   ",
    "not-a-date",
    "2026-03-01",  # date only
    "2026-03-01 10:00:00",  # space instead of T
    "2026-03-01t10:00:00Z",  # lowercase t
    "2026-03-01T10:00:00z",  # lowercase z
    "20260301T100000",  # basic format
    "20260301T100000Z",
    "1772359200",  # unix epoch
    "2026-02-30T10:00:00Z",  # date does not exist
    "2025-02-29T10:00:00Z",  # not a leap year
    "2026-13-01T10:00:00Z",  # month 13
    "2026-03-01T24:00:00Z",  # hour 24
    "2026-03-01T10:60:00Z",  # minute 60
    "2026-03-01T10:00:60Z",  # seconds 60 explicitly rejected
    "2026-03-01T10:00:00.Z",  # empty fraction
    "2026-03-01T10:00:00.1234567Z",  # 7 fraction digits
    "2026-03-01T10:00:00+0200",  # offset without colon
    "2026-03-01T10:00:00+24:00",  # offset hours out of range
    "2026-03-01T10:00:00+02:60",  # offset minutes out of range
    "2026-03-01T10:00Z",  # no seconds
    "2026-3-1T10:00:00Z",  # not fixed width
    "2026-03-01T10:00:00ZZ",
]


@pytest.mark.parametrize("bad", BAD_TIMESTAMPS)
def test_malformed_timestamp_row_is_skipped(tmp_path, bad):
    text = lines(
        f'"{bad}",INFO,db,bad row',
        "2026-03-01T10:00:00Z,INFO,db,good row",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["INFO", "db", "good row", "1", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"]]
    assert stderr_lines(proc) == ["record 2: bad timestamp", "skipped: 1"]


def test_skipped_messages_in_record_order_then_summary_line(tmp_path):
    text = lines(
        "bad1,INFO,db,a",
        "2026-03-01T10:00:00Z,INFO,db,a",
        ",INFO,db,a",
        "2026-03-01T10:00:00Z,INFO,db,a",
        "bad4,INFO,db,a",
    )
    proc, _out = summarise(tmp_path, text)
    ok(proc)
    assert stderr_lines(proc) == [
        "record 2: bad timestamp",
        "record 4: bad timestamp",
        "record 6: bad timestamp",
        "skipped: 3",
    ]


def test_skipped_row_does_not_contribute_a_group(tmp_path):
    # The only member of its (level, service, message) key is malformed.
    text = lines(
        "bad,ERROR,only-bad,m",
        "2026-03-01T10:00:00Z,INFO,db,m",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert [r[1] for r in rows_of(out)] == ["db"]


def test_wrong_field_count_skipped_with_own_message(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,INFO,db",  # record 2: too few
        "2026-03-01T10:00:00Z,INFO,db,m,extra",  # record 3: too many
        "bad,INFO,db",  # record 4: bad ts AND wrong count -> only wrong count
        "2026-03-01T10:00:00Z,INFO,db,ok",  # record 5
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["INFO", "db", "ok", "1", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"]]
    assert stderr_lines(proc) == [
        "record 2: wrong field count",
        "record 3: wrong field count",
        "record 4: wrong field count",
        "skipped: 3",
    ]


def test_no_skipped_line_when_nothing_skipped(tmp_path):
    proc, _out = summarise(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    ok(proc)
    assert proc.stderr == b""


# --------------------------------------------------------------------------
# 7. empty input / inputs yielding no rows
# --------------------------------------------------------------------------
def test_header_only_input_gives_header_only_output(tmp_path):
    proc, out = summarise(tmp_path, HEADER + "\n")
    ok(proc)
    assert out == OUT_HEADER
    assert proc.stderr == b""


def test_header_and_blank_lines_only_gives_header_only_output(tmp_path):
    proc, out = summarise(tmp_path, HEADER + "\n\n\n")
    ok(proc)
    assert out == OUT_HEADER
    assert proc.stderr == b""


def test_all_rows_skipped_gives_header_only_output(tmp_path):
    proc, out = summarise(tmp_path, lines("bad,INFO,db,m", ",INFO,db,m"))
    ok(proc)
    assert out == OUT_HEADER
    assert stderr_lines(proc) == ["record 2: bad timestamp", "record 3: bad timestamp", "skipped: 2"]


def test_zero_byte_input_is_error_and_no_output(tmp_path):
    proc, out = summarise(tmp_path, b"")
    assert proc.returncode == 1
    assert proc.stdout == b""
    assert stderr_lines(proc) == ["error: empty input file"]
    assert out is None


# --------------------------------------------------------------------------
# 8. invalid input and exit codes
# --------------------------------------------------------------------------
def test_missing_input_file_exit_1(tmp_path):
    out = tmp_path / "summary.csv"
    proc = run_cli(tmp_path / "nope.csv", "-o", out, cwd=tmp_path)
    assert proc.returncode == 1
    assert proc.stdout == b""
    errs = stderr_lines(proc)
    assert len(errs) == 1 and errs[0].startswith("error: ")
    assert not out.exists()


def test_input_is_directory_exit_1(tmp_path):
    d = tmp_path / "adir"
    d.mkdir()
    out = tmp_path / "summary.csv"
    proc = run_cli(d, "-o", out, cwd=tmp_path)
    assert proc.returncode == 1
    errs = stderr_lines(proc)
    assert len(errs) == 1 and errs[0].startswith("error: ")
    assert not out.exists()


@pytest.mark.parametrize(
    "payload",
    [
        (HEADER + "\n2026-03-01T10:00:00Z,INFO,db,\xff\xfe bad\n").encode("latin-1"),
        HEADER.encode() + b"\n2026-03-01T10:00:00Z,INFO,db,\xc3\x28\n",  # invalid 2-byte seq
    ],
)
def test_invalid_utf8_exit_1(tmp_path, payload):
    proc, out = summarise(tmp_path, payload)
    assert proc.returncode == 1
    assert stderr_lines(proc) == ["error: input is not valid UTF-8"]
    assert out is None


@pytest.mark.parametrize(
    "header,missing",
    [
        ("level,service,message", "timestamp"),
        ("timestamp,service,message", "level"),
        ("timestamp,level,message", "service"),
        ("timestamp,level,service", "message"),
        ("Timestamp,level,service,message", "timestamp"),  # case-sensitive
        ("timestamp,LEVEL,service,message", "level"),
        ("timestamp, level,service,message", "level"),  # matched exactly, no trimming
        ("service,message", "timestamp"),  # first missing in canonical order
        ("message", "timestamp"),
    ],
)
def test_missing_required_column_exit_1(tmp_path, header, missing):
    proc, out = summarise(tmp_path, header + "\n")
    assert proc.returncode == 1
    assert stderr_lines(proc) == [f"error: missing column: {missing}"]
    assert out is None


@pytest.mark.parametrize(
    "header,dup",
    [
        ("timestamp,level,service,message,timestamp", "timestamp"),
        ("timestamp,level,service,message,message", "message"),
        ("timestamp,level,level,service,message,message", "level"),  # first in canonical order
    ],
)
def test_duplicate_required_column_exit_1(tmp_path, header, dup):
    proc, out = summarise(tmp_path, header + "\n")
    assert proc.returncode == 1
    assert stderr_lines(proc) == [f"error: duplicate column: {dup}"]
    assert out is None


def test_output_same_as_input_exit_1_and_input_untouched(tmp_path):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    before = src.read_bytes()
    proc = run_cli(src, "-o", src, cwd=tmp_path)
    assert proc.returncode == 1
    assert stderr_lines(proc) == ["error: output path must differ from input path"]
    assert src.read_bytes() == before


def test_output_same_file_via_different_spelling_exit_1(tmp_path):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    before = src.read_bytes()
    alias = tmp_path / "." / "events.csv"
    proc = run_cli(src, "-o", alias, cwd=tmp_path)
    assert proc.returncode == 1
    assert stderr_lines(proc) == ["error: output path must differ from input path"]
    assert src.read_bytes() == before


def test_unwritable_output_exit_1(tmp_path):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    out = tmp_path / "no_such_dir" / "summary.csv"
    proc = run_cli(src, "-o", out, cwd=tmp_path)
    assert proc.returncode == 1
    assert proc.stdout == b""
    errs = [l for l in stderr_lines(proc) if l.startswith("error: ")]
    assert len(errs) == 1
    assert not out.exists()


def test_error_leaves_existing_output_unchanged(tmp_path):
    out = tmp_path / "summary.csv"
    out.write_bytes(b"previous,content\n")
    src = write_input(tmp_path, b"")  # zero bytes => exit 1
    proc = run_cli(src, "-o", out, cwd=tmp_path)
    assert proc.returncode == 1
    assert out.read_bytes() == b"previous,content\n"


def test_existing_output_is_replaced_on_success(tmp_path):
    out = tmp_path / "summary.csv"
    out.write_bytes(b"previous,content\nmore\n")
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    proc = run_cli(src, "-o", out, cwd=tmp_path)
    ok(proc)
    assert out.read_bytes() == (
        OUT_HEADER + "INFO,db,m,1,2026-03-01T10:00:00Z,2026-03-01T10:00:00Z\n"
    ).encode()


@pytest.mark.parametrize(
    "argv",
    [
        [],  # missing INPUT
        ["--bogus"],  # unknown flag (no INPUT either)
        ["{src}", "--bogus"],  # unknown flag
        ["{src}", "-o"],  # flag missing its value
        ["{src}", "--output"],
    ],
)
def test_usage_errors_exit_2_and_no_output(tmp_path, argv):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    args = [a.format(src=src) for a in argv]
    proc = run_cli(*args, cwd=tmp_path)
    assert proc.returncode == 2
    assert proc.stdout == b""
    assert proc.stderr != b""
    assert not (tmp_path / "summary.csv").exists()


# --------------------------------------------------------------------------
# 9. CLI invocation
# --------------------------------------------------------------------------
def test_default_output_is_summary_csv_in_cwd(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    proc = run_cli(src, cwd=work)
    ok(proc)
    assert (work / "summary.csv").read_bytes() == (
        OUT_HEADER + "INFO,db,m,1,2026-03-01T10:00:00Z,2026-03-01T10:00:00Z\n"
    ).encode()
    assert not (tmp_path / "summary.csv").exists()


@pytest.mark.parametrize("flag", ["-o", "--output"])
def test_output_flag_short_and_long(tmp_path, flag):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    out = tmp_path / "custom.csv"
    proc = run_cli(src, flag, out, cwd=tmp_path)
    ok(proc)
    assert out.exists()
    assert not (tmp_path / "summary.csv").exists()


def test_output_flag_may_precede_input(tmp_path):
    src = write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    out = tmp_path / "custom.csv"
    proc = run_cli("-o", out, src, cwd=tmp_path)
    ok(proc)
    assert out.exists()


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_prints_usage_to_stdout_exit_0(tmp_path, flag):
    proc = run_cli(flag, cwd=tmp_path)
    assert proc.returncode == 0
    text = proc.stdout.decode()
    assert "usage" in text.lower()
    assert "-o" in text and "--output" in text
    assert not (tmp_path / "summary.csv").exists()


def test_stdout_is_always_empty_even_with_skips(tmp_path):
    proc, _ = summarise(tmp_path, lines("bad,INFO,db,m", "2026-03-01T10:00:00Z,INFO,db,m"))
    assert proc.returncode == 0
    assert proc.stdout == b""


def test_relative_paths_resolve_against_cwd(tmp_path):
    write_input(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"), name="in.csv")
    proc = run_cli("in.csv", "-o", "out.csv", cwd=tmp_path)
    ok(proc)
    assert (tmp_path / "out.csv").exists()


def test_deterministic_same_input_same_bytes(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,error,API,Timeout",
        "2026-03-01T10:00:01Z,info,db,Connected",
        "2026-03-01T10:00:02Z,info,db,Connected",
        "2026-03-01T10:00:03Z,warn,web,Slow",
    )
    outs = []
    for i in range(3):
        d = tmp_path / f"r{i}"
        d.mkdir()
        proc, out = summarise(d, text)
        ok(proc)
        outs.append(out)
    assert outs[0] == outs[1] == outs[2]


# --------------------------------------------------------------------------
# 10. timestamps and timezones
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "ts,expected",
    [
        ("2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"),
        ("2026-03-01T10:00:00", "2026-03-01T10:00:00Z"),  # naive => UTC
        ("2026-03-01T10:00:00+00:00", "2026-03-01T10:00:00Z"),
        ("2026-03-01T11:59:00+02:00", "2026-03-01T09:59:00Z"),  # spec example
        ("2026-03-01T10:00:00-05:30", "2026-03-01T15:30:00Z"),
        ("2026-03-01T23:30:00-02:00", "2026-03-02T01:30:00Z"),  # crosses midnight forward
        ("2026-03-01T00:30:00+01:00", "2026-02-28T23:30:00Z"),  # crosses midnight back
        ("2026-01-01T00:30:00+01:00", "2025-12-31T23:30:00Z"),  # crosses year
        ("2028-02-29T12:00:00Z", "2028-02-29T12:00:00Z"),  # leap day exists
        ("2026-03-01T10:00:00.5Z", "2026-03-01T10:00:00Z"),  # fraction floored
        ("2026-03-01T10:00:00.999999Z", "2026-03-01T10:00:00Z"),  # never rounded up
        ("2026-03-01T10:00:00.000001Z", "2026-03-01T10:00:00Z"),
        ("2026-03-01T10:00:59.999999", "2026-03-01T10:00:59Z"),  # naive + fraction
        ("2026-03-01T10:00:00.25+02:00", "2026-03-01T08:00:00Z"),  # fraction + offset
        ("2026-03-01T23:59:59Z", "2026-03-01T23:59:59Z"),  # max valid h/m/s
        ("2026-03-01T00:00:00Z", "2026-03-01T00:00:00Z"),
        ("2026-03-01T10:00:00+23:59", "2026-02-28T10:01:00Z"),  # max offset
        ("  2026-03-01T10:00:00Z  ", "2026-03-01T10:00:00Z"),  # whitespace trimmed first
    ],
)
def test_timestamp_conversion_to_utc_and_floor(tmp_path, ts, expected):
    proc, out = summarise(tmp_path, lines(f'"{ts}",INFO,db,m'))
    ok(proc)
    assert rows_of(out) == [["INFO", "db", "m", "1", expected, expected]]
    assert proc.stderr == b""


def test_equivalent_instants_in_different_notations_share_group_and_range(tmp_path):
    text = lines(
        "2026-03-01T10:00:00Z,INFO,db,m",
        "2026-03-01T10:00:00,INFO,db,m",
        "2026-03-01T12:00:00+02:00,INFO,db,m",
        "2026-03-01T05:00:00-05:00,INFO,db,m",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["INFO", "db", "m", "4", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"]]


def test_output_timestamp_format_has_no_fraction_or_offset(tmp_path):
    proc, out = summarise(tmp_path, lines("2026-03-01T10:00:00.123456+03:00,INFO,db,m"))
    ok(proc)
    for cell in rows_of(out)[0][4:6]:
        assert len(cell) == 20 and cell[10] == "T" and cell.endswith("Z") and "." not in cell


# --------------------------------------------------------------------------
# 11. output ordering
# --------------------------------------------------------------------------
def _events(level, service, message, n):
    return [f"2026-03-01T10:00:{i:02d}Z,{level},{service},{message}" for i in range(n)]


def test_order_count_is_numeric_descending(tmp_path):
    # Text ordering would put "9" above "10"; numeric must put 10 first.
    rows = _events("INFO", "a", "nine", 9) + _events("INFO", "a", "ten", 10) + _events("INFO", "a", "two", 2)
    proc, out = summarise(tmp_path, lines(*rows))
    ok(proc)
    assert [(r[2], r[3]) for r in rows_of(out)] == [("ten", "10"), ("nine", "9"), ("two", "2")]


def test_order_ties_broken_by_level_then_service_then_message(tmp_path):
    rows = (
        _events("WARN", "a", "m", 1)
        + _events("ERROR", "z", "m", 1)
        + _events("ERROR", "b", "z-msg", 1)
        + _events("ERROR", "b", "a-msg", 1)
        + _events("ERROR", "a", "m", 1)
    )
    proc, out = summarise(tmp_path, lines(*rows))
    ok(proc)
    assert [(r[0], r[1], r[2]) for r in rows_of(out)] == [
        ("ERROR", "a", "m"),
        ("ERROR", "b", "a-msg"),
        ("ERROR", "b", "z-msg"),
        ("ERROR", "z", "m"),
        ("WARN", "a", "m"),
    ]


def test_order_count_beats_level(tmp_path):
    rows = _events("ERROR", "a", "m", 1) + _events("WARN", "a", "m", 3)
    proc, out = summarise(tmp_path, lines(*rows))
    ok(proc)
    assert [r[0] for r in rows_of(out)] == ["WARN", "ERROR"]


def test_order_uses_unicode_code_point_comparison(tmp_path):
    # Code point order: "Zebra" (Z=0x5A) < "apple" (a=0x61) < "éclair" (U+00E9).
    # Locale-aware / case-insensitive collation would give a different order.
    rows = (
        _events("INFO", "a", "éclair", 1)
        + _events("INFO", "a", "apple", 1)
        + _events("INFO", "a", "Zebra", 1)
        + _events("INFO", "a", "", 1)  # empty string sorts first
    )
    proc, out = summarise(tmp_path, lines(*rows))
    ok(proc)
    assert [r[2] for r in rows_of(out)] == ["", "Zebra", "apple", "éclair"]


def test_order_prefix_sorts_before_longer_level(tmp_path):
    rows = _events("WARNING", "a", "m", 1) + _events("WARN", "a", "m", 1)
    proc, out = summarise(tmp_path, lines(*rows))
    ok(proc)
    assert [r[0] for r in rows_of(out)] == ["WARN", "WARNING"]


def test_order_independent_of_input_row_order(tmp_path):
    rows = (
        _events("INFO", "db", "c", 2)
        + _events("ERROR", "api", "b", 2)
        + _events("INFO", "web", "a", 5)
        + _events("WARN", "db", "d", 1)
    )
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    pa, oa = summarise(a, lines(*rows))
    pb, ob = summarise(b, lines(*rows[::-1]))
    ok(pa)
    ok(pb)
    # Row order must not matter for ordering or for counts. (first/last are
    # identical here because the same timestamps are present either way.)
    assert oa == ob


# --------------------------------------------------------------------------
# 12. CSV escaping and special characters; file format
# --------------------------------------------------------------------------
def test_output_quotes_commas_quotes_and_newlines_minimally(tmp_path):
    text = lines(
        '2026-03-01T10:00:00Z,INFO,db,"has, comma"',
        '2026-03-01T10:00:01Z,INFO,db,"say ""hi"""',
        "2026-03-01T10:00:02Z,INFO,db,plain",
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    ts1, ts2, ts3 = "2026-03-01T10:00:00Z", "2026-03-01T10:00:01Z", "2026-03-01T10:00:02Z"
    assert out == (
        OUT_HEADER
        + f'INFO,db,"has, comma",1,{ts1},{ts1}\n'
        + f"INFO,db,plain,1,{ts3},{ts3}\n"
        + f'INFO,db,"say ""hi""",1,{ts2},{ts2}\n'
    )


def test_input_quoted_fields_with_commas_quotes_newlines_roundtrip(tmp_path):
    msg = 'a, "b"\nc'  # newline inside quotes collapses to a space after normalisation
    text = lines('2026-03-01T10:00:00Z,INFO,"d,b","a, ""b""\nc"')
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert out.endswith("\n")
    r = rows_of(out)
    assert r == [["INFO", "d,b", 'a, "b" c', "1", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00Z"]]
    assert msg  # (documenting the raw value used above)


def test_non_ascii_text_preserved_utf8_output_without_bom(tmp_path):
    text = lines("2026-03-01T10:00:00Z,info,Café,Привіт  світ ✓")
    proc, out = summarise(tmp_path, text)
    ok(proc)
    raw = (tmp_path / "summary.csv").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert rows_of(out)[0][:3] == ["INFO", "café", "Привіт світ ✓"]


def test_output_uses_lf_line_endings_and_trailing_newline(tmp_path):
    proc, _ = summarise(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m", "2026-03-01T10:00:01Z,WARN,db,m"))
    ok(proc)
    raw = (tmp_path / "summary.csv").read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert raw.count(b"\n") == 3  # header + 2 rows


def test_output_header_exact(tmp_path):
    proc, out = summarise(tmp_path, lines("2026-03-01T10:00:00Z,INFO,db,m"))
    ok(proc)
    assert out.splitlines()[0] == "level,service,message,count,first_seen,last_seen"


def test_leading_bom_in_input_is_ignored(tmp_path):
    payload = b"\xef\xbb\xbf" + lines("2026-03-01T10:00:00Z,INFO,db,m").encode()
    proc, out = summarise(tmp_path, payload)
    ok(proc)
    assert out == OUT_HEADER + "INFO,db,m,1,2026-03-01T10:00:00Z,2026-03-01T10:00:00Z\n"


def test_crlf_input_line_endings_accepted(tmp_path):
    payload = (HEADER + "\r\n2026-03-01T10:00:00Z,INFO,db,m\r\n2026-03-01T10:00:01Z,INFO,db,m\r\n").encode()
    proc, out = summarise(tmp_path, payload)
    ok(proc)
    assert out == OUT_HEADER + "INFO,db,m,2,2026-03-01T10:00:00Z,2026-03-01T10:00:01Z\n"


def test_input_without_trailing_newline_accepted(tmp_path):
    proc, out = summarise(tmp_path, HEADER + "\n2026-03-01T10:00:00Z,INFO,db,m")
    ok(proc)
    assert len(rows_of(out)) == 1


def test_column_order_irrelevant_and_extra_columns_ignored(tmp_path):
    text = (
        "message,extra,service,level,timestamp,other\n"
        "hello,x,DB,info,2026-03-01T10:00:00Z,y\n"
        "hello,zzz,db,INFO,2026-03-01T10:00:05Z,w\n"
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert rows_of(out) == [["INFO", "db", "hello", "2", "2026-03-01T10:00:00Z", "2026-03-01T10:00:05Z"]]


# --------------------------------------------------------------------------
# blank lines and record numbering
# --------------------------------------------------------------------------
def test_blank_lines_ignored_silently_and_not_counted_in_record_numbers(tmp_path):
    text = (
        HEADER + "\n"
        "\n"
        "2026-03-01T10:00:00Z,INFO,db,m\n"
        "\n"
        "\n"
        "bad,INFO,db,m\n"  # record 3 (header=1, first data=2), blank lines not counted
        "\n"
    )
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert len(rows_of(out)) == 1
    assert stderr_lines(proc) == ["record 3: bad timestamp", "skipped: 1"]


def test_whitespace_only_line_is_not_blank_so_it_is_a_record(tmp_path):
    # "   " has characters other than the terminator => a record with 1 field.
    text = HEADER + "\n   \n2026-03-01T10:00:00Z,INFO,db,m\n"
    proc, out = summarise(tmp_path, text)
    ok(proc)
    assert len(rows_of(out)) == 1
    assert stderr_lines(proc) == ["record 2: wrong field count", "skipped: 1"]


def test_record_numbers_count_records_not_physical_lines(tmp_path):
    text = (
        HEADER + "\n"
        '2026-03-01T10:00:00Z,INFO,db,"multi\nline\nmessage"\n'  # record 2 spans 3 lines
        "bad,INFO,db,m\n"  # record 3
    )
    proc, _out = summarise(tmp_path, text)
    ok(proc)
    assert stderr_lines(proc) == ["record 3: bad timestamp", "skipped: 1"]


# --------------------------------------------------------------------------
# --min-count N (spec amendment)
# --------------------------------------------------------------------------
SPEC_EXAMPLE = lines(
    "2026-03-01T10:00:00Z,error,API,Timeout  on /login",
    "2026-03-01T10:05:00Z,ERROR,api,Timeout on /login",
    "2026-03-01T10:02:00+00:00,info,db,Connected",
    "2026-03-01T10:03:00,,db,Connected",
    "not-a-date,INFO,db,Connected",
    '2026-03-01T11:59:00+02:00,error,api," Timeout on /login "',
    '2026-03-01T10:01:30.750Z,warn,web,"Slow, very slow"',
    "2026-03-01T10:04:00Z,info,db,Connected",
)


def run_min_count(tmp_path, *flags, text=SPEC_EXAMPLE):
    src = write_input(tmp_path, text)
    out = tmp_path / "summary.csv"
    proc = run_cli(src, "-o", out, *flags, cwd=tmp_path)
    return proc, (out.read_bytes().decode("utf-8") if out.exists() else None)


def test_min_count_omitted_matches_spec_example_exactly(tmp_path):
    proc, out = run_min_count(tmp_path)
    assert proc.returncode == 0
    assert out == (
        OUT_HEADER
        + "ERROR,api,Timeout on /login,3,2026-03-01T09:59:00Z,2026-03-01T10:05:00Z\n"
        + "INFO,db,Connected,2,2026-03-01T10:02:00Z,2026-03-01T10:04:00Z\n"
        + "UNKNOWN,db,Connected,1,2026-03-01T10:03:00Z,2026-03-01T10:03:00Z\n"
        + 'WARN,web,"Slow, very slow",1,2026-03-01T10:01:30Z,2026-03-01T10:01:30Z\n'
    )
    assert proc.stderr == b"record 6: bad timestamp\nskipped: 1\n"


def test_min_count_one_is_byte_identical_to_omitted(tmp_path):
    _, base = run_min_count(tmp_path)
    proc, out = run_min_count(tmp_path, "--min-count", "1")
    assert proc.returncode == 0
    assert out == base


def test_min_count_two_keeps_groups_with_count_two_or_more_in_order(tmp_path):
    proc, out = run_min_count(tmp_path, "--min-count", "2")
    assert proc.returncode == 0
    assert [r[:4] for r in rows_of(out)] == [
        ["ERROR", "api", "Timeout on /login", "3"],
        ["INFO", "db", "Connected", "2"],
    ]


def test_min_count_boundary_is_inclusive(tmp_path):
    _, out = run_min_count(tmp_path, "--min-count", "3")
    assert [r[3] for r in rows_of(out)] == ["3"]
    _, out = run_min_count(tmp_path, "--min-count", "4")
    assert out == OUT_HEADER


def test_min_count_equals_form_accepted(tmp_path):
    proc, out = run_min_count(tmp_path, "--min-count=2")
    assert proc.returncode == 0
    assert len(rows_of(out)) == 2


def test_min_count_may_precede_input(tmp_path):
    src = write_input(tmp_path, SPEC_EXAMPLE)
    out = tmp_path / "summary.csv"
    proc = run_cli("--min-count", "3", src, "-o", out, cwd=tmp_path)
    assert proc.returncode == 0
    assert len(rows_of(out.read_text(encoding="utf-8"))) == 1


def test_min_count_huge_value_gives_header_only_exit_0(tmp_path):
    proc, out = run_min_count(tmp_path, "--min-count", str(10**12))
    assert proc.returncode == 0
    assert out == OUT_HEADER


def test_min_count_does_not_change_skipped_messages(tmp_path):
    proc, _ = run_min_count(tmp_path, "--min-count", "3")
    assert proc.stdout == b""
    assert proc.stderr == b"record 6: bad timestamp\nskipped: 1\n"


def test_min_count_does_not_change_surviving_row_values(tmp_path):
    _, full = run_min_count(tmp_path)
    _, filtered = run_min_count(tmp_path, "--min-count", "2")
    assert rows_of(filtered) == [r for r in rows_of(full) if int(r[3]) >= 2]


def test_min_count_filters_after_aggregation_not_per_row(tmp_path):
    # Three rows in different notations aggregate into one group of 3.
    text = lines(
        "2026-03-01T10:00:00Z,info,db,Up",
        "2026-03-01T12:00:00+02:00,INFO,DB, Up ",
        "2026-03-01T10:00:00,info,db,Up",
    )
    _, out = run_min_count(tmp_path, "--min-count", "3", text=text)
    assert [r[3] for r in rows_of(out)] == ["3"]


def test_min_count_with_header_only_input_gives_header_only(tmp_path):
    proc, out = run_min_count(tmp_path, "--min-count", "2", text=lines())
    assert proc.returncode == 0
    assert out == OUT_HEADER


def test_min_count_does_not_mask_file_level_errors(tmp_path):
    proc, out = run_min_count(tmp_path, "--min-count", "2", text=b"")
    assert proc.returncode == 1
    assert proc.stderr == b"error: empty input file\n"
    assert out is None


@pytest.mark.parametrize("value", ["0", "-1", "abc", "2.5", "", "1e3", "0x2", " "])
def test_min_count_invalid_value_exit_2_and_no_output(tmp_path, value):
    proc, out = run_min_count(tmp_path, "--min-count", value)
    assert proc.returncode == 2
    assert proc.stdout == b""
    assert proc.stderr != b""
    assert out is None


def test_min_count_missing_value_exit_2_and_no_output(tmp_path):
    src = write_input(tmp_path, SPEC_EXAMPLE)
    proc = run_cli(src, "--min-count", cwd=tmp_path)
    assert proc.returncode == 2
    assert not (tmp_path / "summary.csv").exists()


def test_help_mentions_min_count(tmp_path):
    proc = run_cli("--help", cwd=tmp_path)
    assert proc.returncode == 0
    assert b"--min-count" in proc.stdout
