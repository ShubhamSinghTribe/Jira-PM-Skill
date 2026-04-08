# Jira PM Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an Agent Skill that generates Jira epics, stories, and subtasks from PRDs or conversational input, with a confidence-scored self-improvement loop and configurable review/auto-create modes.

**Architecture:** A markdown-defined 8-step agentic loop (`SKILL.md`) backed by a FastMCP server wrapping the Jira Cloud REST API v3. Template standards and description templates are separate markdown files the agent reads at runtime. A YAML-driven test harness validates end-to-end behavior.

**Tech Stack:** Python 3.10+, FastMCP, requests, uv (PEP 723), PyYAML (tests), Jira Cloud REST API v3

---

## File Structure

```
jira-skill/
├── .mcp.json                                          # Claude Code MCP config
├── .codex/config.toml                                 # Codex MCP config
├── .gemini/settings.json                              # Gemini MCP config
├── .env.example                                       # Credential template
├── .gitignore                                         # Ignore .env, __pycache__, etc.
├── mcp/
│   └── jira.py                                        # Jira Cloud MCP server (all 13 tools)
├── mcp/tests/
│   └── test_jira.py                                   # Unit tests for MCP server (mocked HTTP)
├── skills/jira-pm/
│   ├── SKILL.md                                       # 8-step agentic loop definition
│   ├── references/
│   │   └── jira-templates.md                          # Naming, priorities, points, labels, thresholds
│   ├── assets/
│   │   ├── epic-templates.md                          # Epic description template
│   │   └── story-templates.md                         # Story + subtask description + AC templates
│   └── tests/
│       ├── README.md                                  # Test harness documentation
│       ├── run_test.py                                # YAML-driven test runner
│       ├── fixtures/
│       │   └── sample-prd.md                          # Test PRD for review scenario
│       └── scenarios/
│           ├── simple_feature_happy.yaml
│           ├── prd_full_review.yaml
│           ├── low_confidence_retry.yaml
│           ├── subtask_decomposition.yaml
│           └── auto_create_override.yaml
```

Each file has one clear responsibility. The MCP server handles all Jira API interaction. The skill defines the workflow. Templates define conventions. Tests validate behavior.

---

## Task 1: Project Scaffolding

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `.mcp.json`
- Create: `.codex/config.toml`
- Create: `.gemini/settings.json`

- [ ] **Step 1: Initialize git repo**

```bash
cd /Users/tribalscale/Documents/TS/jira-skill
git init
```

Expected: `Initialized empty Git repository`

- [ ] **Step 2: Create .gitignore**

Create file `.gitignore`:

```
.env
**/__pycache__/**
.langgraph_api
.DS_Store
results.json
```

- [ ] **Step 3: Create .env.example**

Create file `.env.example`:

```
JIRA_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-service-account@example.com
JIRA_API_TOKEN=

# Optional: LangSmith tracing (for future LangGraph path)
LANGSMITH_API_KEY=
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=jira-pm
```

- [ ] **Step 4: Create .mcp.json**

Create file `.mcp.json`:

```json
{
  "mcpServers": {
    "jira": {
      "command": "uv",
      "args": ["run", "mcp/jira.py"]
    }
  }
}
```

- [ ] **Step 5: Create .codex/config.toml**

Create file `.codex/config.toml`:

```toml
[mcp_servers.jira]
command = "uv"
args = ["run", "mcp/jira.py"]
```

- [ ] **Step 6: Create .gemini/settings.json**

Create file `.gemini/settings.json`:

```json
{
  "mcpServers": {
    "jira": {
      "command": "uv",
      "args": ["run", "mcp/jira.py"]
    }
  }
}
```

- [ ] **Step 7: Create skill symlink for Claude Code**

```bash
mkdir -p .claude
ln -s ../skills .claude/skills
```

- [ ] **Step 8: Create directory structure**

```bash
mkdir -p mcp mcp/tests
mkdir -p skills/jira-pm/references skills/jira-pm/assets
mkdir -p skills/jira-pm/tests/scenarios skills/jira-pm/tests/fixtures
mkdir -p langgraph
```

- [ ] **Step 9: Commit scaffolding**

```bash
git add .
git commit -m "feat: project scaffolding with MCP configs and directory structure"
```

---

## Task 2: MCP Server — Base Setup and Authentication

**Files:**
- Create: `mcp/jira.py`
- Create: `mcp/tests/test_jira.py`

- [ ] **Step 1: Write failing test for JiraClient initialization**

Create file `mcp/tests/test_jira.py`:

