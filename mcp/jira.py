# /// script
# requires-python = ">=3.10"
# dependencies = ["fastmcp", "requests", "python-dotenv"]
# ///
"""Jira Cloud MCP server – wraps Jira REST API v3 via FastMCP."""

from __future__ import annotations

import base64
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv(Path(__file__).parent.parent / ".env")

mcp = FastMCP("jira")

# ---------------------------------------------------------------------------
# Jira REST API client
# ---------------------------------------------------------------------------

_MAX_RETRIES = 3
_BACKOFF_BASE = 1.0


class JiraClient:
    """Thin wrapper around the Jira Cloud REST API v3."""

    def __init__(self) -> None:
        self.base_url = os.environ.get("JIRA_URL", "").rstrip("/")
        self.email = os.environ.get("JIRA_EMAIL", "")
        self.token = os.environ.get("JIRA_API_TOKEN", "")

        missing = [
            name
            for name, val in [
                ("JIRA_URL", self.base_url),
                ("JIRA_EMAIL", self.email),
                ("JIRA_API_TOKEN", self.token),
            ]
            if not val
        ]
        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}"
            )

        self._session = requests.Session()
        self._session.auth = (self.email, self.token)
        self._session.headers.update(
            {"Accept": "application/json", "Content-Type": "application/json"}
        )

    # -- low-level request with 429 retry --------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Execute an HTTP request against the Jira REST API v3.

        Args:
            method: HTTP method (GET, POST, PUT, DELETE).
            path: API path appended to ``/rest/api/3``.
            **kwargs: Extra keyword arguments forwarded to ``requests.Session.request``.

        Returns:
            Parsed JSON on success, ``{"ok": True}`` for 204,
            or ``{"ok": False, "error": "..."}`` on failure.
        """
        url = f"{self.base_url}/rest/api/3{path}"

        for attempt in range(_MAX_RETRIES):
            resp = self._session.request(method, url, **kwargs)

            if resp.status_code == 429:
                if attempt < _MAX_RETRIES - 1:
                    time.sleep(_BACKOFF_BASE * (2**attempt))
                    continue
                return {"ok": False, "error": "Rate limited after max retries"}

            if resp.status_code == 204:
                return {"ok": True}

            if resp.ok:
                return resp.json()

            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            return {"ok": False, "error": f"{resp.status_code}: {detail}"}

        return {"ok": False, "error": "Max retries exceeded"}

    # -- convenience helpers ---------------------------------------------

    def get(self, path: str, **kwargs: Any) -> dict[str, Any]:
        return self._request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> dict[str, Any]:
        return self._request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> dict[str, Any]:
        return self._request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> dict[str, Any]:
        return self._request("DELETE", path, **kwargs)


# ---------------------------------------------------------------------------
# Figma REST API client
# ---------------------------------------------------------------------------


_FIGMA_API_BASE = "https://api.figma.com"
_FIGMA_FILE_URL_RE = re.compile(r"figma\.com/(?:file|design|board)/([a-zA-Z0-9]+)")
_FIGMA_NODE_ID_RE = re.compile(r"node-id=([0-9]+[-:][0-9]+)")
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}
_MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB


class FigmaClient:
    """Thin wrapper around the Figma REST API v1."""

    def __init__(self) -> None:
        self.token = os.environ.get("FIGMA_API_TOKEN", "")
        if not self.token:
            raise ValueError("FIGMA_API_TOKEN not configured. Set it in .env to use Figma integration.")
        self._session = requests.Session()
        self._session.headers.update({
            "X-Figma-Token": self.token,
            "Accept": "application/json",
        })

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        url = f"{_FIGMA_API_BASE}{path}"
        for attempt in range(_MAX_RETRIES):
            resp = self._session.request(method, url, **kwargs)
            if resp.status_code == 429:
                if attempt < _MAX_RETRIES - 1:
                    time.sleep(_BACKOFF_BASE * (2 ** attempt))
                    continue
                return {"ok": False, "error": "Figma API rate limited after max retries"}
            if resp.ok:
                return resp.json()
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text[:500]
            return {"ok": False, "error": f"Figma API {resp.status_code}: {detail}"}
        return {"ok": False, "error": "Max retries exceeded"}

    def get(self, path: str, **kwargs: Any) -> dict[str, Any]:
        return self._request("GET", path, **kwargs)

    @staticmethod
    def _extract_file_key(url: str) -> str:
        match = _FIGMA_FILE_URL_RE.search(url)
        if not match:
            raise ValueError(f"Could not extract Figma file key from URL: {url}")
        return match.group(1)

    @staticmethod
    def _extract_node_ids(url: str) -> list[str]:
        raw = _FIGMA_NODE_ID_RE.findall(url)
        return [nid.replace("-", ":") for nid in raw]

    def get_file(self, file_key: str) -> dict[str, Any]:
        return self.get(f"/v1/files/{file_key}")

    def get_nodes(self, file_key: str, node_ids: list[str]) -> dict[str, Any]:
        ids = ",".join(node_ids)
        return self.get(f"/v1/files/{file_key}/nodes", params={"ids": ids})

    def get_images(self, file_key: str, node_ids: list[str], fmt: str = "png") -> dict[str, Any]:
        ids = ",".join(node_ids)
        return self.get(f"/v1/images/{file_key}", params={"ids": ids, "format": fmt})


# ---------------------------------------------------------------------------
# Figma node tree helpers
# ---------------------------------------------------------------------------

_AUTO_NAME_RE = re.compile(r"^(Frame|Group|Rectangle|Ellipse|Vector|Line|Component)\s+\d+$")


def _flatten_figma_tree(
    node: dict[str, Any],
    max_depth: int = 5,
    _depth: int = 0,
) -> dict[str, Any]:
    """Flatten a Figma node tree into a screen dict with components and text."""
    components: list[dict[str, Any]] = []
    text_nodes: list[str] = []

    def _walk(n: dict[str, Any], depth: int) -> None:
        if depth > max_depth:
            return
        node_type = n.get("type", "")
        name = n.get("name", "")
        children = n.get("children", [])

        if node_type == "TEXT":
            chars = n.get("characters", "").strip()
            if chars:
                text_nodes.append(chars)
            return

        if depth > 0 and not _AUTO_NAME_RE.match(name):
            is_component = node_type in ("COMPONENT", "INSTANCE", "COMPONENT_SET")
            is_named_frame = node_type in ("FRAME", "GROUP") and name
            if is_component or is_named_frame:
                child_text = []
                for c in children:
                    if c.get("type") == "TEXT":
                        chars = c.get("characters", "").strip()
                        if chars:
                            child_text.append(chars)
                components.append({
                    "name": name,
                    "type": node_type,
                    "children": [],
                    "text_content": child_text,
                })

        for child in children:
            _walk(child, depth + 1)

    _walk(node, 0)

    return {
        "name": node.get("name", ""),
        "node_id": node.get("id", ""),
        "components": components,
        "text_nodes": text_nodes,
    }


def _parse_image(path: str) -> dict[str, Any]:
    """Read a local image file and return base64-encoded data with metadata."""
    file_path = Path(path)

    if not file_path.exists():
        return {"ok": False, "error": f"File not found: {path}"}

    ext = file_path.suffix.lower()
    if ext not in _IMAGE_EXTENSIONS:
        return {
            "ok": False,
            "error": f"Unsupported format: {ext}. Supported: {', '.join(sorted(_IMAGE_EXTENSIONS))}",
        }

    size = file_path.stat().st_size
    if size > _MAX_IMAGE_SIZE:
        return {
            "ok": False,
            "error": f"File too large ({size / 1024 / 1024:.1f} MB). Max is {_MAX_IMAGE_SIZE / 1024 / 1024:.0f} MB. Resize or crop the image.",
        }

    raw = file_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")

    fmt = ext.lstrip(".")
    if fmt == "jpg":
        fmt = "jpeg"

    return {
        "ok": True,
        "source_type": "image",
        "file_name": file_path.name,
        "format": fmt,
        "base64_data": b64,
        "hint": "Use vision to analyze this UI screenshot. Identify screens, components, layout, text, and interactions.",
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_client() -> JiraClient:
    """Factory that returns a configured ``JiraClient`` instance."""
    return JiraClient()


def _adf_text(text: str) -> dict[str, Any]:
    """Convert plain text to Atlassian Document Format (ADF).

    Args:
        text: Plain-text string.

    Returns:
        ADF document dict suitable for Jira description fields.
    """
    return {
        "version": 1,
        "type": "doc",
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
    description: str | None = None,
    priority: str | None = None,
    labels: list[str] | None = None,
    components: list[str] | None = None,
    story_points: float | None = None,
    parent_key: str | None = None,
) -> dict[str, Any]:
    """Build the ``fields`` payload for creating a Jira issue.

    Args:
        project_key: Jira project key (e.g. ``"PROJ"``).
        issue_type: Issue type name (Epic, Story, Sub-task, etc.).
        summary: One-line summary / title.
        description: Optional longer description (plain text, converted to ADF).
        priority: Optional priority name (e.g. ``"High"``).
        labels: Optional list of label strings.
        components: Optional list of component names.
        story_points: Optional story-point estimate.
        parent_key: Optional parent issue key for linking.

    Returns:
        Dict ready to be sent as ``{"fields": ...}`` in issue creation.
    """
    fields: dict[str, Any] = {
        "project": {"key": project_key},
        "issuetype": {"name": issue_type},
        "summary": summary,
    }
    if description:
        fields["description"] = _adf_text(description)
    if priority:
        fields["priority"] = {"name": priority}
    if labels:
        fields["labels"] = labels
    if components:
        fields["components"] = [{"name": c} for c in components]
    if story_points is not None:
        fields["customfield_10033"] = story_points
    if parent_key:
        fields["parent"] = {"key": parent_key}
    return fields


# ---------------------------------------------------------------------------
# Design parsing tools
# ---------------------------------------------------------------------------


def _parse_figma(source: str, node_ids: list[str] | None = None) -> dict[str, Any]:
    """Fetch and parse a Figma file into structured screen/component data."""
    try:
        client = FigmaClient()
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    file_key = client._extract_file_key(source)

    url_node_ids = client._extract_node_ids(source)
    all_node_ids = node_ids or url_node_ids

    if all_node_ids:
        data = client.get_nodes(file_key, all_node_ids)
        if isinstance(data, dict) and data.get("ok") is False:
            return data
        nodes = data.get("nodes", {})
        screens = []
        for nid, node_info in nodes.items():
            doc = node_info.get("document", {})
            screens.append(_flatten_figma_tree(doc))
    else:
        data = client.get_file(file_key)
        if isinstance(data, dict) and data.get("ok") is False:
            return data
        screens = []
        document = data.get("document", {})
        for page in document.get("children", []):
            for frame in page.get("children", []):
                if frame.get("type") == "FRAME":
                    screens.append(_flatten_figma_tree(frame))

    return {
        "ok": True,
        "source_type": "figma",
        "file_name": data.get("name", ""),
        "screens": screens,
        "design_tokens": {"colors": [], "fonts": []},
    }


@mcp.tool()
def parse_design(source: str, node_ids: list[str] | None = None) -> dict[str, Any]:
    """Parse a design file (Figma URL or local image) into structured UI data.

    Accepts either a Figma URL (figma.com/file/..., figma.com/design/..., or figma.com/board/...)
    or a local file path to an image (PNG, JPG, PDF, etc.).

    For Figma URLs: fetches the document via Figma REST API and returns
    structured screen/component data.

    For images: reads the file and returns base64-encoded data for
    LLM vision analysis.

    Args:
        source: Figma URL or local file path.
        node_ids: Optional Figma node IDs to parse (Figma only).

    Returns:
        Structured design data dict, or error dict.
    """
    if "figma.com/file/" in source or "figma.com/design/" in source or "figma.com/board/" in source:
        return _parse_figma(source, node_ids)

    path = Path(source)
    if path.suffix.lower() in _IMAGE_EXTENSIONS:
        return _parse_image(source)

    return {
        "ok": False,
        "error": (
            f"Unsupported source: {source}. "
            f"Provide a Figma URL (figma.com/file/..., figma.com/design/..., or figma.com/board/...) "
            f"or an image file ({', '.join(sorted(_IMAGE_EXTENSIONS))})."
        ),
    }


# ---------------------------------------------------------------------------
# Read tools
# ---------------------------------------------------------------------------


@mcp.tool()
def list_projects() -> dict[str, Any]:
    """List all Jira projects visible to the service account.

    Returns:
        ``{"ok": True, "projects": [{"key", "name", "style"}, ...]}``
    """
    client = _get_client()
    data = client.get("/project")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "projects": [
            {"key": p["key"], "name": p["name"], "style": p.get("style", "")}
            for p in data
        ],
    }


@mcp.tool()
def get_project(project_key: str) -> dict[str, Any]:
    """Get full details for a single Jira project.

    Args:
        project_key: The project key (e.g. ``"PROJ"``).

    Returns:
        Full project JSON from Jira, or an error dict.
    """
    client = _get_client()
    data = client.get(f"/project/{project_key}")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, **data}


@mcp.tool()
def get_issue(issue_key: str) -> dict[str, Any]:
    """Get full details for a single Jira issue.

    Args:
        issue_key: The issue key (e.g. ``"PROJ-123"``).

    Returns:
        Full issue JSON from Jira, or an error dict.
    """
    client = _get_client()
    data = client.get(f"/issue/{issue_key}")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, **data}


@mcp.tool()
def search_issues(jql: str) -> dict[str, Any]:
    """Search for Jira issues using JQL.

    Args:
        jql: A JQL query string.

    Returns:
        ``{"ok": True, "total": N, "issues": [...]}`` or an error dict.
    """
    client = _get_client()
    data = client.post("/search/jql", json={"jql": jql, "maxResults": 50, "fields": ["*all"]})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    issues = data.get("issues", [])
    return {
        "ok": True,
        "total": len(issues),
        "issues": issues,
    }


@mcp.tool()
def list_priorities() -> dict[str, Any]:
    """List all available issue priorities.

    Returns:
        ``{"ok": True, "priorities": [{"id", "name"}, ...]}``
    """
    client = _get_client()
    data = client.get("/priority")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "priorities": [{"id": p["id"], "name": p["name"]} for p in data],
    }


@mcp.tool()
def list_components(project_key: str) -> dict[str, Any]:
    """List components for a Jira project.

    Args:
        project_key: The project key (e.g. ``"PROJ"``).

    Returns:
        ``{"ok": True, "components": [{"id", "name"}, ...]}``
    """
    client = _get_client()
    data = client.get(f"/project/{project_key}/components")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "components": [{"id": c["id"], "name": c["name"]} for c in data],
    }


@mcp.tool()
def list_labels() -> dict[str, Any]:
    """List all labels available in the Jira instance.

    Returns:
        ``{"ok": True, "labels": [...]}``
    """
    client = _get_client()
    data = client.get("/label")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {"ok": True, "labels": data.get("values", [])}


# ---------------------------------------------------------------------------
# Write tools
# ---------------------------------------------------------------------------


@mcp.tool()
def create_epic(
    project_key: str,
    summary: str,
    description: str,
    priority: str | None = None,
    labels: list[str] | None = None,
    components: list[str] | None = None,
) -> dict[str, Any]:
    """Create a new Epic in the specified project.

    Args:
        project_key: The project key (e.g. ``"PROJ"``).
        summary: One-line summary for the Epic.
        description: Longer description (plain text).
        priority: Optional priority name.
        labels: Optional list of labels.
        components: Optional list of component names.

    Returns:
        ``{"ok": True, "issue_key": "...", "issue_id": "...", "url": "..."}``
    """
    client = _get_client()
    fields = _build_issue_fields(
        project_key,
        "Epic",
        summary,
        description=description,
        priority=priority,
        labels=labels,
        components=components,
    )
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data["key"],
        "issue_id": data["id"],
        "url": f"{client.base_url}/browse/{data['key']}",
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
) -> dict[str, Any]:
    """Create a new Story linked to an Epic.

    Args:
        project_key: The project key (e.g. ``"PROJ"``).
        summary: One-line summary for the Story.
        description: Longer description (plain text).
        epic_key: The parent Epic's issue key.
        priority: Optional priority name.
        labels: Optional list of labels.
        components: Optional list of component names.
        story_points: Optional story-point estimate.

    Returns:
        ``{"ok": True, "issue_key": "...", "issue_id": "...", "url": "..."}``
    """
    client = _get_client()
    fields = _build_issue_fields(
        project_key,
        "Story",
        summary,
        description=description,
        priority=priority,
        labels=labels,
        components=components,
        story_points=story_points,
        parent_key=epic_key,
    )
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data["key"],
        "issue_id": data["id"],
        "url": f"{client.base_url}/browse/{data['key']}",
    }


@mcp.tool()
def create_subtask(
    parent_key: str,
    summary: str,
    description: str,
    priority: str | None = None,
    story_points: float | None = None,
) -> dict[str, Any]:
    """Create a Sub-task under an existing issue.

    Fetches the parent issue first to determine its project key.

    Args:
        parent_key: The parent issue key (e.g. ``"PROJ-10"``).
        summary: One-line summary for the Sub-task.
        description: Longer description (plain text).
        priority: Optional priority name.
        story_points: Optional story-point estimate.

    Returns:
        ``{"ok": True, "issue_key": "...", "issue_id": "...", "url": "..."}``
    """
    client = _get_client()

    parent = client.get(f"/issue/{parent_key}")
    if isinstance(parent, dict) and parent.get("ok") is False:
        return parent
    project_key = parent["fields"]["project"]["key"]

    fields = _build_issue_fields(
        project_key,
        "Sub-task",
        summary,
        description=description,
        priority=priority,
        story_points=story_points,
        parent_key=parent_key,
    )
    data = client.post("/issue", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": data["key"],
        "issue_id": data["id"],
        "url": f"{client.base_url}/browse/{data['key']}",
    }


# ---------------------------------------------------------------------------
# Update / Delete tools
# ---------------------------------------------------------------------------


@mcp.tool()
def update_issue(issue_key: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Update fields on an existing Jira issue.

    Args:
        issue_key: The issue key (e.g. ``"PROJ-123"``).
        fields: Dict of field names to new values.

    Returns:
        ``{"ok": True, "issue_key": "...", "message": "..."}``
    """
    client = _get_client()
    data = client.put(f"/issue/{issue_key}", json={"fields": fields})
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": issue_key,
        "message": f"Issue {issue_key} updated successfully",
    }


