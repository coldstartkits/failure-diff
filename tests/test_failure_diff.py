import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import failure_diff  # noqa: E402


def junit(*cases, wrapper=False):
    """Build a JUnit XML document from (classname, name, status, message) tuples."""
    body = []
    for classname, name, status, message in cases:
        attrs = 'classname="%s" name="%s"' % (classname, name)
        if status == "failed":
            body.append('<testcase %s><failure message="%s">traceback</failure></testcase>'
                        % (attrs, message))
        elif status == "error":
            body.append('<testcase %s><error message="%s">traceback</error></testcase>'
                        % (attrs, message))
        elif status == "skipped":
            body.append('<testcase %s><skipped message="%s"/></testcase>' % (attrs, message))
        else:
            body.append('<testcase %s/>' % attrs)
    suite = '<testsuite name="pytest" tests="%d">%s</testsuite>' % (len(cases), "".join(body))
    if wrapper:
        return '<?xml version="1.0" encoding="utf-8"?><testsuites>%s</testsuites>' % suite
    return '<?xml version="1.0" encoding="utf-8"?>%s' % suite


class ReportCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = failure_diff.main(["failure_diff.py"] + list(args))
        return code, out.getvalue(), err.getvalue()


class NewFailures(ReportCase):
    def test_failure_that_passed_before_is_new(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "failed", "3 != 4")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual([row["test"] for row in result["new_failures"]], ["tests.test_a::test_one"])
        self.assertIn("3 != 4", result["new_failures"][0]["message"])

    def test_test_missing_from_the_baseline_is_new_and_says_so(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_two", "failed", "boom")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(result["new_failures"][0]["note"], "test not in the baseline")

    def test_new_failure_exits_one(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        code, out, _ = self.run_tool(before, after)
        self.assertEqual(code, 1)
        self.assertIn("NEW", out)
        self.assertIn("tests.test_a::test_one", out)

    def test_error_counts_as_a_failure(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "error", "ImportError")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(len(result["new_failures"]), 1)

    def test_still_failing_is_not_reported_as_new(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        code, out, _ = self.run_tool(before, after)
        self.assertEqual(code, 0)
        self.assertIn("Still failing", out)
        self.assertIn("Nothing new is failing", out)

    def test_a_failing_test_that_disappeared_is_reported(self):
        before = self.write("before.xml", junit(("tests.test_b", "test_deleted", "failed", "boom"),
                                                ("tests.test_a", "test_one", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "passed", "")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(result["counts"]["gone"], 1)
        self.assertEqual(result["counts"]["gone_failing"], 1)
        self.assertEqual(result["gone"][0]["test"], "tests.test_b::test_deleted")
        self.assertEqual(result["gone"][0]["was"], "failed")

    def test_a_vanished_failure_is_not_a_new_failure(self):
        before = self.write("before.xml", junit(("tests.test_b", "test_deleted", "failed", "boom")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "passed", "")))
        code, out, _ = self.run_tool(before, after)
        self.assertEqual(code, 0)
        self.assertIn("is not in this run", out)
        self.assertIn("looks exactly like a fix", out)

    def test_a_passing_test_that_disappeared_is_quiet(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_old", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_new", "passed", "")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(result["counts"]["gone"], 1)
        self.assertEqual(result["counts"]["gone_failing"], 0)

    def test_fixed_test_is_listed(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "passed", "")))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(result["no_longer_failing"][0]["test"], "tests.test_a::test_one")
        self.assertEqual(result["no_longer_failing"][0]["now"], "passed")

    def test_failure_that_became_a_skip_says_it_is_now_skipped(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "skipped", "no db")))
        code, out, _ = self.run_tool(before, after)
        self.assertEqual(code, 0)
        self.assertIn("now skipped", out)

    def test_same_report_twice_is_clean(self):
        path = self.write("same.xml", junit(("tests.test_a", "test_one", "failed", "boom")))
        code, _, _ = self.run_tool(path, path)
        self.assertEqual(code, 0)