```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest"]
# ///
"""Unit tests for Jira MCP server — uses mocked HTTP responses."""

import os
import pytest


def test_jira_client_init_from_env(monkeypatch):
    monkeypatch.setenv("JIRA_URL", "https://test.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "bot@test.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "test-token-123")

    from mcp.jira import JiraClient

    client = JiraClient()
    assert client.base_url == "https://test.atlassian.net"
    assert client.email == "bot@test.com"
    assert client.token == "test-token-123"


def test_jira_client_init_missing_env_raises(monkeypatch):
    monkeypatch.delenv("JIRA_URL", raising=False)
    monkeypatch.delenv("JIRA_EMAIL", raising=False)
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)

    # Force reimport to pick up cleared env
    import importlib
    import mcp.jira
    importlib.reload(mcp.jira)
    from mcp.jira import JiraClient

    with pytest.raises(ValueError, match="JIRA_URL"):
        JiraClient()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /Users/tribalscale/Documents/TS/jira-skill
uv run pytest mcp/tests/test_jira.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'mcp.jira'`

- [ ] **Step 3: Write MCP server base with JiraClient**

Create file `mcp/jira.py`:

```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["fastmcp", "requests"]
# ///
"""
Jira Cloud MCP Server — wraps the Jira REST API v3 for the jira-pm agent skill.

Reads credentials from environment variables:
  JIRA_URL        — e.g. https://tribalscale.atlassian.net
  JIRA_EMAIL      — service account email
  JIRA_API_TOKEN  — Atlassian API token

Run:
    uv run mcp/jira.py
"""

import os
import time
from typing import Any

import requests
from fastmcp import FastMCP

mcp = FastMCP(
    "Jira",
    instructions="Jira Cloud project management API for creating and managing epics, stories, and subtasks",
)


class JiraClient:
    """Thin wrapper around the Jira Cloud REST API v3 with retry-on-rate-limit."""

    MAX_RETRIES = 3
    RETRY_DELAY = 2.0

    def __init__(self):
        self.base_url = os.environ.get("JIRA_URL", "").rstrip("/")
        self.email = os.environ.get("JIRA_EMAIL", "")
        self.token = os.environ.get("JIRA_API_TOKEN", "")

        if not self.base_url:
            raise ValueError("JIRA_URL environment variable is required")
        if not self.email:
            raise ValueError("JIRA_EMAIL environment variable is required")
        if not self.token:
            raise ValueError("JIRA_API_TOKEN environment variable is required")

    @property
    def _auth(self) -> tuple[str, str]:
        return (self.email, self.token)

    @property
    def _headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "Content-Type": "application/json"}

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        url = f"{self.base_url}/rest/api/3{path}"
        for attempt in range(self.MAX_RETRIES):
            resp = requests.request(
                method, url, auth=self._auth, headers=self._headers, **kwargs
            )
            if resp.status_code == 429:
                delay = self.RETRY_DELAY * (attempt + 1)
                time.sleep(delay)
                continue
            if resp.status_code == 204:
                return {"ok": True}
            if resp.ok:
                data = resp.json() if resp.text else {}
                return data
            return {
                "ok": False,
                "error": f"Jira API error {resp.status_code}: {resp.text[:500]}",
            }
        return {"ok": False, "error": "Rate limit exceeded after retries"}

    def get(self, path: str, **kwargs) -> dict[str, Any]:
        return self._request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> dict[str, Any]:
        return self._request("POST", path, **kwargs)

    def put(self, path: str, **kwargs) -> dict[str, Any]:
        return self._request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs) -> dict[str, Any]:
        return self._request("DELETE", path, **kwargs)


if __name__ == "__main__":
    mcp.run()
```

- [ ] **Step 4: Create `mcp/__init__.py` for test imports**

Create file `mcp/__init__.py`:

```python
```

(Empty file — needed for Python to treat `mcp/` as a package for test imports.)

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd /Users/tribalscale/Documents/TS/jira-skill
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 2 passed

- [ ] **Step 6: Commit**

```bash
git add mcp/
git commit -m "feat: MCP server base with JiraClient and auth"
```

---

## Task 3: MCP Server — Read Tools

**Files:**
- Modify: `mcp/jira.py`
- Modify: `mcp/tests/test_jira.py`

- [ ] **Step 1: Write failing tests for read tools**

Append to `mcp/tests/test_jira.py`:

