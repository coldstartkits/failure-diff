#!/usr/bin/env python3
"""failure-diff: which of these test failures are mine?

Compares two pytest JUnit XML reports and sorts the difference into the
failures that are new since the baseline, the ones that were already there,
and the ones that now pass. Read-only, standard library only.

    pytest --junitxml=before.xml
    ...make a change...
    pytest --junitxml=after.xml
    python3 failure_diff.py before.xml after.xml

Exit codes: 0 nothing new is failing, 1 there are new failures, 2 could not
read one of the reports.
"""

import json
import sys
import xml.etree.ElementTree as ET

CLEAN, NEW, ERROR = 0, 1, 2


class ReportProblem(Exception):
    """A report is missing, unreadable, or not JUnit XML."""


def one_line(text, width=90):
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[:width - 3] + "..."


def test_id(case):
    classname = case.get("classname") or ""
    name = case.get("name") or "(unnamed)"
    if classname:
        return "%s::%s" % (classname, name)
    return case.get("file") or name


def read_report(path):
    """Return {test id: {"status": ..., "message": ...}} for one JUnit XML file."""
    try:
        tree = ET.parse(path)
    except FileNotFoundError:
        raise ReportProblem("%s: no such file" % path)
    except OSError as err:
        raise ReportProblem("%s: %s" % (path, err))
    except ET.ParseError as err:
        raise ReportProblem("%s: not readable as XML (%s)" % (path, err))

    root = tree.getroot()
    cases = list(root.iter("testcase"))
    if not cases:
        raise ReportProblem("%s: no <testcase> elements; is this a JUnit XML report?" % path)

    results = {}
    for case in cases:
        status, message = "passed", ""
        for child in case:
            if child.tag in ("failure", "error"):
                status = "failed"
                message = one_line(child.get("message") or (child.text or ""))
                break
            if child.tag == "skipped":
                status = "skipped"
                message = one_line(child.get("message") or "")
        results[test_id(case)] = {"status": status, "message": message}
    return results


def diff(before, after):
    """Sort the two result sets into new failures, fixed, still failing, still passing."""
    result = {"new_failures": [], "no_longer_failing": [], "still_failing": [],
              "gone": [], "new_tests": [], "counts": {}}
    for name, now in after.items():
        was = before.get(name)
        if now["status"] == "failed":
            if was is None:
                result["new_failures"].append({"test": name, "message": now["message"],
                                               "note": "test not in the baseline"})
                result["new_tests"].append(name)
            elif was["status"] != "failed":
                result["new_failures"].append({"test": name, "message": now["message"],
                                               "note": "passed in the baseline"})
            else:
                result["still_failing"].append({"test": name, "message": now["message"]})
        elif was is not None and was["status"] == "failed":
            result["no_longer_failing"].append({"test": name, "now": now["status"]})

    # A test that was in the baseline and is missing now was renamed, moved or
    # deleted. If it was failing, that is the quietest way to make a suite green.
    for name, was in before.items():
        if name not in after:
            result["gone"].append({"test": name, "was": was["status"]})

    result["new_failures"].sort(key=lambda row: row["test"])
    result["still_failing"].sort(key=lambda row: row["test"])
    result["no_longer_failing"].sort(key=lambda row: row["test"])
    result["gone"].sort(key=lambda row: (row["was"] != "failed", row["test"]))
    result["counts"] = {
        "before_failing": sum(1 for row in before.values() if row["status"] == "failed"),
        "after_failing": sum(1 for row in after.values() if row["status"] == "failed"),
        "before_tests": len(before),
        "after_tests": len(after),
        "new_failures": len(result["new_failures"]),
        "still_failing": len(result["still_failing"]),
        "no_longer_failing": len(result["no_longer_failing"]),
        "gone": len(result["gone"]),
        "gone_failing": sum(1 for row in result["gone"] if row["was"] == "failed"),
    }
    return result


