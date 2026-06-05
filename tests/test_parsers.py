"""Tests for report parsers."""
from __future__ import annotations

import json
from pathlib import Path

from collector import parsers


def test_parse_junit_xml(tmp_path: Path):
    xml = """<?xml version="1.0"?>
    <testsuites>
      <testsuite name="auth">
        <testcase classname="auth" name="test_login" time="1.2"/>
        <testcase classname="auth" name="test_logout" time="0.5">
          <failure message="boom">stack</failure>
        </testcase>
        <testcase classname="auth" name="test_skip" time="0">
          <skipped/>
        </testcase>
      </testsuite>
    </testsuites>"""
    f = tmp_path / "junit.xml"
    f.write_text(xml)
    execs = parsers.parse_junit_xml(f, build_id="b1", commit_sha="abc", branch="main")
    assert len(execs) == 2  # skipped excluded
    by_name = {e.test_name: e for e in execs}
    assert by_name["auth::test_login"].passed is True
    assert by_name["auth::test_logout"].passed is False
    assert by_name["auth::test_login"].build_id == "b1"


def test_parse_pytest_json(tmp_path: Path):
    data = {
        "tests": [
            {"nodeid": "tests/test_a.py::test_x", "outcome": "passed", "duration": 0.1},
            {"nodeid": "tests/test_a.py::test_y", "outcome": "failed", "call": {"duration": 0.2}},
            {"nodeid": "tests/test_a.py::test_z", "outcome": "skipped"},
        ]
    }
    f = tmp_path / "report.json"
    f.write_text(json.dumps(data))
    execs = parsers.parse_pytest_json(f)
    assert len(execs) == 2
    assert execs[0].source == "pytest"


def test_parse_playwright_json(tmp_path: Path):
    data = {
        "suites": [
            {
                "title": "checkout",
                "specs": [
                    {
                        "title": "completes purchase",
                        "tests": [{"results": [{"status": "passed", "duration": 1200}]}],
                    }
                ],
                "suites": [],
            }
        ]
    }
    f = tmp_path / "pw.json"
    f.write_text(json.dumps(data))
    execs = parsers.parse_playwright_json(f)
    assert len(execs) == 1
    assert execs[0].passed is True
    assert execs[0].execution_time == 1.2
    assert execs[0].source == "playwright"
