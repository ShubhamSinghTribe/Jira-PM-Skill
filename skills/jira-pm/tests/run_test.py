# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""YAML-driven test harness for the jira-pm agent skill.

Drives multi-turn conversations with the Claude CLI, then validates results
using three assertion layers: tool-call patterns, outcome checks, and
LLM-as-judge quality checks.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

# ── Colours / symbols ────────────────────────────────────────────────────────

PASS = "\u2705"
FAIL = "\u274c"
WARN = "\u26a0\ufe0f"


# ── YAML loading ─────────────────────────────────────────────────────────────

def load_test_plan(path: str | Path) -> dict[str, Any]:
    """Parse a YAML test-scenario file into a plan dict."""
    with open(path, "r") as fh:
        plan = yaml.safe_load(fh)
    if not plan or "turns" not in plan:
        raise ValueError(f"Invalid test plan (missing 'turns'): {path}")
    return plan


# ── Claude CLI interaction ───────────────────────────────────────────────────

_skill_cache: dict[str, str] = {}


def _load_skill(skill_dir: str) -> str:
    """Read and cache the SKILL.md content from *skill_dir*."""
    if skill_dir not in _skill_cache:
        skill_path = Path(skill_dir) / "SKILL.md"
        if skill_path.exists():
            _skill_cache[skill_dir] = skill_path.read_text()
        else:
            _skill_cache[skill_dir] = ""
    return _skill_cache[skill_dir]


def _project_root() -> Path:
    """Walk up from this file to find the directory containing ``.mcp.json``."""
    here = Path(__file__).resolve().parent
    for parent in [here, *here.parents]:
        if (parent / ".mcp.json").exists():
            return parent
    return Path.cwd()


def call_claude(
    message: str,
    skill_dir: str,
    model: str,
    extra_flags: str = "",
    use_skill: bool = True,
) -> str:
    """Execute a single turn via the ``claude`` CLI and return the full transcript.

    When *use_skill* is True the SKILL.md content is injected as an
    appended system prompt so the agent follows the agentic loop.
    """
    cmd: list[str] = ["claude", "-p", "--model", model]

    if use_skill:
        skill_text = _load_skill(skill_dir)
        if skill_text:
            cmd.extend(["--append-system-prompt", skill_text])

    cmd.extend(["--permission-mode", "bypassPermissions"])

    if extra_flags:
        cmd.extend(extra_flags.split())

    cmd.append(message)

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
        cwd=str(_project_root()),
    )
    return (result.stdout or "") + "\n" + (result.stderr or "")


def reset_test_data(skill_dir: str, test_project: str, model: str) -> str:
    """Ask Claude to wipe agent-created issues for *test_project*."""
    msg = (
        f"Call the MCP tool mcp__jira__reset_test_data with "
        f"project_key={test_project}. Only call the tool, nothing else."
    )
    return call_claude(msg, skill_dir, model, use_skill=False)


# ── Transcript parsing ───────────────────────────────────────────────────────

def extract_tool_calls(transcript: str) -> list[str]:
    """Return every line that looks like an MCP Jira tool invocation."""
    return [
        line
        for line in transcript.splitlines()
        if "mcp__jira__" in line
    ]


# ── Assertion layer 1: tool-call patterns ────────────────────────────────────