@mcp.tool()
def delete_issue(issue_key: str) -> dict[str, Any]:
    """Delete a Jira issue and all its sub-tasks.

    Args:
        issue_key: The issue key (e.g. ``"PROJ-123"``).

    Returns:
        ``{"ok": True, "issue_key": "...", "message": "..."}``
    """
    client = _get_client()
    data = client.delete(f"/issue/{issue_key}?deleteSubtasks=true")
    if isinstance(data, dict) and data.get("ok") is False:
        return data
    return {
        "ok": True,
        "issue_key": issue_key,
        "message": f"Issue {issue_key} deleted successfully",
    }


@mcp.tool()
def attach_file(issue_key: str, file_path: str) -> dict[str, Any]:
    """Attach a local file to an existing Jira issue.

    Args:
        issue_key: The issue key (e.g. ``"PROJ-123"``).
        file_path: Absolute or relative path to the local file to attach.

    Returns:
        ``{"ok": True, "issue_key": "...", "file_name": "...", "attachment_id": "..."}``
    """
    client = _get_client()
    path = Path(file_path)
    if not path.exists():
        return {"ok": False, "error": f"File not found: {file_path}"}

    url = f"{client.base_url}/rest/api/3/issue/{issue_key}/attachments"
    # Attachment endpoint requires X-Atlassian-Token: no-check to bypass XSRF.
    # Use a bare request (not the JSON session) so multipart Content-Type is set correctly.
    headers = {"X-Atlassian-Token": "no-check", "Accept": "application/json"}

    for attempt in range(_MAX_RETRIES):
        with path.open("rb") as fh:
            resp = requests.post(
                url,
                auth=(client.email, client.token),
                headers=headers,
                files={"file": (path.name, fh)},
            )

        if resp.status_code == 429:
            if attempt < _MAX_RETRIES - 1:
                time.sleep(_BACKOFF_BASE * (2**attempt))
                continue
            return {"ok": False, "error": "Rate limited after max retries"}

        if resp.ok:
            data = resp.json()
            first = data[0] if data else {}
            return {
                "ok": True,
                "issue_key": issue_key,
                "file_name": path.name,
                "attachment_id": first.get("id", ""),
            }

        try:
            detail = resp.json()
        except Exception:
            detail = resp.text
        return {"ok": False, "error": f"{resp.status_code}: {detail}"}

    return {"ok": False, "error": "Max retries exceeded"}


@mcp.tool()
def reset_test_data(project_key: str) -> dict[str, Any]:
    """Delete all issues created by the service account in the given project.

    Args:
        project_key: The project key whose test data should be purged.

    Returns:
        ``{"ok": bool, "deleted": [...], "deleted_count": N, "errors": [...]}``
    """
    client = _get_client()
    jql = f'project = "{project_key}" AND creator = "{client.email}" ORDER BY created DESC'
    search = client.post("/search/jql", json={"jql": jql, "maxResults": 50, "fields": ["summary"]})
    if isinstance(search, dict) and search.get("ok") is False:
        return search

    deleted: list[str] = []
    errors: list[str] = []

    for issue in search.get("issues", []):
        key = issue["key"]
        result = client.delete(f"/issue/{key}?deleteSubtasks=true")
        if isinstance(result, dict) and result.get("ok") is False:
            errors.append(f"{key}: {result.get('error', 'unknown error')}")
        else:
            deleted.append(key)

    return {
        "ok": len(errors) == 0,
        "deleted": deleted,
        "deleted_count": len(deleted),
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
