# Changelog

## v1.0.0 - 2026-12-13

First tagged release.

Fixed:

- A failing test that disappeared between the two runs was invisible. The tool said "nothing new is failing" and showed only the tests that had started passing, so deleting a failing test looked exactly like fixing it. It now lists those tests under "Gone since the baseline", counts how many of them were failing, and says so in the summary line. Found by deleting a failing test from a fixture report and reading the output.
- "1 tests before" now reads as singular.

Added:

- `gone` and `gone_failing` in the `--json` counts, and the `gone` list itself.
- Three tests for the vanished-test case (25 tests, up from 22).
- Continuous integration on Python 3.8 and 3.12.

Changed:

- The README says how the tool performs on a large report: about 0.12 seconds for two 20,000-test reports.

Unchanged:

- The new-failure comparison, the buckets for still failing and fixed, and the exit codes.

## v1.0.1 - 2026-12-13

No change to the tool. The claim on the first line now has a test that runs it.

Added:

- A test that runs pytest twice on the same file, once with two tests broken and one already broken in both, then checks the tool names exactly the two new failures, keeps the third under "still failing", and reports nothing as gone. The suite had one real-pytest test and it only read a report; nothing proved that the comparison, which is the whole tool, is right on reports pytest actually wrote. Checked that it has teeth by making the tool count a still-failing test as new: four tests fail, this one among them.

- CI now installs pytest. Both real-report tests skip themselves when it is absent, which meant the only tests that touch real pytest output never ran on the machine everyone looks at.

- 26 tests, up from 25.