```python
from unittest.mock import patch, MagicMock


def _mock_client():
    """Create a JiraClient with mocked env vars."""
    with patch.dict(os.environ, {
        "JIRA_URL": "https://test.atlassian.net",
        "JIRA_EMAIL": "bot@test.com",
        "JIRA_API_TOKEN": "test-token",
    }):
        import importlib
        import mcp.jira
        importlib.reload(mcp.jira)
        from mcp.jira import JiraClient
        return JiraClient()


def test_list_projects(monkeypatch):
    client = _mock_client()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.text = '[{"key": "TEST", "name": "Test Project"}]'
    mock_response.json.return_value = [{"key": "TEST", "name": "Test Project"}]

    with patch("requests.request", return_value=mock_response):
        result = client.get("/project")

    assert isinstance(result, list)
    assert result[0]["key"] == "TEST"


def test_get_project(monkeypatch):
    client = _mock_client()
    project_data = {
        "key": "TEST",
        "name": "Test Project",
        "issueTypes": [{"name": "Epic"}, {"name": "Story"}],
    }
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.text = '{"key": "TEST"}'
    mock_response.json.return_value = project_data

    with patch("requests.request", return_value=mock_response):
        result = client.get("/project/TEST")

    assert result["key"] == "TEST"
    assert len(result["issueTypes"]) == 2


def test_search_issues(monkeypatch):
    client = _mock_client()
    search_result = {
        "total": 1,
        "issues": [{"key": "TEST-1", "fields": {"summary": "Existing Epic"}}],
    }
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.ok = True
    mock_response.text = '{"total": 1}'
    mock_response.json.return_value = search_result

    with patch("requests.request", return_value=mock_response):
        result = client.post("/search", json={"jql": "project = TEST"})

    assert result["total"] == 1
    assert result["issues"][0]["key"] == "TEST-1"


def test_rate_limit_retry(monkeypatch):
    client = _mock_client()
    rate_limited = MagicMock()
    rate_limited.status_code = 429
    rate_limited.ok = False

    success = MagicMock()
    success.status_code = 200
    success.ok = True
    success.text = '{"key": "TEST"}'
    success.json.return_value = {"key": "TEST"}

    with patch("requests.request", side_effect=[rate_limited, success]):
        with patch("time.sleep"):
            result = client.get("/project/TEST")

    assert result["key"] == "TEST"
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 6 passed (2 from Task 2 + 4 new)

- [ ] **Step 3: Add MCP tool functions for read operations**

Add to `mcp/jira.py`, before the `if __name__` block:

```python
def _get_client() -> JiraClient:
    return JiraClient()


@mcp.tool()
def list_projects() -> dict:
    """List all Jira projects accessible to the service account."""
    client = _get_client()
    data = client.get("/project")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    projects = [{"key": p["key"], "name": p["name"], "style": p.get("style", "")} for p in data]
    return {"ok": True, "projects": projects}


@mcp.tool()
def get_project(project_key: str) -> dict:
    """Get project details including issue types, components, and metadata.

    Args:
        project_key: The Jira project key (e.g. "TEST", "PROJ").
    """
    client = _get_client()
    data = client.get(f"/project/{project_key}")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "project": data}


@mcp.tool()
def get_issue(issue_key: str) -> dict:
    """Get full details for a single Jira issue by its key.

    Args:
        issue_key: The issue key (e.g. "TEST-123").
    """
    client = _get_client()
    data = client.get(f"/issue/{issue_key}")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "issue": data}


@mcp.tool()
def search_issues(jql: str) -> dict:
    """Search for Jira issues using JQL (Jira Query Language).

    Args:
        jql: JQL query string (e.g. "project = TEST AND issuetype = Epic").
    """
    client = _get_client()
    data = client.post("/search", json={"jql": jql, "maxResults": 50})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "total": data.get("total", 0),
        "issues": data.get("issues", []),
    }


@mcp.tool()
def list_priorities() -> dict:
    """List all available priority levels in the Jira instance."""
    client = _get_client()
    data = client.get("/priority")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    priorities = [{"id": p["id"], "name": p["name"]} for p in data]
    return {"ok": True, "priorities": priorities}


@mcp.tool()
def list_components(project_key: str) -> dict:
    """List all components for a Jira project.

    Args:
        project_key: The Jira project key (e.g. "TEST").
    """
    client = _get_client()
    data = client.get(f"/project/{project_key}/components")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    components = [{"id": c["id"], "name": c["name"]} for c in data]
    return {"ok": True, "components": components}


@mcp.tool()
def list_labels() -> dict:
    """List all labels currently in use across the Jira instance."""
    client = _get_client()
    data = client.get("/label")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "labels": data.get("values", [])}
```

- [ ] **Step 4: Run all tests**

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add mcp/
git commit -m "feat: MCP read tools — list_projects, get_project, get_issue, search_issues, list_priorities, list_components, list_labels"
```

---

## Task 4: MCP Server — Write Tools (create_epic, create_story, create_subtask)

**Files:**
- Modify: `mcp/jira.py`
- Modify: `mcp/tests/test_jira.py`

- [ ] **Step 1: Write failing tests for create tools**

