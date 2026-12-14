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

## v1.0.2 - 2026-12-13

No change to the tool. The new test in v1.0.1 could compare a run with itself.

The first version of the before-and-after test wrote two versions of the suite that were exactly the same size, and ran pytest on each within the same second. Python caches bytecode by size and modification time to the second, so on Python 3.8 CI the second run reused the first run's cache: the reports were identical, the tool correctly found no new failures, and the test failed on a tool that was right. It was caught because CI runs 3.8 and 3.12 and the two disagreed.

The second version is now a different length and the pytest runs have bytecode writing switched off, so the two runs cannot share a cache. The counts are asserted before the exit code, because if the second run does not happen the counts say so and the exit code does not.

This is the second time in a day that a test which looked like proof was not: the first was the real-pytest tests skipping themselves on CI, and both were found by asking whether the test runs where it is watched, and whether it can pass while measuring nothing.

## v1.0.3 - 2026-12-14

The number of tests on the tests line is now checked.

Added:

- A test that reads the count out of README.md and compares it with the number of tests the suite actually runs. Writing the number down and never checking it is how a page ends up claiming a count the suite has left behind; adding a test now fails until the README says the new number. Teeth checked by adding a throwaway test and watching it fail.

- 27 tests, up from 26.

## v1.0.4 - 2026-12-14

"No dependencies" is now checked rather than stated.

Added:

- Two tests: the repository holds exactly one Python file, and every import in it is in the standard library. A third-party import would only have shown up when someone ran the tool on a machine without that package. The import check skips itself on Python before 3.10, where `sys.stdlib_module_names` does not exist, and CI runs 3.12 as well.

- 29 tests, up from 27.

## v1.0.5 - 2026-12-14

The example output says what it is.

Changed:

- The block on the first screen read as a real run of a file you could reproduce, and nothing checked it. It is now labelled as an illustration of the report's shape, next to a sentence saying the tests build real pytest reports and check the work itself. A number that reads like a measurement and is not one is the fault this estate has been fixing all week.
