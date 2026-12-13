# K 5.W.9 - By-hand vs by-agent comparison

## What both produced

I compared `logsum-sandbox` (S, supervised, `911b5ee`) with `logsum-agent-replay` (A, autonomous, working files on `6bb897c`). Both used the same rules and byte-identical `spec.md`. Neither checkout includes the later `--min-count` feature.

Both CLIs group events by level, service and message. For example, a blank level and `unknown` join the same `UNKNOWN` group. Both versions reproduced both sample reports byte for byte.

| Metric | S | A |
|---|---|---|
| `src/logsum.py` lines, total / nonblank | 156 / 130 | 162 / 136 |
| Functions (`def` in the implementation) | 8 | 8 |
| Test functions / collected cases | 63 / 128 | 43 / 93 |
| Ruff 0.17.7 | Passed | Passed |
| Local pytest 9.2.0, own suite | 128 passed | 93 passed |
| Other suite | 93 passed | 128 passed |
| GitHub Actions, push and pull request | Python 3.11, checkout/setup-python v7/v7 | Python 3.11, v4/v5 |
| Server evidence | [128 passed on 3.11.18](https://github.com/AleksandrKu/logsum-sandbox/actions/runs/49152664630) | No run recorded |
| Development time | Not recorded | Reported 19:28:18–about 19:31 UTC, build only |
| Human involvement | Spec sign-off, staged reviews, refactor approval | Plan and tool installation approved; no separate answers to D2–D6 |

I ran each pair in a fresh directory. I checked file hashes and the module path used by every CLI process.

| Code | Tests | Python | Collected | Passed | Failed | Skipped | Seconds |
|---|---|---|---:|---:|---:|---:|---:|
| S | S | 3.14.6 | 128 | 128 | 0 | 0 | 8.87 |
| A | A | 3.14.6 | 93 | 93 | 0 | 0 | 6.77 |
| A | S | 3.14.6 | 128 | 128 | 0 | 0 | 10.57 |
| S | A | 3.14.6 | 93 | 93 | 0 | 0 | 5.93 |

## Where the agent saved time

The agent combined coding, tests, lint fixes and refactoring in one approved plan. This reduced handoffs. I cannot measure hours saved: the agent excluded planning time, and I have no comparable supervised total (A `provenance.md:4-13`).

## Where the agent went wrong or shorter

**Critical:** I gave the input file a second name using a hard link. S checked file identity and refused to write. A compared paths, returned success and replaced the input with the report (S `src/logsum.py:121-125`, A `src/logsum.py:129-138`).

**Critical for both:** I limited writes to 16 bytes. Both returned exit code 1 but left a partial report, even over an existing file. This breaks `spec.md:63` (S `src/logsum.py:107-118`, A `src/logsum.py:134-138`).

**Major:** A reused the output path in its row-order test and ignored both exit codes. A failed second run could leave the first result in place. S used separate directories and checked both runs (A `tests/test_logsum.py:23-29,87-92`, S `tests/test_logsum.py:739-756`).

## What the agent did better

A separated row validation from grouping and read CSV rows one at a time. S built a list of all rows (A `src/logsum.py:72-104`, S `src/logsum.py:68,89-100`). A also tested symbolic links and a write error after a skipped row (A `tests/test_logsum.py:494-515`).

## What I learned about supervised vs async

The four green runs show agreement on tested cases. They missed both data-loss risks. I trust the supervised suite more because it tested from a separate session and checked more ways to use the CLI (S `test-notes.md:3-22`, `tests/test_logsum.py:555-582`).

The replay was not fully independent. Both specs already described when to print skipped rows. The agent followed that advice (`spec.md:214-215`, A `provenance.md:9`).

## What I would do differently next time

I would start with S, fix output safety and keep A's extra tests. I would delegate routine coding, linting and test runs for a stable contract. I would keep file safety, unclear requirements and release approval under human control.

Next time I would remove implementation hints from the experiment, write independent failure tests first and verify both builds on Python 3.11. I would record planning, execution and review time separately.