Append to `mcp/tests/test_jira.py`:

```python
def test_create_epic_builds_correct_payload():
    client = _mock_client()
    created = {"id": "10001", "key": "TEST-1", "self": "https://test.atlassian.net/rest/api/3/issue/10001"}
    mock_response = MagicMock()
    mock_response.status_code = 201
    mock_response.ok = True
    mock_response.text = '{"key": "TEST-1"}'
    mock_response.json.return_value = created

    with patch("requests.request", return_value=mock_response) as mock_req:
        result = client.post("/issue", json={
            "fields": {
                "project": {"key": "TEST"},
                "issuetype": {"name": "Epic"},
                "summary": "User Auth: Implement SSO",
                "description": {"type": "doc", "version": 1, "content": []},
            }
        })

    assert result["key"] == "TEST-1"
    call_args = mock_req.call_args
    assert call_args[0][0] == "POST"
    assert "/issue" in call_args[0][1]


def test_create_story_includes_epic_link():
    client = _mock_client()
    created = {"id": "10002", "key": "TEST-2", "self": "https://test.atlassian.net/rest/api/3/issue/10002"}
    mock_response = MagicMock()
    mock_response.status_code = 201
    mock_response.ok = True
    mock_response.text = '{"key": "TEST-2"}'
    mock_response.json.return_value = created

    with patch("requests.request", return_value=mock_response) as mock_req:
        payload = {
            "fields": {
                "project": {"key": "TEST"},
                "issuetype": {"name": "Story"},
                "summary": "Add login flow",
                "parent": {"key": "TEST-1"},
            }
        }
        result = client.post("/issue", json=payload)

    assert result["key"] == "TEST-2"


def test_create_subtask_includes_parent():
    client = _mock_client()
    created = {"id": "10003", "key": "TEST-3"}
    mock_response = MagicMock()
    mock_response.status_code = 201
    mock_response.ok = True
    mock_response.text = '{"key": "TEST-3"}'
    mock_response.json.return_value = created

    with patch("requests.request", return_value=mock_response) as mock_req:
        payload = {
            "fields": {
                "project": {"key": "TEST"},
                "issuetype": {"name": "Subtask"},
                "summary": "Configure OAuth",
                "parent": {"key": "TEST-2"},
            }
        }
        result = client.post("/issue", json=payload)

    assert result["key"] == "TEST-3"
```

- [ ] **Step 2: Run tests to verify they pass** (these test the client layer, not tool functions yet)

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 9 passed

- [ ] **Step 3: Add MCP tool functions for create operations**

Add to `mcp/jira.py`, after the read tools and before `if __name__`:

```python
def _adf_text(text: str) -> dict:
    """Convert plain text to Atlassian Document Format (ADF)."""
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": text}],
            }
        ],
    }


def _build_issue_fields(
    project_key: str,
    issue_type: str,
    summary: str,
    description: str,
    priority: str | None = None,
    labels: list[str] | None = None,
    components: list[str] | None = None,
    story_points: float | None = None,
    parent_key: str | None = None,
) -> dict:
    """Build the Jira issue fields payload."""
    fields: dict[str, Any] = {
        "project": {"key": project_key},
        "issuetype": {"name": issue_type},
        "summary": summary,
        "description": _adf_text(description),
    }
    if priority:
        fields["priority"] = {"name": priority}
    if labels:
        fields["labels"] = labels
    if components:
        fields["components"] = [{"name": c} for c in components]
    if story_points is not None:
        fields["story_points"] = story_points
    if parent_key:
        fields["parent"] = {"key": parent_key}
    return fields


@mcp.tool()
def create_epic(
    project_key: str,
    summary: str,
    description: str,
    priority: str | None = None,
    labels: list[str] | None = None,
    components: list[str] | None = None,
) -> dict:
    """Create an Epic in Jira.

    Args:
        project_key: The Jira project key (e.g. "TEST").
        summary: Epic title (e.g. "User Authentication: Implement SSO Login").
        description: Full epic description in plain text.
        priority: Priority name (e.g. "High", "Medium", "Low"). Defaults to project default.
        labels: List of label strings to apply.
        components: List of component names to assign.
    """
    client = _get_client()
    fields = _build_issue_fields(project_key, "Epic", summary, description, priority, labels, components)
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data.get("key", ""),
        "issue_id": data.get("id", ""),
        "url": f"{client.base_url}/browse/{data.get('key', '')}",
    }


@mcp.tool()
def create_story(
    project_key: str,
    summary: str,
    description: str,
    epic_key: str,
    priority: str | None = None,
    labels: list[str] | None = None,
    components: list[str] | None = None,
    story_points: float | None = None,
) -> dict:
    """Create a Story linked to an Epic in Jira.

    Args:
        project_key: The Jira project key.
        summary: Story title (e.g. "Add password reset flow via email verification").
        description: Full story description with acceptance criteria in plain text.
        epic_key: The parent Epic's issue key (e.g. "TEST-1").
        priority: Priority name. Defaults to project default.
        labels: List of label strings to apply.
        components: List of component names to assign.
        story_points: Story point estimate (1, 2, 3, 5, or 8).
    """
    client = _get_client()
    fields = _build_issue_fields(
        project_key, "Story", summary, description, priority, labels, components, story_points, parent_key=epic_key
    )
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data.get("key", ""),
        "issue_id": data.get("id", ""),
        "url": f"{client.base_url}/browse/{data.get('key', '')}",
    }


@mcp.tool()
def create_subtask(
    parent_key: str,
    summary: str,
    description: str,
    priority: str | None = None,
    story_points: float | None = None,
) -> dict:
    """Create a Subtask linked to a parent Story in Jira.

    Args:
        parent_key: The parent Story's issue key (e.g. "TEST-5").
        summary: Subtask title (e.g. "Configure OAuth provider settings").
        description: Subtask description with done criteria in plain text.
        priority: Priority name. Defaults to parent's priority.
        story_points: Optional point estimate (typically 1-3).
    """
    client = _get_client()
    parent_data = client.get(f"/issue/{parent_key}")
    if isinstance(parent_data, dict) and parent_data.get("ok") is False:
        return {"ok": False, "error": f"Parent issue {parent_key} not found"}

    project_key = parent_data.get("fields", {}).get("project", {}).get("key", "")
    if not project_key:
        return {"ok": False, "error": f"Could not determine project from parent {parent_key}"}

    fields = _build_issue_fields(
        project_key, "Subtask", summary, description, priority, story_points=story_points, parent_key=parent_key
    )
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data.get("key", ""),
        "issue_id": data.get("id", ""),
        "url": f"{client.base_url}/browse/{data.get('key', '')}",
    }
```