def render(result, before_path, after_path, limit=20):
    counts = result["counts"]
    out = ["failure-diff: %s -> %s" % (before_path, after_path), ""]
    out.append("%d failing before, %d now (%d %s before, %d now)."
               % (counts["before_failing"], counts["after_failing"],
                  counts["before_tests"], "test" if counts["before_tests"] == 1 else "tests",
                  counts["after_tests"]))

    if result["new_failures"]:
        out.append("")
        out.append("NEW, and not failing in the baseline: %d" % counts["new_failures"])
        for row in result["new_failures"][:limit]:
            out.append("  %s" % row["test"])
            if row["message"]:
                out.append("      %s" % row["message"])
            out.append("      (%s)" % row["note"])
        if counts["new_failures"] > limit:
            out.append("  ... and %d more; raise --limit to see them" % (counts["new_failures"] - limit))
    else:
        out.append("")
        if counts["gone_failing"]:
            out.append("Nothing new is failing, but %d %s that %s failing in the baseline %s not in "
                       "this run." % (counts["gone_failing"],
                                      "test" if counts["gone_failing"] == 1 else "tests",
                                      "was" if counts["gone_failing"] == 1 else "were",
                                      "is" if counts["gone_failing"] == 1 else "are"))
        else:
            out.append("Nothing new is failing. Every failure in this run was already in the baseline.")

    if result["no_longer_failing"]:
        out.append("")
        out.append("No longer failing: %d" % counts["no_longer_failing"])
        for row in result["no_longer_failing"][:limit]:
            suffix = "" if row["now"] == "passed" else " (now %s)" % row["now"]
            out.append("  %s%s" % (row["test"], suffix))

    if result["gone"]:
        out.append("")
        out.append("Gone since the baseline: %d" % counts["gone"])
        if counts["gone_failing"]:
            out.append("  %d of them %s failing; a deleted failing test looks exactly like a fix"
                       % (counts["gone_failing"],
                          "was" if counts["gone_failing"] == 1 else "were"))
        for row in result["gone"][:limit]:
            out.append("  %s  (was %s)" % (row["test"], row["was"]))
        if counts["gone"] > limit:
            out.append("  ... and %d more" % (counts["gone"] - limit))

    if result["still_failing"]:
        out.append("")
        out.append("Still failing, as in the baseline: %d" % counts["still_failing"])
        for row in result["still_failing"][:limit]:
            out.append("  %s" % row["test"])
        if counts["still_failing"] > limit:
            out.append("  ... and %d more" % (counts["still_failing"] - limit))
    return "\n".join(out)


def main(argv):
    paths, as_json, limit = [], False, 20
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            as_json = True
            i += 1
        elif arg in ("-h", "--help"):
            print(__doc__.strip())
            return CLEAN
        elif arg == "--limit" and i + 1 < len(args):
            value = args[i + 1]
            if not value.isdigit() or int(value) < 1:
                print("--limit needs a whole number of at least 1, got %r" % value, file=sys.stderr)
                return ERROR
            limit = int(value)
            i += 2
        elif arg.startswith("-"):
            print("unknown option: %s" % arg, file=sys.stderr)
            return ERROR
        else:
            paths.append(arg)
            i += 1

    if len(paths) != 2:
        print("usage: python3 failure_diff.py BASELINE.xml CURRENT.xml [--json] [--limit N]",
              file=sys.stderr)
        return ERROR

    try:
        before = read_report(paths[0])
        after = read_report(paths[1])
    except ReportProblem as err:
        print("failure-diff: %s" % err, file=sys.stderr)
        return ERROR

    result = diff(before, after)
    if as_json:
        result["baseline"] = paths[0]
        result["current"] = paths[1]
        print(json.dumps(result, indent=2))
    else:
        print(render(result, paths[0], paths[1], limit))
    return NEW if result["new_failures"] else CLEAN


if __name__ == "__main__":
    sys.exit(main(sys.argv))
