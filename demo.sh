#!/bin/sh
# Write two JUnit reports by hand, one before a change and one after, and show
# what failure-diff says about the difference. Nothing outside a temp
# directory is touched, and pytest is not needed.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

cat > "$work/before.xml" <<'XML'
<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="5">
<testcase classname="tests.test_upload" name="test_small_file" />
<testcase classname="tests.test_upload" name="test_large_file"><failure message="TimeoutError: no response after 30s">traceback</failure></testcase>
<testcase classname="tests.test_parse" name="test_empty"><failure message="IndexError: list index out of range">traceback</failure></testcase>
<testcase classname="tests.test_parse" name="test_quoted_comma" />
<testcase classname="tests.test_cli" name="test_help" />
</testsuite></testsuites>
XML

cat > "$work/after.xml" <<'XML'
<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="5">
<testcase classname="tests.test_upload" name="test_small_file" />
<testcase classname="tests.test_upload" name="test_large_file"><failure message="TimeoutError: no response after 30s">traceback</failure></testcase>
<testcase classname="tests.test_parse" name="test_empty" />
<testcase classname="tests.test_parse" name="test_quoted_comma"><failure message="AssertionError: expected 2 rows, got 3">traceback</failure></testcase>
<testcase classname="tests.test_cli" name="test_help" />
</testsuite></testsuites>
XML

echo "Two runs of the same suite. One test was fixed, one broke, one was"
echo "already broken before the change. What is new?"
echo
python3 "$here/failure_diff.py" "$work/before.xml" "$work/after.xml" || true
echo
echo "Exit code 1 means something new is failing. failure-diff changed nothing;"
echo "it only compares the two reports."
