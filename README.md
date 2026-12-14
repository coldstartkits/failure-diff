# failure-diff

![tests](https://github.com/coldstartkits/failure-diff/actions/workflows/tests.yml/badge.svg)

Twelve tests are failing and you changed one file. Which of them are yours?

For anyone staring at a red suite after a change and needing the two failures they caused, not the ten that were already broken. pytest tells you what failed. It does not tell you what failed last time, so you end up scrolling CI history and guessing.

```
pytest --junitxml=before.xml      # on the green commit, or before your change
...your change...
pytest --junitxml=after.xml
python3 failure_diff.py before.xml after.xml
```

That output is an illustration of the shape of the report, not a run of two files you can reproduce. The tests run pytest for real and check the comparison itself.

```
failure-diff: before.xml -> after.xml

2 failing before, 2 now (5 tests before, 5 now).

NEW, and not failing in the baseline: 1
  tests.test_parse::test_quoted_comma
      AssertionError: expected 2 rows, got 3
      (passed in the baseline)

No longer failing: 1
  tests.test_parse::test_empty

Still failing, as in the baseline: 1
  tests.test_upload::test_large_file
```

Exit codes: `0` nothing new is failing, `1` there are new failures, `2` a report could not be read. `--json` for machines, `--limit N` to cap each list. One file, standard library only, Python 3.8 or newer.

Run `./demo.sh` to see it on two reports written by hand; no pytest needed for that.

## A test that disappeared is not a fixed test

If a test was failing in the baseline and is missing from the current run, it was renamed, moved, or deleted, and the last of those is the quietest way to make a suite green. The tool lists those tests under "Gone since the baseline", says how many of them were failing, and the summary line says it too, so a vanishing failure never reads as an all-clear.

## Why compare reports and not terminal output

pytest's text output has no stable test identity: names wrap, parameter ids contain spaces, and the summary line is truncated. JUnit XML gives every testcase a `classname` and `name`, which together are the same id on every run, so "this failed now and passed before" is a lookup rather than a guess.

That is also why the two runs have to be produced the same way. A baseline taken with `-k upload` only contains the upload tests, so everything else looks new when the full suite runs. Same flags, same paths, same selection.

## What it does not do

- **It cannot tell a regression from a flaky test.** A test that fails one run in ten is reported as new on the run where it happens to fail, because that is what the reports say. If you need certainty, compare against a run of the same commit rather than the previous commit.
- **It does not decide whether a failure matters.** It compares two reports and sorts the difference. Whether the baseline is a fair one, and whether a red test is your problem, is your judgement.
- **A renamed or re-parameterised test looks new**, and its old name shows up as gone. That is honest about the data and occasionally noisy about the truth.
- **It reads JUnit XML only**, from `pytest --junitxml` or anything else that writes the same format. It does not read `pytest -q` text, and it does not read the traceback beyond the one-line message.
- **It ignores timing, warnings, xfail reasons and the order tests ran in.** If you want to know which test got slower, that is a different report and a different tool.

## If it says something is new and you do not believe it

Check three things in this order: whether the test is flaky (run the current commit twice), whether the baseline was produced with the same flags and paths, and whether the test or its parameters were renamed. Those three cover almost every false alarm this tool can produce.

## Free, and no product behind it

This is the whole tool, not a sample of one. There is nothing to buy, no account and no email. It is the comparison we run before believing a red suite, published under the MIT licence because "was this already broken?" is a question every developer asks weekly.

## Tests

```
python3 -m unittest discover -s tests
```

29 tests. Most of them build JUnit reports in a temp directory and cover the cases that matter: a failure that passed before, a test that was not in the baseline at all, a fixed test, a failure that became a skip, a rerun writing the same test twice, nested `<testsuites>`, `<error>` versus `<failure>`, and every exit code. Two run pytest for real. One reads the report it writes; the other runs the same file twice, once with two tests broken and one already broken in both, and checks the tool names the two as yours and the third as not, which is the claim on the first line of this page. Both skip themselves when pytest is not installed, so CI installs it and they always run there.

Requires Python 3.8 or newer. No dependencies, no build step.

## Licence

MIT, see `LICENSE`.