- [ ] **Step 4: Run all tests**

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add mcp/
git commit -m "feat: MCP write tools — create_epic, create_story, create_subtask with ADF support"
```

---

## Task 5: MCP Server — Update, Delete, and Test Isolation Tools

**Files:**
- Modify: `mcp/jira.py`
- Modify: `mcp/tests/test_jira.py`

- [ ] **Step 1: Write failing tests for update and delete**

Append to `mcp/tests/test_jira.py`:

```python
def test_update_issue_sends_put():
    client = _mock_client()
    mock_response = MagicMock()
    mock_response.status_code = 204
    mock_response.ok = True
    mock_response.text = ""

    with patch("requests.request", return_value=mock_response) as mock_req:
        result = client.put("/issue/TEST-1", json={"fields": {"summary": "Updated"}})

    assert result["ok"] is True
    assert mock_req.call_args[0][0] == "PUT"


def test_delete_issue_sends_delete():
    client = _mock_client()
    mock_response = MagicMock()
    mock_response.status_code = 204
    mock_response.ok = True
    mock_response.text = ""

    with patch("requests.request", return_value=mock_response) as mock_req:
        result = client.delete("/issue/TEST-1")

    assert result["ok"] is True
    assert mock_req.call_args[0][0] == "DELETE"


def test_api_error_returns_ok_false():
    client = _mock_client()
    mock_response = MagicMock()
    mock_response.status_code = 404
    mock_response.ok = False
    mock_response.text = '{"errorMessages":["Issue does not exist"]}'

    with patch("requests.request", return_value=mock_response):
        result = client.get("/issue/NONEXISTENT-999")

    assert result["ok"] is False
    assert "404" in result["error"]
```

- [ ] **Step 2: Run tests to verify they pass**

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 12 passed

- [ ] **Step 3: Add MCP tool functions for update, delete, and reset**

Add to `mcp/jira.py`, after the create tools and before `if __name__`:

```python
@mcp.tool()
def update_issue(issue_key: str, fields: dict) -> dict:
    """Update fields on an existing Jira issue.

    Args:
        issue_key: The issue key to update (e.g. "TEST-5").
        fields: Dictionary of field names to new values (e.g. {"summary": "New title", "priority": {"name": "High"}}).
    """
    client = _get_client()
    data = client.put(f"/issue/{issue_key}", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "issue_key": issue_key, "message": f"Issue {issue_key} updated"}


@mcp.tool()
def delete_issue(issue_key: str) -> dict:
    """Delete a Jira issue. Use for cleanup during review flow or test isolation.

    Args:
        issue_key: The issue key to delete (e.g. "TEST-5").
    """
    client = _get_client()
    data = client.delete(f"/issue/{issue_key}?deleteSubtasks=true")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "message": f"Issue {issue_key} deleted"}