class Parsing(ReportCase):
    def test_nested_testsuites_root_is_read(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "passed", ""), wrapper=True))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "failed", "boom"), wrapper=True))
        result = failure_diff.diff(failure_diff.read_report(before), failure_diff.read_report(after))
        self.assertEqual(len(result["new_failures"]), 1)

    def test_last_result_wins_when_a_test_appears_twice(self):
        # pytest-rerunfailures writes one testcase per attempt, oldest first.
        text = junit(("tests.test_a", "test_one", "failed", "flaky"),
                     ("tests.test_a", "test_one", "passed", ""))
        report = failure_diff.read_report(self.write("rerun.xml", text))
        self.assertEqual(report["tests.test_a::test_one"]["status"], "passed")

    def test_missing_classname_falls_back_to_the_name(self):
        text = ('<?xml version="1.0"?><testsuite><testcase name="test_alone">'
                '<failure message="x"/></testcase></testsuite>')
        report = failure_diff.read_report(self.write("bare.xml", text))
        self.assertEqual(list(report), ["test_alone"])

    def test_skipped_test_is_not_a_failure(self):
        text = junit(("tests.test_a", "test_one", "skipped", "no db"))
        report = failure_diff.read_report(self.write("skip.xml", text))
        self.assertEqual(report["tests.test_a::test_one"]["status"], "skipped")


class Errors(ReportCase):
    def test_missing_file_exits_two(self):
        code, _, err = self.run_tool(os.path.join(self.tmp, "nope.xml"),
                                     os.path.join(self.tmp, "nope2.xml"))
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_malformed_xml_exits_two(self):
        bad = self.write("bad.xml", "<testsuite><testcase")
        good = self.write("good.xml", junit(("tests.test_a", "test_one", "passed", "")))
        code, _, err = self.run_tool(bad, good)
        self.assertEqual(code, 2)
        self.assertIn("not readable as XML", err)

    def test_xml_without_testcases_exits_two(self):
        empty = self.write("empty.xml", "<testsuite></testsuite>")
        good = self.write("good.xml", junit(("tests.test_a", "test_one", "passed", "")))
        code, _, err = self.run_tool(empty, good)
        self.assertEqual(code, 2)
        self.assertIn("no <testcase>", err)

    def test_one_argument_is_a_usage_error(self):
        good = self.write("good.xml", junit(("tests.test_a", "test_one", "passed", "")))
        code, _, err = self.run_tool(good)
        self.assertEqual(code, 2)
        self.assertIn("usage:", err)

    def test_unknown_option_exits_two(self):
        code, _, _ = self.run_tool("--show-me-everything")
        self.assertEqual(code, 2)

    def test_bad_limit_exits_two(self):
        code, _, err = self.run_tool("a.xml", "b.xml", "--limit", "lots")
        self.assertEqual(code, 2)
        self.assertIn("--limit", err)


class Output(ReportCase):
    def test_json_has_the_documented_shape(self):
        before = self.write("before.xml", junit(("tests.test_a", "test_one", "failed", "old"),
                                               ("tests.test_a", "test_two", "passed", "")))
        after = self.write("after.xml", junit(("tests.test_a", "test_one", "failed", "old"),
                                             ("tests.test_a", "test_two", "failed", "new")))
        code, out, _ = self.run_tool(before, after, "--json")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        for key in ("baseline", "current", "new_failures", "no_longer_failing",
                    "still_failing", "gone", "counts"):
            self.assertIn(key, payload)
        self.assertEqual(payload["counts"]["before_failing"], 1)
        self.assertEqual(payload["counts"]["after_failing"], 2)
        self.assertEqual(payload["counts"]["new_failures"], 1)
        self.assertEqual(payload["new_failures"][0]["test"], "tests.test_a::test_two")

    def test_limit_caps_the_listing(self):
        cases = [("tests.test_a", "test_%02d" % index, "failed", "boom") for index in range(5)]
        before = self.write("before.xml", junit(("tests.test_a", "test_00", "passed", "")))
        after = self.write("after.xml", junit(*cases))
        code, out, _ = self.run_tool(before, after, "--limit", "2")
        self.assertEqual(code, 1)
        self.assertIn("... and 3 more", out)

    def test_help_exits_zero(self):
        code, out, _ = self.run_tool("--help")
        self.assertEqual(code, 0)
        self.assertIn("failure-diff", out)


