"""Parsers that normalise heterogeneous test reports into a common record.

Supported formats:
  * JUnit XML  (the de-facto standard; also produced by pytest --junitxml)
  * Pytest JSON report (pytest-json-report plugin)
  * Playwright JSON reporter
  * GitHub Actions workflow run artifacts (a thin wrapper around JUnit XML)

Each parser returns a list of ``ParsedExecution`` dataclasses.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass
class ParsedExecution:
    test_name: str
    suite: str
    passed: bool
    execution_time: float = 0.0
    source: str = "junit"
    build_id: str = "local"
    commit_sha: str = "unknown"
    branch: str = "main"
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


def _meta(build_id: str, commit_sha: str, branch: str) -> dict:
    return {"build_id": build_id, "commit_sha": commit_sha, "branch": branch}


def parse_junit_xml(
    path: str | Path,
    *,
    build_id: str = "local",
    commit_sha: str = "unknown",
    branch: str = "main",
    source: str = "junit",
) -> list[ParsedExecution]:
    """Parse a JUnit XML file (handles both <testsuite> and <testsuites>)."""
    tree = ET.parse(path)
    root = tree.getroot()
    suites = root.iter("testsuite")
    executions: list[ParsedExecution] = []
    for suite in suites:
        suite_name = suite.get("name", "default")
        for case in suite.iter("testcase"):
            classname = case.get("classname", "")
            name = case.get("name", "unknown")
            full_name = f"{classname}::{name}" if classname else name
            failed = (
                case.find("failure") is not None
                or case.find("error") is not None
            )
            skipped = case.find("skipped") is not None
            if skipped:
                continue  # skips carry no flakiness signal
            executions.append(
                ParsedExecution(
                    test_name=full_name,
                    suite=suite_name,
                    passed=not failed,
                    execution_time=float(case.get("time", 0.0) or 0.0),
                    source=source,
                    **_meta(build_id, commit_sha, branch),
                )
            )
    return executions


def parse_pytest_json(
    path: str | Path,
    *,
    build_id: str = "local",
    commit_sha: str = "unknown",
    branch: str = "main",
) -> list[ParsedExecution]:
    """Parse pytest-json-report output."""
    data = json.loads(Path(path).read_text())
    executions: list[ParsedExecution] = []
    for test in data.get("tests", []):
        nodeid = test.get("nodeid", "unknown")
        suite = nodeid.split("::")[0] if "::" in nodeid else "default"
        outcome = test.get("outcome", "passed")
        if outcome == "skipped":
            continue
        duration = float(test.get("call", {}).get("duration", test.get("duration", 0.0)))
        executions.append(
            ParsedExecution(
                test_name=nodeid,
                suite=suite,
                passed=outcome == "passed",
                execution_time=duration,
                source="pytest",
                **_meta(build_id, commit_sha, branch),
            )
        )
    return executions


def parse_playwright_json(
    path: str | Path,
    *,
    build_id: str = "local",
    commit_sha: str = "unknown",
    branch: str = "main",
) -> list[ParsedExecution]:
    """Parse Playwright's JSON reporter output (recursively walks suites)."""
    data = json.loads(Path(path).read_text())
    executions: list[ParsedExecution] = []

    def walk(suite: dict, suite_title: str) -> None:
        title = suite.get("title") or suite_title or "default"
        for spec in suite.get("specs", []):
            for test in spec.get("tests", []):
                results = test.get("results", [])
                status = results[-1].get("status") if results else "failed"
                duration_ms = sum(r.get("duration", 0) for r in results)
                executions.append(
                    ParsedExecution(
                        test_name=spec.get("title", "unknown"),
                        suite=title,
                        passed=status in ("passed", "expected"),
                        execution_time=duration_ms / 1000.0,
                        source="playwright",
                        **_meta(build_id, commit_sha, branch),
                    )
                )
        for child in suite.get("suites", []):
            walk(child, title)

    for suite in data.get("suites", []):
        walk(suite, "default")
    return executions


def parse_github_actions_artifact(
    path: str | Path,
    *,
    build_id: str = "local",
    commit_sha: str = "unknown",
    branch: str = "main",
) -> list[ParsedExecution]:
    """GitHub Actions artifacts typically bundle JUnit XML test results."""
    return parse_junit_xml(
        path,
        build_id=build_id,
        commit_sha=commit_sha,
        branch=branch,
        source="github_actions",
    )