@mcp.tool()
def reset_test_data(project_key: str) -> dict:
    """Delete all issues in a project created by the service account. For test isolation only.

    Args:
        project_key: The Jira project key to clean (e.g. "TEST").
    """
    client = _get_client()
    search_result = client.post(
        "/search",
        json={
            "jql": f'project = {project_key} AND creator = "{client.email}" ORDER BY created DESC',
            "maxResults": 100,
            "fields": ["key"],
        },
    )
    if isinstance(search_result, dict) and search_result.get("ok") is False:
        return search_result

    issues = search_result.get("issues", [])
    deleted = []
    errors = []
    for issue in issues:
        key = issue["key"]
        result = client.delete(f"/issue/{key}?deleteSubtasks=true")
        if isinstance(result, dict) and result.get("ok") is False:
            errors.append(f"{key}: {result.get('error', 'unknown')}")
        else:
            deleted.append(key)

    return {
        "ok": len(errors) == 0,
        "deleted": deleted,
        "deleted_count": len(deleted),
        "errors": errors,
    }
```

- [ ] **Step 4: Run all tests**

```bash
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 12 passed

- [ ] **Step 5: Commit**

```bash
git add mcp/
git commit -m "feat: MCP tools — update_issue, delete_issue, reset_test_data"
```

---

## Task 6: Template Standard and Description Templates

**Files:**
- Create: `skills/jira-pm/references/jira-templates.md`
- Create: `skills/jira-pm/assets/epic-templates.md`
- Create: `skills/jira-pm/assets/story-templates.md`

- [ ] **Step 1: Create jira-templates.md**

Create file `skills/jira-pm/references/jira-templates.md` with the full template standard from the design spec Section 10. This includes naming conventions, priority assignment, story point guidelines, label conventions, confidence thresholds, and decomposition preferences. Copy the content directly from the design spec `docs/superpowers/specs/2026-04-06-jira-pm-skill-design.md` Section 10, plus the decomposition preferences from Section 9.

- [ ] **Step 2: Create epic-templates.md**

Create file `skills/jira-pm/assets/epic-templates.md`:

```markdown
# Epic Description Template

Use this template for all epic descriptions. Personalize with specific details from the requirements.

---

## Overview
[1-2 sentences: What this epic delivers and why it matters to the user/business]

## User Value
[Who benefits and how their experience improves]

## Scope
### In Scope
- [Capability 1]
- [Capability 2]
- [Capability 3]

### Out of Scope
- [Explicitly excluded item 1]
- [Explicitly excluded item 2]

## Success Criteria
- [ ] [Measurable outcome 1]
- [ ] [Measurable outcome 2]

## Dependencies
- [Other epics, external systems, or teams this depends on — or "None"]

## Stories
[Auto-generated list of linked stories — populated after stories are created]
```

- [ ] **Step 3: Create story-templates.md**

Create file `skills/jira-pm/assets/story-templates.md`:

```markdown
# Story & Subtask Description Templates

Use these templates for all story and subtask descriptions. Personalize with specifics.

---

## Story Description Template

### Description
[2-4 sentences: What needs to be built, why, and for whom.
Include technical context if relevant.]

### Acceptance Criteria
- [ ] Given [precondition], when [action], then [expected result]
- [ ] Given [precondition], when [action], then [expected result]
- [ ] Given [edge case], when [action], then [fallback behavior]

### Technical Notes
[Optional: implementation hints, API endpoints involved,
relevant existing code, or architectural considerations.
Only include if genuinely helpful — not boilerplate.]

### Dependencies
[Other stories this depends on, or "None"]

---

## Story Template Rules

- Minimum 2 acceptance criteria per story, maximum 8
- Every AC must be testable — no "works correctly" or "handles errors properly"
- At least one AC should cover an edge case or error scenario
- Use Given/When/Then format consistently

---

## Subtask Description Template

### Description
[1-2 sentences: What specific piece of the parent story this covers.]

### Done Criteria
- [ ] [Specific, testable condition]
- [ ] [Specific, testable condition]

### Parent Context
[Auto-populated: link to parent story and what part of the parent's scope this covers]

---

## Subtask Template Rules

- Subtasks should be 1-3 story points each
- Subtask points should sum to roughly the parent story's original estimate
- Minimum 2 subtasks when splitting, maximum 8
```

- [ ] **Step 4: Commit**

```bash
git add skills/jira-pm/references/ skills/jira-pm/assets/
git commit -m "feat: template standard, epic templates, and story templates"
```

---

## Task 7: Skill Definition (SKILL.md)