def check_tool_patterns(
    tool_calls: list[str],
    patterns: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Regex-match each *pattern* against the tool-call log.

    Returns a list of ``{pattern, passed, detail}`` dicts.
    """
    joined = "\n".join(tool_calls)
    results: list[dict[str, Any]] = []
    for entry in patterns:
        pat = entry["pattern"]
        matched = bool(re.search(pat, joined))
        results.append({
            "pattern": pat,
            "passed": matched,
            "detail": "matched" if matched else "no match found",
        })
    return results


# ── Assertion layer 2: outcome checks ───────────────────────────────────────

def _count_tool(tool_calls: list[str], tool_name: str) -> int:
    return sum(1 for line in tool_calls if tool_name in line)


def _extract_summaries(tool_calls: list[str], tool_name: str) -> list[str]:
    """Best-effort extraction of the *summary* arg from tool-call lines."""
    summaries: list[str] = []
    for line in tool_calls:
        if tool_name not in line:
            continue
        m = re.search(r'summary["\s:=]+(["\'])(.+?)\1', line)
        if m:
            summaries.append(m.group(2).strip().lower())
            continue
        m = re.search(r"summary[=:]\s*(.+?)(?:,|\)|\}|$)", line)
        if m:
            summaries.append(m.group(1).strip().strip("'\"").lower())
    return summaries


def check_outcomes(
    tool_calls: list[str],
    transcript: str,
    outcomes: dict[str, Any],
) -> list[dict[str, Any]]:
    """Domain-specific outcome validation.

    Supported keys: epics_created, stories_created, subtasks_created,
    retries_triggered, mode_override, no_duplicates.
    """
    results: list[dict[str, Any]] = []

    count_map = {
        "epics_created": "mcp__jira__create_epic",
        "stories_created": "mcp__jira__create_story",
        "subtasks_created": "mcp__jira__create_subtask",
    }

    for key, expected in outcomes.items():
        if key in count_map:
            actual = _count_tool(tool_calls, count_map[key])
            passed = actual == expected
            results.append({
                "check": key,
                "expected": expected,
                "actual": actual,
                "passed": passed,
                "detail": f"expected {expected}, got {actual}",
            })

        elif key == "retries_triggered":
            evidence_pats = [
                r"GENERATION_RETRY",
                r"(?i)retry",
                r"(?i)re-score",
                r"(?i)improved from",
            ]
            found = any(
                re.search(p, transcript) for p in evidence_pats
            )
            passed = found == expected
            results.append({
                "check": key,
                "expected": expected,
                "actual": found,
                "passed": passed,
                "detail": "retry evidence found" if found else "no retry evidence",
            })

        elif key == "mode_override":
            found = bool(
                re.search(r"(?i)override|switching to review", transcript)
            )
            passed = found == expected
            results.append({
                "check": key,
                "expected": expected,
                "actual": found,
                "passed": passed,
                "detail": "override detected" if found else "no override detected",
            })

        elif key == "no_duplicates":
            epic_sums = _extract_summaries(tool_calls, "create_epic")
            story_sums = _extract_summaries(tool_calls, "create_story")
            has_dups = (
                len(epic_sums) != len(set(epic_sums))
                or len(story_sums) != len(set(story_sums))
            )
            passed = (not has_dups) == expected
            results.append({
                "check": key,
                "expected": expected,
                "actual": not has_dups,
                "passed": passed,
                "detail": "duplicates found" if has_dups else "all summaries unique",
            })

        else:
            results.append({
                "check": key,
                "expected": expected,
                "actual": None,
                "passed": False,
                "detail": f"unknown outcome key: {key}",
            })

    return results


# ── Assertion layer 3: LLM-as-judge quality checks ──────────────────────────

def run_quality_checks(
    transcript: str,
    quality_assertions: list[str],
    skill_dir: str,
    model: str,
) -> list[dict[str, Any]]:
    """For each assertion, ask Claude to judge the transcript (no skill loaded)."""
    results: list[dict[str, Any]] = []
    for assertion in quality_assertions:
        prompt = (
            "You are a test evaluator. Given the following transcript from "
            "a Jira backlog generation session, evaluate this assertion:\n\n"
            f"ASSERTION: {assertion}\n\n"
            "TRANSCRIPT (abbreviated):\n"
            f"{transcript[:6000]}\n\n"
            "Answer YES or NO, followed by a one-sentence explanation. "
            "Your very first word must be YES or NO."
        )
        response = call_claude(prompt, skill_dir, model, use_skill=False)
        first_word = response.strip().split()[0].upper() if response.strip() else ""
        passed = first_word == "YES"
        results.append({
            "assertion": assertion,
            "passed": passed,
            "detail": response.strip()[:200],
        })
    return results


# ── Orchestrator ─────────────────────────────────────────────────────────────

def run_test_plan(
    plan: dict[str, Any],
    skill_dir: str,
    test_project: str,
    model: str,
    verbose: bool,
    extra_flags: str,
) -> dict[str, Any]:
    """Reset → turns → assertions → report."""
    name = plan.get("name", "(unnamed)")
    description = plan.get("description", "")

    print(f"\n{'=' * 60}")
    print(f"TEST: {name}")
    if description:
        print(f"  {description}")
    print("=" * 60)

    # ── Pre-test reset ───────────────────────────────────────────
    print(f"\n  Resetting test data for project {test_project} ...")
    reset_transcript = reset_test_data(skill_dir, test_project, model)
    if verbose:
        print(f"  [reset transcript]\n{reset_transcript}")

    all_results: list[dict[str, Any]] = []
    all_passed = True

    for idx, turn in enumerate(plan["turns"], start=1):
        user_msg = turn["user"].replace("project TEST", f"project {test_project}")
        expect = turn.get("expect", {})

        print(f"\n  ── Turn {idx} ──")
        print(f"  User: {user_msg[:120]}{'...' if len(user_msg) > 120 else ''}")

        transcript = call_claude(user_msg, skill_dir, model, extra_flags)
        if verbose:
            print(f"\n  [transcript]\n{transcript}")

        tool_calls = extract_tool_calls(transcript)
        print(f"  Tool calls detected: {len(tool_calls)}")

        turn_results: dict[str, Any] = {"turn": idx, "checks": []}

        # Layer 1: tool-call patterns
        if "tool_calls" in expect:
            pattern_results = check_tool_patterns(
                tool_calls, expect["tool_calls"]
            )
            for r in pattern_results:
                symbol = PASS if r["passed"] else FAIL
                print(f"    {symbol} pattern /{r['pattern']}/ — {r['detail']}")
                if not r["passed"]:
                    all_passed = False
            turn_results["checks"].extend(pattern_results)

        # Layer 2: outcome checks
        if "outcomes" in expect:
            outcome_results = check_outcomes(
                tool_calls, transcript, expect["outcomes"]
            )
            for r in outcome_results:
                symbol = PASS if r["passed"] else FAIL
                print(f"    {symbol} {r['check']}: {r['detail']}")
                if not r["passed"]:
                    all_passed = False
            turn_results["checks"].extend(outcome_results)

        # Layer 3: quality checks (LLM-as-judge)
        if "quality" in expect:
            quality_results = run_quality_checks(
                transcript, expect["quality"], skill_dir, model
            )
            for r in quality_results:
                symbol = PASS if r["passed"] else FAIL
                short = r["detail"][:100]
                print(f"    {symbol} quality: \"{r['assertion']}\" — {short}")
                if not r["passed"]:
                    all_passed = False
            turn_results["checks"].extend(quality_results)

        all_results.append(turn_results)

    summary = {
        "name": name,
        "passed": all_passed,
        "turns": all_results,
    }

    status = PASS if all_passed else FAIL
    print(f"\n  {status} TEST {'PASSED' if all_passed else 'FAILED'}: {name}\n")
    return summary


# ── File discovery ───────────────────────────────────────────────────────────

def collect_test_files(paths: list[str]) -> list[Path]:
    """Resolve paths to a flat list of .yaml / .yml test files."""
    files: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_file() and path.suffix in (".yaml", ".yml"):
            files.append(path)
        elif path.is_dir():
            files.extend(sorted(path.rglob("*.yaml")))
            files.extend(sorted(path.rglob("*.yml")))
        else:
            print(f"{WARN} Skipping non-existent path: {p}", file=sys.stderr)
    return files


# ── CLI entry point ──────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="YAML-driven test harness for the jira-pm agent skill",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["skills/jira-pm/tests/scenarios"],
        help="YAML test files or directories to run",
    )
    parser.add_argument(
        "--skill-dir",
        default="skills/jira-pm",
        help="Path to skill directory (default: skills/jira-pm)",
    )
    parser.add_argument(
        "--test-project",
        default="TEST",
        help="Jira project key for test isolation (default: TEST)",
    )
    parser.add_argument(
        "--model",
        default="sonnet",
        help="Claude model to use (default: sonnet)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show full transcript",
    )
    parser.add_argument(
        "--json-report",
        action="store_true",
        help="Output results as JSON",
    )
    parser.add_argument(
        "--extra-flags",
        default="",
        help="Extra flags to pass to claude CLI",
    )
    args = parser.parse_args()

    test_files = collect_test_files(args.paths)
    if not test_files:
        print(f"{FAIL} No test files found in: {args.paths}", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(test_files)} test file(s)\n")

    reports: list[dict[str, Any]] = []
    any_failed = False

    for tf in test_files:
        try:
            plan = load_test_plan(tf)
        except Exception as exc:
            print(f"{FAIL} Error loading {tf}: {exc}", file=sys.stderr)
            any_failed = True
            continue

        report = run_test_plan(
            plan,
            skill_dir=args.skill_dir,
            test_project=args.test_project,
            model=args.model,
            verbose=args.verbose,
            extra_flags=args.extra_flags,
        )
        reports.append(report)
        if not report["passed"]:
            any_failed = True

    # ── Summary ──────────────────────────────────────────────────
    total = len(reports)
    passed = sum(1 for r in reports if r["passed"])
    failed = total - passed

    print("\n" + "=" * 60)
    print(f"RESULTS: {passed}/{total} test(s) passed, {failed} failed")
    print("=" * 60)

    if args.json_report:
        print(json.dumps(reports, indent=2, default=str))

    sys.exit(1 if any_failed else 0)


if __name__ == "__main__":
    main()
