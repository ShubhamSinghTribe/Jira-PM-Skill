# jira-pm Test Harness

YAML-driven test runner for the **jira-pm** agent skill. Drives multi-turn
conversations with the Claude CLI, then validates results using three assertion
layers:

| Layer | What it checks |
|---|---|
| **Tool-call patterns** | Regex match against MCP tool invocations in the transcript |
| **Outcome checks** | Domain counts (epics/stories/subtasks created), retry evidence, duplicates |
| **Quality checks** | LLM-as-judge evaluation of natural-language assertions |

## Quick start

```bash
uv run skills/jira-pm/tests/run_test.py skills/jira-pm/tests/scenarios/
```

Run a single scenario:

```bash
uv run skills/jira-pm/tests/run_test.py skills/jira-pm/tests/scenarios/basic_create.yaml
```

Verbose mode (prints full transcripts):

```bash
uv run skills/jira-pm/tests/run_test.py --verbose skills/jira-pm/tests/scenarios/
```

JSON report:

```bash
uv run skills/jira-pm/tests/run_test.py --json-report skills/jira-pm/tests/scenarios/
```

## Prerequisites

- **Claude CLI** installed and on `$PATH`
- **Jira MCP server** configured in `.mcp.json` with credentials
- A **TEST** project (or other isolated project) in Jira for test data
- **Python >= 3.10** and **uv** for dependency-free script execution

## YAML scenario format

```yaml
name: "Test name"
description: "What this scenario validates"

turns:
  - user: "Use project TEST. Here's a feature: ..."
    expect:
      tool_calls:
        - pattern: "mcp__jira__get_project.*TEST"
        - pattern: "mcp__jira__create_epic"
      outcomes:
        epics_created: 1
        stories_created: 3
      quality:
        - "All story titles start with an action verb"
```

### Assertion reference

#### `tool_calls[].pattern`

Regex matched against the full tool-call log. Passes if at least one line matches.

#### `outcomes`

| Key | Type | Logic |
|---|---|---|
| `epics_created` | int | Count `mcp__jira__create_epic` calls |
| `stories_created` | int | Count `mcp__jira__create_story` calls |
| `subtasks_created` | int | Count `mcp__jira__create_subtask` calls |
| `retries_triggered` | bool | Search transcript for retry evidence |
| `mode_override` | bool | Search for "override" or "switching to review" |
| `no_duplicates` | bool | Ensure no two create calls share the same summary |

#### `quality[]`

Natural-language assertions evaluated by Claude as a judge. Each passes when
the judge responds **YES**.

## CLI options

```
positional arguments:
  paths                 YAML test files or directories (default: skills/jira-pm/tests/scenarios)

options:
  --skill-dir DIR       Path to skill directory (default: skills/jira-pm)
  --test-project KEY    Jira project key for isolation (default: TEST)
  --model MODEL         Claude model (default: sonnet)
  --verbose             Print full transcripts
  --json-report         Emit results as JSON
  --extra-flags FLAGS   Extra flags forwarded to claude CLI
```