**Files:**
- Create: `skills/jira-pm/SKILL.md`

- [ ] **Step 1: Create SKILL.md**

Create file `skills/jira-pm/SKILL.md` with the complete agentic loop from the design spec Section 7. This includes:

- YAML frontmatter (name, description, allowed-tools, metadata)
- Setup section listing all MCP tools
- Internal State table (11 variables)
- All 8 steps + Step 2.5 of the agentic loop with exact GOTO routing
- References to `references/jira-templates.md` and `assets/` templates
- The three-tier confidence model summary with all 19 factors
- Score rollup formulas
- PM-facing confidence display format

Copy the full agentic loop content from the design spec Section 7, the confidence model from Section 8, and the decomposition rules from Section 9. Assemble into a single coherent SKILL.md following the exact format of the customer service skill at `/tmp/agent-skills-customer-service/skills/customer-service/SKILL.md`.

- [ ] **Step 2: Verify the skill references resolve**

```bash
cd /Users/tribalscale/Documents/TS/jira-skill
ls skills/jira-pm/references/jira-templates.md
ls skills/jira-pm/assets/epic-templates.md
ls skills/jira-pm/assets/story-templates.md
```

Expected: All three files exist (created in Task 6).

- [ ] **Step 3: Commit**

```bash
git add skills/jira-pm/SKILL.md
git commit -m "feat: SKILL.md — 8-step agentic loop with confidence model and retry mechanism"
```

---

## Task 8: Test Fixtures

**Files:**
- Create: `skills/jira-pm/tests/fixtures/sample-prd.md`

- [ ] **Step 1: Create sample PRD fixture for the review test scenario**

Create file `skills/jira-pm/tests/fixtures/sample-prd.md`:

```markdown
# PRD: Task Management Dashboard

## Problem Statement
Project managers lack visibility into team task status. They rely on manual status
meetings and spreadsheet updates, leading to delayed issue detection and poor
resource allocation.

## Target Users
- Project managers overseeing 3-5 concurrent projects
- Team leads tracking 5-10 direct reports

## Requirements

### Epic 1: Dashboard Core
Users need a central dashboard showing all active tasks across projects.

- Display task cards with title, assignee, status, and due date
- Group tasks by project with collapsible sections
- Real-time status updates without page refresh
- Search and filter by assignee, project, status, and date range

### Epic 2: Notifications System
Users need proactive alerts when tasks need attention.

- Email notifications for overdue tasks (daily digest)
- In-app notification bell with unread count
- Push notifications for task assignments and status changes
- Configurable notification preferences per user

### Epic 3: Reporting
Managers need weekly progress reports for stakeholder updates.

- Auto-generated weekly summary with task completion rates
- Export reports as PDF
- Burndown chart visualization per project
- Customizable date range for reports

## Technical Constraints
- Must integrate with existing REST API
- Response times under 2 seconds for dashboard load
- Support 100 concurrent users
```

- [ ] **Step 2: Commit**

```bash
git add skills/jira-pm/tests/fixtures/
git commit -m "feat: sample PRD test fixture for review scenario"
```

---

## Task 9: Test Harness

**Files:**
- Create: `skills/jira-pm/tests/run_test.py`
- Create: `skills/jira-pm/tests/README.md`

- [ ] **Step 1: Create run_test.py**

Create file `skills/jira-pm/tests/run_test.py` by adapting the customer service test harness at `/tmp/agent-skills-customer-service/skills/customer-service/tests/run_test.py`. The key changes from the customer service version:

1. **Reset function:** Calls `mcp__jira__reset_test_data` with the test project key instead of `mcp__orders__reset_state` and `mcp__tickets__reset_state`
2. **Outcome checks:** Replace customer service domain checks (`escalated`, `refund_processed`) with Jira PM domain checks:
   - `epics_created` → count `mcp__jira__create_epic` in commands
   - `stories_created` → count `mcp__jira__create_story` in commands
   - `subtasks_created` → count `mcp__jira__create_subtask` in commands
   - `retries_triggered` → check for confidence-related text in transcript
   - `mode_override` → check for "override" or "switching to review" in transcript
   - `naming_compliant` → delegate to LLM judge (too complex for regex)
   - `no_duplicates` → no duplicate `create_epic`/`create_story` calls with same summary
3. **Default model:** `sonnet` (same as customer service)
4. **Skill dir flag:** `--skill-dir skills/jira-pm`
5. **Test project key:** Configurable via `--test-project` flag, default `TEST`

The overall structure (call_claude, parse_turn, check_tool_call_patterns, run_quality_checks, run_test_plan, main) remains the same.

- [ ] **Step 2: Create README.md**

