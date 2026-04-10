# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest", "fastmcp", "requests"]
# ///
"""Unit tests for the Jira Cloud MCP server."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_JIRA_PY = Path(__file__).resolve().parents[1] / "jira.py"
_spec = importlib.util.spec_from_file_location("jira_server", _JIRA_PY)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["jira_server"] = _mod
_spec.loader.exec_module(_mod)

JiraClient = _mod.JiraClient
_adf_text = _mod._adf_text
_build_issue_fields = _mod._build_issue_fields
create_epic = _mod.create_epic
create_story = _mod.create_story
create_subtask = _mod.create_subtask
delete_issue = _mod.delete_issue
list_projects = _mod.list_projects
get_project = _mod.get_project
search_issues = _mod.search_issues
update_issue = _mod.update_issue

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ENV = {
    "JIRA_URL": "https://test.atlassian.net",
    "JIRA_EMAIL": "bot@example.com",
    "JIRA_API_TOKEN": "tok-secret",
}


def _mock_client(env: dict[str, str] | None = None) -> JiraClient:
    """Create a ``JiraClient`` with patched environment variables."""
    with patch.dict("os.environ", env or _ENV, clear=False):
        client = JiraClient()
    return client


def _make_response(status_code: int = 200, json_data: dict | list | None = None, text: str = "") -> MagicMock:
    """Build a fake ``requests.Response``."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


# ---------------------------------------------------------------------------
# JiraClient initialisation
# ---------------------------------------------------------------------------


class TestJiraClientInit:
    def test_jira_client_init_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for k, v in _ENV.items():
            monkeypatch.setenv(k, v)
        client = JiraClient()
        assert client.base_url == "https://test.atlassian.net"
        assert client.email == "bot@example.com"
        assert client.token == "tok-secret"

    def test_jira_client_init_missing_env_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("JIRA_URL", raising=False)
        monkeypatch.delenv("JIRA_EMAIL", raising=False)
        monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
        with pytest.raises(ValueError, match="Missing required environment variables"):
            JiraClient()


# ---------------------------------------------------------------------------
# Read tools
# ---------------------------------------------------------------------------


class TestReadTools:
    def test_list_projects(self) -> None:
        client = _mock_client()
        fake_projects = [
            {"key": "PRJ", "name": "Project One", "style": "classic"},
            {"key": "TWO", "name": "Project Two"},
        ]
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, fake_projects)

        with patch("jira_server._get_client", return_value=client):
            result = list_projects()

        assert result["ok"] is True
        assert len(result["projects"]) == 2
        assert result["projects"][0]["key"] == "PRJ"
        assert result["projects"][1]["style"] == ""

    def test_get_project(self) -> None:
        client = _mock_client()
        fake_project = {"key": "PRJ", "name": "Project One", "id": "10000"}
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, fake_project)

        with patch("jira_server._get_client", return_value=client):
            result = get_project("PRJ")

        assert result["ok"] is True
        assert result["key"] == "PRJ"

    def test_search_issues(self) -> None:
        client = _mock_client()
        fake_search = {"issues": [{"key": "PRJ-1"}], "isLast": True}
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, fake_search)

        with patch("jira_server._get_client", return_value=client):
            result = search_issues("project = PRJ")

        assert result["ok"] is True
        assert result["total"] == 1
        assert result["issues"][0]["key"] == "PRJ-1"


# ---------------------------------------------------------------------------
# Rate-limit retry
# ---------------------------------------------------------------------------


class TestRateLimitRetry:
    @patch("jira_server.time.sleep")
    def test_rate_limit_retry(self, mock_sleep: MagicMock) -> None:
        client = _mock_client()
        rate_limited = _make_response(429)
        success = _make_response(200, {"key": "PRJ-1"})

        client._session = MagicMock()
        client._session.request.side_effect = [rate_limited, success]

        result = client.get("/issue/PRJ-1")

        assert result == {"key": "PRJ-1"}
        assert client._session.request.call_count == 2
        mock_sleep.assert_called_once()


# ---------------------------------------------------------------------------
# Write tools — payload verification
# ---------------------------------------------------------------------------


class TestWriteTools:
    def test_create_epic_builds_correct_payload(self) -> None:
        client = _mock_client()
        created = {"id": "10001", "key": "PRJ-2", "self": "https://test.atlassian.net/rest/api/3/issue/10001"}
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, created)

        with patch("jira_server._get_client", return_value=client):
            result = create_epic("PRJ", "My Epic", "Epic description")

        assert result["ok"] is True
        assert result["issue_key"] == "PRJ-2"

        call_args = client._session.request.call_args
        assert call_args[0][0] == "POST"
        assert "/rest/api/3/issue" in call_args[0][1]

    def test_create_story_includes_epic_link(self) -> None:
        client = _mock_client()
        created = {"id": "10002", "key": "PRJ-3", "self": "..."}
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, created)

        with patch("jira_server._get_client", return_value=client):
            result = create_story("PRJ", "My Story", "Story desc", "PRJ-2")

        assert result["ok"] is True
        assert result["issue_key"] == "PRJ-3"

        call_kwargs = client._session.request.call_args[1]
        payload = call_kwargs["json"]
        assert payload["fields"]["parent"]["key"] == "PRJ-2"

    def test_create_subtask_includes_parent(self) -> None:
        client = _mock_client()
        parent_data = _make_response(200, {
            "key": "PRJ-3",
            "fields": {"project": {"key": "PRJ"}},
        })
        created = _make_response(200, {"id": "10003", "key": "PRJ-4", "self": "..."})

        client._session = MagicMock()
        client._session.request.side_effect = [parent_data, created]

        with patch("jira_server._get_client", return_value=client):
            result = create_subtask("PRJ-3", "Sub task", "Sub desc")

        assert result["ok"] is True
        assert result["issue_key"] == "PRJ-4"

        create_call = client._session.request.call_args_list[1]
        payload = create_call[1]["json"]
        assert payload["fields"]["parent"]["key"] == "PRJ-3"


# ---------------------------------------------------------------------------
# Update / Delete tools
# ---------------------------------------------------------------------------


class TestUpdateDeleteTools:
    def test_update_issue_sends_put(self) -> None:
        client = _mock_client()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(204)

        with patch("jira_server._get_client", return_value=client):
            result = update_issue("PRJ-1", {"summary": "New title"})

        assert result["ok"] is True
        assert result["issue_key"] == "PRJ-1"

        call_args = client._session.request.call_args
        assert call_args[0][0] == "PUT"

    def test_delete_issue_sends_delete(self) -> None:
        client = _mock_client()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(204)

        with patch("jira_server._get_client", return_value=client):
            result = delete_issue("PRJ-1")

        assert result["ok"] is True
        assert "deleted" in result["message"]

        call_args = client._session.request.call_args
        assert call_args[0][0] == "DELETE"
        assert "deleteSubtasks=true" in call_args[0][1]


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    def test_api_error_returns_ok_false(self) -> None:
        client = _mock_client()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(
            404, {"errorMessages": ["Issue does not exist"]}, text="Not Found"
        )

        result = client.get("/issue/NOPE-999")

        assert result["ok"] is False
        assert "404" in result["error"]