class RealPytest(unittest.TestCase):
    """One check against a report pytest actually wrote, when pytest is here."""

    def test_real_pytest_junit_round_trip(self):
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest is not installed")

        tmp = tempfile.mkdtemp()
        try:
            test_file = os.path.join(tmp, "test_sample.py")
            with open(test_file, "w", encoding="utf-8") as handle:
                handle.write(textwrap.dedent('''
                    def test_passes():
                        assert True

                    def test_fails():
                        assert 3 == 4
                ''').lstrip())
            report = os.path.join(tmp, "run.xml")
            subprocess.run([sys.executable, "-m", "pytest", test_file, "-q",
                            "--junitxml=" + report], cwd=tmp,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            results = failure_diff.read_report(report)
            self.assertEqual(results["test_sample::test_passes"]["status"], "passed")
            self.assertEqual(results["test_sample::test_fails"]["status"], "failed")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class RealBeforeAndAfter(unittest.TestCase):
    """The claim in the first line, run end to end with pytest.

    Two real runs of the same file, the second with two tests broken and one
    already broken in both. The tool has to name those two as yours and the
    third as not, which is the whole promise; a hand-written XML pair can only
    prove the comparison, not that it reads what pytest actually writes.
    """

    def setUp(self):
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest is not installed")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write_suite(self, phase, edited_ok, other_ok):
        # The phase line makes the second version a different length. Without
        # it the two files are the same size, and bytecode written during the
        # first run can be reused by the second when both land in the same
        # second, which makes this test compare a run with itself and prove
        # nothing. Bytecode writing is switched off in run_pytest too.
        with open(os.path.join(self.tmp, "test_sample.py"), "w", encoding="utf-8") as handle:
            handle.write("# %s\n" % phase)
            handle.write(textwrap.dedent("""
                def test_stable():
                    assert 1 + 1 == 2


                def test_old_problem():
                    assert "2024-01-31" == "2024-02-01"


                def test_edited():
                    assert %s


                def test_other():
                    assert %s


                def test_untouched():
                    assert sorted([2, 1]) == [1, 2]
            """).lstrip() % (edited_ok, other_ok))

    def run_pytest(self, name):
        report = os.path.join(self.tmp, name)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        subprocess.run([sys.executable, "-m", "pytest", "-q", "--junitxml=" + report],
                       cwd=self.tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return report

    def test_two_new_failures_are_named_and_the_old_one_is_not(self):
        self.write_suite("before", "2 + 2 == 4", "len([1]) == 1")
        before = self.run_pytest("before.xml")
        self.write_suite("after", "2 + 2 == 5", "len([1]) == 2")
        after = self.run_pytest("after.xml")

        out = io.StringIO()
        with redirect_stdout(out):
            code = failure_diff.main(["failure_diff.py", before, after, "--json"])
        payload = json.loads(out.getvalue())

        # The counts come first. If the second run did not really happen they
        # say so; the exit code alone would only say "something is off".
        self.assertEqual(payload["counts"]["before_failing"], 1)
        self.assertEqual(payload["counts"]["after_failing"], 3)
        self.assertEqual(code, 1)

        named = sorted(entry["test"].split("::")[-1] for entry in payload["new_failures"])
        self.assertEqual(named, ["test_edited", "test_other"])
        still = sorted(entry["test"].split("::")[-1] for entry in payload["still_failing"])
        self.assertEqual(still, ["test_old_problem"])
        self.assertEqual(payload["gone"], [])


def count_tests(suite):
    total = 0
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            total += count_tests(item)
        else:
            total += 1
    return total


class TheReadmeCount(unittest.TestCase):
    """The number of tests in the README has to be the number this suite runs.

    It is the first number a stranger reads on the tests line. Writing it down
    and never checking it is how a page ends up claiming a count the suite has
    left behind; adding a test now fails until the README says the new number.
    """

    def test_the_readme_states_the_number_of_tests_this_suite_runs(self):
        here = os.path.dirname(os.path.abspath(__file__))
        readme = open(os.path.join(here, "..", "README.md"), encoding="utf-8").read()
        claimed = int(re.search(r"(\d+) tests\.", readme).group(1))
        self.assertEqual(count_tests(unittest.defaultTestLoader.discover(here)), claimed)


class TheDependencies(unittest.TestCase):
    """The README says "No dependencies". This checks the sentence.

    A third-party import would only show up when someone ran the tool on a
    machine without that package, which is the worst possible time to find out.
    """

    def test_it_is_one_file(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        modules = sorted(name for name in os.listdir(root) if name.endswith(".py"))
        self.assertEqual(modules, ["failure_diff.py"])

    def test_it_imports_only_the_standard_library(self):
        import ast
        import sys
        if not hasattr(sys, "stdlib_module_names"):
            self.skipTest("sys.stdlib_module_names arrived in Python 3.10")
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        tree = ast.parse(open(os.path.join(root, "failure_diff.py"), encoding="utf-8").read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        outside = sorted(name for name in names if name not in sys.stdlib_module_names)
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