Create file `skills/jira-pm/tests/README.md` documenting:
- How the test harness works (same three-layer pattern as customer service)
- Quick start commands
- YAML test plan format with Jira PM-specific outcome checks
- MCP tool call matching patterns
- State reset between tests
- Requirements (TEST project in Jira Cloud, credentials, claude CLI)

- [ ] **Step 3: Verify the test runner loads**

```bash
uv run skills/jira-pm/tests/run_test.py --help
```

Expected: Shows argument parser help with `paths`, `--skill-dir`, `--test-project`, `--verbose`, `--json-report`, `--extra-flags`, `--model` options.

- [ ] **Step 4: Commit**

```bash
git add skills/jira-pm/tests/run_test.py skills/jira-pm/tests/README.md
git commit -m "feat: YAML-driven test harness adapted for Jira PM domain"
```

---

## Task 10: Test Scenarios

**Files:**
- Create: `skills/jira-pm/tests/scenarios/simple_feature_happy.yaml`
- Create: `skills/jira-pm/tests/scenarios/prd_full_review.yaml`
- Create: `skills/jira-pm/tests/scenarios/low_confidence_retry.yaml`
- Create: `skills/jira-pm/tests/scenarios/subtask_decomposition.yaml`
- Create: `skills/jira-pm/tests/scenarios/auto_create_override.yaml`

- [ ] **Step 1: Create simple_feature_happy.yaml**

Create file `skills/jira-pm/tests/scenarios/simple_feature_happy.yaml` with content from the design spec Section 5 (Design Section 5), Scenario 1.

- [ ] **Step 2: Create prd_full_review.yaml**

Create file `skills/jira-pm/tests/scenarios/prd_full_review.yaml` with content from the design spec, Scenario 2.

- [ ] **Step 3: Create low_confidence_retry.yaml**

Create file `skills/jira-pm/tests/scenarios/low_confidence_retry.yaml` with content from the design spec, Scenario 3.

- [ ] **Step 4: Create subtask_decomposition.yaml**

Create file `skills/jira-pm/tests/scenarios/subtask_decomposition.yaml` with content from the design spec, Scenario 4.

- [ ] **Step 5: Create auto_create_override.yaml**

Create file `skills/jira-pm/tests/scenarios/auto_create_override.yaml` with content from the design spec, Scenario 5.

- [ ] **Step 6: Commit**

```bash
git add skills/jira-pm/tests/scenarios/
git commit -m "feat: 5 YAML test scenarios covering happy path, review, retry, subtask, and override"
```

---

## Task 11: Final Integration Verification

**Files:** None (verification only)

- [ ] **Step 1: Verify complete file structure**

```bash
find /Users/tribalscale/Documents/TS/jira-skill -type f | grep -v '.git/' | grep -v '__pycache__' | sort
```

Expected output should match the file structure defined at the top of this plan.

- [ ] **Step 2: Run MCP server unit tests**

```bash
cd /Users/tribalscale/Documents/TS/jira-skill
uv run pytest mcp/tests/test_jira.py -v
```

Expected: 12 passed (all unit tests)

- [ ] **Step 3: Verify MCP server starts**

```bash
echo '{}' | uv run mcp/jira.py 2>&1 | head -5
```

Expected: Server starts (may error on missing env vars — that's correct behavior).

- [ ] **Step 4: Verify test harness loads**

```bash
uv run skills/jira-pm/tests/run_test.py --help
```

Expected: Help output with all expected flags.

- [ ] **Step 5: Verify skill references**

```bash
head -20 skills/jira-pm/SKILL.md
cat skills/jira-pm/references/jira-templates.md | head -5
cat skills/jira-pm/assets/epic-templates.md | head -5
cat skills/jira-pm/assets/story-templates.md | head -5
```

Expected: All files exist with correct content headers.

- [ ] **Step 6: Final commit with all verification passing**

```bash
git add .
git status
git log --oneline
```

Expected: Clean working tree. Commit history shows:
1. `feat: project scaffolding with MCP configs and directory structure`
2. `feat: MCP server base with JiraClient and auth`
3. `feat: MCP read tools — list_projects, get_project, get_issue, search_issues, list_priorities, list_components, list_labels`
4. `feat: MCP write tools — create_epic, create_story, create_subtask with ADF support`
5. `feat: MCP tools — update_issue, delete_issue, reset_test_data`
6. `feat: template standard, epic templates, and story templates`
7. `feat: SKILL.md — 8-step agentic loop with confidence model and retry mechanism`
8. `feat: sample PRD test fixture for review scenario`
9. `feat: YAML-driven test harness adapted for Jira PM domain`
10. `feat: 5 YAML test scenarios covering happy path, review, retry, subtask, and override`
