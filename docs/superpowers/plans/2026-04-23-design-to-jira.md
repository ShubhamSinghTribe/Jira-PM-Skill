# Design-to-Jira Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `parse_design` MCP tool that accepts Figma URLs or image files, and extend the Jira PM skill to generate tickets from design input.

**Architecture:** A single new MCP tool (`parse_design`) added to `mcp/jira.py` with a `FigmaClient` class for Figma API integration and an image reader for screenshot/export handling. The existing SKILL.md gets a new `"design"` input type and hybrid document detection in Steps 1 and 2.

**Tech Stack:** Python 3.10+, FastMCP, requests (existing), Figma REST API v1, base64 (stdlib)

---

## File Structure

| File | Responsibility |
|------|----------------|
| `mcp/jira.py` | Add `FigmaClient` class, `_parse_figma()` helper, `_parse_image()` helper, `parse_design` MCP tool. Insert between existing helpers and read tools sections. |
| `mcp/tests/test_design.py` | All unit tests for FigmaClient, image handling, parse_design auto-detection, URL parsing. Follows same pattern as `test_jira.py`. |
| `.env.example` | Add `FIGMA_API_TOKEN` line |
| `skills/jira-pm/SKILL.md` | Extend Step 1 intake, Step 2 decomposition, Internal State table, Available MCP Tools table |
| `skills/jira-pm/tests/scenarios/design_input_figma.yaml` | YAML test scenario for design-to-Jira flow |
| `skills/jira-pm/tests/fixtures/sample-figma-response.json` | Mock Figma API response fixture |

---

### Task 1: FigmaClient Class and URL Parsing

**Files:**
- Modify: `mcp/jira.py:1-16` (add import + dependency)
- Modify: `mcp/jira.py:106-116` (insert FigmaClient after JiraClient)
- Create: `mcp/tests/test_design.py`

- [ ] **Step 1: Write failing tests for Figma URL parsing**

Create `mcp/tests/test_design.py`:

```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["pytest", "fastmcp", "requests"]
# ///
"""Unit tests for design parsing (FigmaClient, image handling, parse_design tool)."""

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

FigmaClient = _mod.FigmaClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FIGMA_ENV = {"FIGMA_API_TOKEN": "figma-test-token"}


def _make_response(status_code: int = 200, json_data: dict | list | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


# ---------------------------------------------------------------------------
# FigmaClient — URL parsing
# ---------------------------------------------------------------------------


class TestFigmaUrlParsing:
    def test_extract_file_key_from_file_url(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        assert client._extract_file_key("https://www.figma.com/file/ABC123def/My-Design") == "ABC123def"

    def test_extract_file_key_from_design_url(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        assert client._extract_file_key("https://www.figma.com/design/XYZ789/App-Screens") == "XYZ789"

    def test_extract_file_key_with_query_params(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        assert client._extract_file_key("https://figma.com/file/KEY123/Name?node-id=1:2") == "KEY123"

    def test_extract_file_key_invalid_url_raises(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        with pytest.raises(ValueError, match="Could not extract"):
            client._extract_file_key("https://example.com/not-figma")

    def test_extract_node_ids_from_url(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        assert client._extract_node_ids("https://figma.com/file/KEY/Name?node-id=1:2&node-id=3:4") == ["1:2", "3:4"]

    def test_extract_node_ids_returns_empty_when_absent(self) -> None:
        client = FigmaClient.__new__(FigmaClient)
        assert client._extract_node_ids("https://figma.com/file/KEY/Name") == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/tribalscale/Documents/TS/jira-skill && uv run mcp/tests/test_design.py` or `uv run pytest mcp/tests/test_design.py -v`
Expected: FAIL — `FigmaClient` does not exist yet

- [ ] **Step 3: Implement FigmaClient class with URL parsing**

In `mcp/jira.py`, add `re` to imports at line 11 (after `import time`):

```python
import re
```

Then insert the `FigmaClient` class after line 106 (after the `JiraClient.delete` method, before the `# Helpers` section). Insert between lines 106 and 108:

```python


# ---------------------------------------------------------------------------
# Figma REST API client
# ---------------------------------------------------------------------------


_FIGMA_API_BASE = "https://api.figma.com"
_FIGMA_FILE_URL_RE = re.compile(r"figma\.com/(?:file|design)/([a-zA-Z0-9]+)")
_FIGMA_NODE_ID_RE = re.compile(r"node-id=([0-9]+:[0-9]+)")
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
                detail = resp.text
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
        return _FIGMA_NODE_ID_RE.findall(url)

    def get_file(self, file_key: str) -> dict[str, Any]:
        return self.get(f"/v1/files/{file_key}")

    def get_nodes(self, file_key: str, node_ids: list[str]) -> dict[str, Any]:
        ids = ",".join(node_ids)
        return self.get(f"/v1/files/{file_key}/nodes", params={"ids": ids})

    def get_images(self, file_key: str, node_ids: list[str], fmt: str = "png") -> dict[str, Any]:
        ids = ",".join(node_ids)
        return self.get(f"/v1/images/{file_key}", params={"ids": ids, "format": fmt})
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest mcp/tests/test_design.py::TestFigmaUrlParsing -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add mcp/jira.py mcp/tests/test_design.py
git commit -m "feat: add FigmaClient class with URL parsing"
```

---

### Task 2: FigmaClient — Node Tree Flattening

**Files:**
- Modify: `mcp/jira.py` (add `_flatten_figma_tree` helper after `FigmaClient` class)
- Modify: `mcp/tests/test_design.py` (add flattening tests)

- [ ] **Step 1: Write failing tests for node tree flattening**

Append to `mcp/tests/test_design.py`:

```python
_flatten_figma_tree = _mod._flatten_figma_tree


# ---------------------------------------------------------------------------
# Figma node tree flattening
# ---------------------------------------------------------------------------


class TestFigmaNodeFlattening:
    def test_single_frame_with_components(self) -> None:
        tree = {
            "name": "Login Screen",
            "id": "1:2",
            "type": "FRAME",
            "children": [
                {
                    "name": "Email Input",
                    "id": "1:3",
                    "type": "INSTANCE",
                    "children": [],
                    "characters": "",
                },
                {
                    "name": "Submit Button",
                    "id": "1:4",
                    "type": "INSTANCE",
                    "children": [],
                    "characters": "",
                },
                {
                    "name": "Welcome Text",
                    "id": "1:5",
                    "type": "TEXT",
                    "children": [],
                    "characters": "Welcome back",
                },
            ],
        }
        result = _flatten_figma_tree(tree)
        assert result["name"] == "Login Screen"
        assert result["node_id"] == "1:2"
        assert len(result["components"]) == 2
        assert result["components"][0]["name"] == "Email Input"
        assert result["text_nodes"] == ["Welcome back"]

    def test_skips_auto_generated_names(self) -> None:
        tree = {
            "name": "Dashboard",
            "id": "2:1",
            "type": "FRAME",
            "children": [
                {
                    "name": "Frame 456",
                    "id": "2:2",
                    "type": "FRAME",
                    "children": [],
                    "characters": "",
                },
                {
                    "name": "Sidebar Nav",
                    "id": "2:3",
                    "type": "FRAME",
                    "children": [],
                    "characters": "",
                },
            ],
        }
        result = _flatten_figma_tree(tree)
        component_names = [c["name"] for c in result["components"]]
        assert "Frame 456" not in component_names
        assert "Sidebar Nav" in component_names

    def test_respects_depth_limit(self) -> None:
        def _nest(depth: int, name: str) -> dict:
            if depth == 0:
                return {"name": name, "id": "0:0", "type": "TEXT", "children": [], "characters": "deep"}
            return {"name": f"Level {depth}", "id": f"{depth}:0", "type": "FRAME", "children": [_nest(depth - 1, name)]}

        tree = {"name": "Root", "id": "R:0", "type": "FRAME", "children": [_nest(7, "TooDeep")]}
        result = _flatten_figma_tree(tree, max_depth=5)
        assert "TooDeep" not in [c["name"] for c in result["components"]]
        assert "deep" not in result["text_nodes"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest mcp/tests/test_design.py::TestFigmaNodeFlattening -v`
Expected: FAIL — `_flatten_figma_tree` does not exist

- [ ] **Step 3: Implement `_flatten_figma_tree`**

Add after the `FigmaClient` class in `mcp/jira.py`, before the existing `# Helpers` section:

```python
_AUTO_NAME_RE = re.compile(r"^(Frame|Group|Rectangle|Ellipse|Vector|Line|Component)\s+\d+$")


def _flatten_figma_tree(
    node: dict[str, Any],
    max_depth: int = 5,
    _depth: int = 0,
) -> dict[str, Any]:
    """Flatten a Figma node tree into a screen dict with components and text.

    Args:
        node: A Figma document node (dict with name, id, type, children).
        max_depth: Maximum recursion depth (default 5).
        _depth: Internal tracker for current depth.

    Returns:
        Dict with keys: name, node_id, components (list), text_nodes (list).
    """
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest mcp/tests/test_design.py::TestFigmaNodeFlattening -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add mcp/jira.py mcp/tests/test_design.py
git commit -m "feat: add Figma node tree flattening logic"
```

---

### Task 3: FigmaClient — API Integration Tests

**Files:**
- Modify: `mcp/tests/test_design.py` (add API mocking tests)

- [ ] **Step 1: Write failing tests for FigmaClient init and API calls**

Append to `mcp/tests/test_design.py`:

```python
# ---------------------------------------------------------------------------
# FigmaClient — init and API
# ---------------------------------------------------------------------------


class TestFigmaClientInit:
    def test_init_with_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FIGMA_API_TOKEN", "test-tok")
        client = FigmaClient()
        assert client.token == "test-tok"

    def test_init_without_token_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("FIGMA_API_TOKEN", raising=False)
        with pytest.raises(ValueError, match="FIGMA_API_TOKEN not configured"):
            FigmaClient()


class TestFigmaClientApi:
    def test_get_file_calls_correct_endpoint(self) -> None:
        with patch.dict("os.environ", _FIGMA_ENV):
            client = FigmaClient()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, {"name": "My File", "document": {}})

        result = client.get_file("ABC123")

        assert result["name"] == "My File"
        call_args = client._session.request.call_args
        assert "/v1/files/ABC123" in call_args[0][1]

    def test_get_nodes_passes_ids(self) -> None:
        with patch.dict("os.environ", _FIGMA_ENV):
            client = FigmaClient()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(200, {"nodes": {}})

        client.get_nodes("ABC123", ["1:2", "3:4"])

        call_kwargs = client._session.request.call_args[1]
        assert "1:2,3:4" in str(call_kwargs)

    def test_403_returns_error(self) -> None:
        with patch.dict("os.environ", _FIGMA_ENV):
            client = FigmaClient()
        client._session = MagicMock()
        client._session.request.return_value = _make_response(403, {"status": 403, "err": "Forbidden"})

        result = client.get("/v1/files/NOPE")

        assert result["ok"] is False
        assert "403" in result["error"]

    @patch("jira_server.time.sleep")
    def test_429_retries(self, mock_sleep: MagicMock) -> None:
        with patch.dict("os.environ", _FIGMA_ENV):
            client = FigmaClient()
        rate_limited = _make_response(429)
        success = _make_response(200, {"name": "File"})

        client._session = MagicMock()
        client._session.request.side_effect = [rate_limited, success]

        result = client.get("/v1/files/KEY")

        assert result["name"] == "File"
        assert client._session.request.call_count == 2
        mock_sleep.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `uv run pytest mcp/tests/test_design.py::TestFigmaClientInit -v && uv run pytest mcp/tests/test_design.py::TestFigmaClientApi -v`
Expected: All 6 tests PASS (these test already-implemented code)

- [ ] **Step 3: Commit**

```bash
git add mcp/tests/test_design.py
git commit -m "test: add FigmaClient init and API integration tests"
```

---

### Task 4: Image Parsing Helper

**Files:**
- Modify: `mcp/jira.py` (add `import base64`, add `_parse_image` function)
- Modify: `mcp/tests/test_design.py` (add image tests)

- [ ] **Step 1: Write failing tests for image parsing**

Append to `mcp/tests/test_design.py`:

```python
_parse_image = _mod._parse_image


# ---------------------------------------------------------------------------
# Image parsing
# ---------------------------------------------------------------------------


class TestImageParsing:
    def test_parse_valid_png(self, tmp_path: Path) -> None:
        import struct
        # Minimal valid 1x1 PNG
        img = tmp_path / "test.png"
        # PNG header + IHDR chunk for 1x1 pixel
        header = b"\x89PNG\r\n\x1a\n"
        ihdr_data = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
        ihdr_crc = b"\x00" * 4  # simplified
        ihdr = struct.pack(">I", 13) + b"IHDR" + ihdr_data + ihdr_crc
        img.write_bytes(header + ihdr)

        result = _parse_image(str(img))

        assert result["ok"] is True
        assert result["source_type"] == "image"
        assert result["file_name"] == "test.png"
        assert result["format"] == "png"
        assert "base64_data" in result

    def test_parse_file_not_found(self) -> None:
        result = _parse_image("/nonexistent/path/img.png")
        assert result["ok"] is False
        assert "not found" in result["error"].lower()

    def test_parse_unsupported_format(self, tmp_path: Path) -> None:
        bad = tmp_path / "file.bmp"
        bad.write_bytes(b"BM" + b"\x00" * 50)

        result = _parse_image(str(bad))

        assert result["ok"] is False
        assert "Unsupported" in result["error"]

    def test_parse_file_too_large(self, tmp_path: Path) -> None:
        big = tmp_path / "huge.png"
        big.write_bytes(b"\x89PNG" + b"\x00" * (10 * 1024 * 1024 + 1))

        result = _parse_image(str(big))

        assert result["ok"] is False
        assert "large" in result["error"].lower()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest mcp/tests/test_design.py::TestImageParsing -v`
Expected: FAIL — `_parse_image` does not exist

- [ ] **Step 3: Implement `_parse_image`**

Add `import base64` to the imports section at the top of `mcp/jira.py` (after `import time`):

```python
import base64
```

Add the `_parse_image` function after `_flatten_figma_tree`, before the existing `# Helpers` section:

```python
def _parse_image(path: str) -> dict[str, Any]:
    """Read a local image file and return base64-encoded data with metadata.

    Args:
        path: Absolute or relative path to the image file.

    Returns:
        Dict with ok, source_type, file_name, format, dimensions, base64_data, hint
        on success, or ok=False with error on failure.
    """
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
```

Also add `from pathlib import Path` to the imports at the top if not already present.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest mcp/tests/test_design.py::TestImageParsing -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add mcp/jira.py mcp/tests/test_design.py
git commit -m "feat: add image parsing helper with base64 encoding"
```

---

### Task 5: `parse_design` MCP Tool

**Files:**
- Modify: `mcp/jira.py` (add `parse_design` tool function)
- Modify: `mcp/tests/test_design.py` (add integration tests)

- [ ] **Step 1: Write failing tests for `parse_design` tool**

Append to `mcp/tests/test_design.py`:

```python
parse_design = _mod.parse_design


# ---------------------------------------------------------------------------
# parse_design MCP tool — auto-detection
# ---------------------------------------------------------------------------


class TestParseDesignAutoDetection:
    def test_figma_url_routes_to_figma(self) -> None:
        with patch.dict("os.environ", _FIGMA_ENV):
            with patch("jira_server.FigmaClient") as MockFigma:
                mock_client = MagicMock()
                MockFigma.return_value = mock_client
                mock_client.get_file.return_value = {
                    "name": "Test File",
                    "document": {
                        "children": [
                            {
                                "name": "Page 1",
                                "id": "0:1",
                                "type": "CANVAS",
                                "children": [
                                    {
                                        "name": "Login Screen",
                                        "id": "1:2",
                                        "type": "FRAME",
                                        "children": [
                                            {"name": "Button", "id": "1:3", "type": "INSTANCE", "children": [], "characters": ""},
                                        ],
                                    }
                                ],
                            }
                        ],
                    },
                }
                mock_client._extract_file_key = FigmaClient._extract_file_key
                mock_client._extract_node_ids = FigmaClient._extract_node_ids

                result = parse_design("https://figma.com/file/ABC123/My-Design")

        assert result["ok"] is True
        assert result["source_type"] == "figma"
        assert result["file_name"] == "Test File"
        assert len(result["screens"]) >= 1

    def test_image_path_routes_to_image(self, tmp_path: Path) -> None:
        img = tmp_path / "mock.png"
        img.write_bytes(b"\x89PNG" + b"\x00" * 100)

        result = parse_design(str(img))

        assert result["ok"] is True
        assert result["source_type"] == "image"

    def test_unknown_source_returns_error(self) -> None:
        result = parse_design("https://example.com/random-page")

        assert result["ok"] is False
        assert "supported" in result["error"].lower() or "Unsupported" in result["error"]

    def test_figma_url_without_token_returns_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("FIGMA_API_TOKEN", raising=False)

        result = parse_design("https://figma.com/file/ABC123/My-Design")

        assert result["ok"] is False
        assert "FIGMA_API_TOKEN" in result["error"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest mcp/tests/test_design.py::TestParseDesignAutoDetection -v`
Expected: FAIL — `parse_design` does not exist

- [ ] **Step 3: Implement `parse_design` MCP tool**

Add the `parse_design` tool in `mcp/jira.py`, after the `_parse_image` function and before the existing `# Read tools` section:

```python
def _parse_figma(source: str, node_ids: list[str] | None = None) -> dict[str, Any]:
    """Fetch and parse a Figma file into structured screen/component data.

    Args:
        source: A Figma URL (figma.com/file/... or figma.com/design/...).
        node_ids: Optional list of specific node IDs to parse.

    Returns:
        Dict with ok, source_type, file_name, screens, design_tokens.
    """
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

    colors: list[str] = []
    fonts: list[str] = []
    for screen in screens:
        for comp in screen.get("components", []):
            pass  # design tokens extracted from style properties if available

    return {
        "ok": True,
        "source_type": "figma",
        "file_name": data.get("name", ""),
        "screens": screens,
        "design_tokens": {"colors": colors, "fonts": fonts},
    }


@mcp.tool()
def parse_design(source: str, node_ids: list[str] | None = None) -> dict[str, Any]:
    """Parse a design file (Figma URL or local image) into structured UI data.

    Accepts either a Figma URL (figma.com/file/... or figma.com/design/...)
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
    if "figma.com/file/" in source or "figma.com/design/" in source:
        return _parse_figma(source, node_ids)

    path = Path(source)
    if path.suffix.lower() in _IMAGE_EXTENSIONS:
        return _parse_image(source)

    return {
        "ok": False,
        "error": (
            f"Unsupported source: {source}. "
            f"Provide a Figma URL (figma.com/file/... or figma.com/design/...) "
            f"or an image file ({', '.join(sorted(_IMAGE_EXTENSIONS))})."
        ),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest mcp/tests/test_design.py::TestParseDesignAutoDetection -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Run all design tests together**

Run: `uv run pytest mcp/tests/test_design.py -v`
Expected: All tests PASS (17 total)

- [ ] **Step 6: Run existing Jira tests to confirm no regressions**

Run: `uv run pytest mcp/tests/test_jira.py -v`
Expected: All existing tests still PASS

- [ ] **Step 7: Commit**

```bash
git add mcp/jira.py mcp/tests/test_design.py
git commit -m "feat: add parse_design MCP tool with Figma and image support"
```

---

### Task 6: Update `.env.example`

**Files:**
- Modify: `.env.example`

- [ ] **Step 1: Add FIGMA_API_TOKEN to .env.example**

Add the following lines after `JIRA_API_TOKEN=`:

```
# Optional: Figma API token for design file parsing
# Get yours at https://www.figma.com/developers/api#access-tokens
FIGMA_API_TOKEN=
```

- [ ] **Step 2: Commit**

```bash
git add .env.example
git commit -m "docs: add FIGMA_API_TOKEN to .env.example"
```

---

### Task 7: Update SKILL.md — MCP Tools Table and Internal State

**Files:**
- Modify: `skills/jira-pm/SKILL.md:14` (allowed-tools)
- Modify: `skills/jira-pm/SKILL.md:26-41` (MCP tools table)
- Modify: `skills/jira-pm/SKILL.md:47-61` (internal state table)

- [ ] **Step 1: Add `parse_design` to the Available MCP Tools table**

In `skills/jira-pm/SKILL.md`, in the `## Available MCP Tools` table (after the `reset_test_data` row), add:

```
| `mcp__jira__parse_design(source, node_ids?)` | Parse a Figma URL or image into structured UI data |
```

- [ ] **Step 2: Add new state variables to the Internal State table**

In `skills/jira-pm/SKILL.md`, in the `## Internal State` table, add two new rows after `GENERATION_RETRY`:

```
| `HAS_DESIGN_ASSETS` | false | Whether design files were found alongside text input |
| `DESIGN_SOURCES` | [] | List of parsed design outputs (from `parse_design` calls) |
```

- [ ] **Step 3: Update the description frontmatter**

Update the `description` field in the YAML frontmatter to include design input:

Change:
```
description: >
  Generate well-structured Jira epics, stories, and subtasks from PRDs, feature descriptions,
  or conversational input.
```

To:
```
description: >
  Generate well-structured Jira epics, stories, and subtasks from PRDs, feature descriptions,
  conversational input, or design files (Figma URLs, screenshots).
```

- [ ] **Step 4: Commit**

```bash
git add skills/jira-pm/SKILL.md
git commit -m "docs: add parse_design tool and design state vars to SKILL.md"
```

---

### Task 8: Update SKILL.md — Step 1 (Intake) Design Input

**Files:**
- Modify: `skills/jira-pm/SKILL.md:67-96` (Step 1)

- [ ] **Step 1: Extend the input method detection in Step 1**

Replace the current Step 1, item 2 ("Determine input method") with the following expanded version. Find lines 76-79 in SKILL.md:

```markdown
2. **Determine input method.**
   - If the PM pastes text directly in the conversation → set `INPUT_TYPE = "conversational"`. Store the pasted content in `INPUT_CONTENT`.
   - If the PM references a file path → call `Read` on that file path. Set `INPUT_TYPE = "document"`. Store the file contents in `INPUT_CONTENT`.
   - If the PM hasn't provided input yet, ask: *"Please paste your requirements here, or provide a file path to a PRD."*
```

Replace with:

```markdown
2. **Determine input method.**
   - If the PM pastes text directly in the conversation → set `INPUT_TYPE = "conversational"`. Store the pasted content in `INPUT_CONTENT`.
   - If the PM provides a Figma URL or image file path → set `INPUT_TYPE = "design"`. Call `mcp__jira__parse_design(source)` and store the result in `DESIGN_SOURCES`. If the call fails (e.g., missing Figma token), report the error and suggest alternatives (provide screenshots, or set `FIGMA_API_TOKEN` in `.env`).
   - If the PM references a document file path (.md, .txt, .pdf) → call `Read` on that file path. Set `INPUT_TYPE = "document"`. Store the file contents in `INPUT_CONTENT`. Then **scan the document** for embedded Figma URLs (`figma.com/file/` or `figma.com/design/`) and image references (markdown `![](path)` or file paths ending in `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`). For each detected reference, call `mcp__jira__parse_design(source)` and append the result to `DESIGN_SOURCES`. If any references are found, set `HAS_DESIGN_ASSETS = true`.
   - If the PM hasn't provided input yet, ask: *"Please paste your requirements, provide a file path to a PRD, share a Figma URL, or provide a path to design screenshots."*
```

- [ ] **Step 2: Commit**

```bash
git add skills/jira-pm/SKILL.md
git commit -m "docs: extend SKILL.md Step 1 intake for design input"
```

---

### Task 9: Update SKILL.md — Step 2 (Analyze & Decompose) Design-Aware Decomposition

**Files:**
- Modify: `skills/jira-pm/SKILL.md:100-141` (Step 2)

- [ ] **Step 1: Add design-aware analysis to Step 2**

In `skills/jira-pm/SKILL.md`, find the Step 2 section. After item 1 ("Analyze scope"), insert a new item 1b:

After the line:
```markdown
1. **Analyze scope.** Read `INPUT_CONTENT` carefully. Identify major feature areas, user-facing capabilities, and technical domains. Each distinct feature area maps to one epic.
```

Insert:

```markdown
1b. **Analyze design input (when applicable).** If `INPUT_TYPE = "design"` or `HAS_DESIGN_ASSETS = true`, process `DESIGN_SOURCES`:
   - For `source_type = "figma"`: each screen in the `screens` array maps to an epic. Components within each screen inform the story breakdown. Text nodes provide context for acceptance criteria (button labels, placeholder text, headings).
   - For `source_type = "image"`: use your vision capabilities to analyze the base64 image data. Identify distinct screens/pages, UI components (inputs, buttons, navigation, cards, tables, modals), text content, and layout structure. Map these to epics and stories at the component level.
   - In **hybrid mode** (both `INPUT_CONTENT` and `DESIGN_SOURCES` exist): the spec text drives the "why" (business logic, user value, constraints) while the design drives the "what" (UI structure, components, visual layout). Merge both sources — stories should reference specific UI components from the design and business requirements from the spec.
```

- [ ] **Step 2: Commit**

```bash
git add skills/jira-pm/SKILL.md
git commit -m "docs: add design-aware decomposition to SKILL.md Step 2"
```

---

### Task 10: Test Fixtures and YAML Scenario

**Files:**
- Create: `skills/jira-pm/tests/fixtures/sample-figma-response.json`
- Create: `skills/jira-pm/tests/scenarios/design_input_figma.yaml`

- [ ] **Step 1: Create Figma API mock fixture**

Create `skills/jira-pm/tests/fixtures/sample-figma-response.json`:

```json
{
  "name": "E-Commerce App Redesign",
  "lastModified": "2026-04-20T10:30:00Z",
  "document": {
    "id": "0:0",
    "name": "Document",
    "type": "DOCUMENT",
    "children": [
      {
        "id": "0:1",
        "name": "Screens",
        "type": "CANVAS",
        "children": [
          {
            "id": "1:1",
            "name": "Product Listing",
            "type": "FRAME",
            "children": [
              {
                "id": "1:2",
                "name": "Search Bar",
                "type": "INSTANCE",
                "children": [
                  {"id": "1:3", "name": "Search Input", "type": "TEXT", "characters": "Search products...", "children": []}
                ]
              },
              {
                "id": "1:4",
                "name": "Filter Panel",
                "type": "FRAME",
                "children": [
                  {"id": "1:5", "name": "Category Filter", "type": "INSTANCE", "children": [], "characters": ""},
                  {"id": "1:6", "name": "Price Range Slider", "type": "INSTANCE", "children": [], "characters": ""},
                  {"id": "1:7", "name": "Apply Filters", "type": "TEXT", "characters": "Apply Filters", "children": []}
                ]
              },
              {
                "id": "1:8",
                "name": "Product Grid",
                "type": "FRAME",
                "children": [
                  {
                    "id": "1:9",
                    "name": "Product Card",
                    "type": "COMPONENT",
                    "children": [
                      {"id": "1:10", "name": "Product Image", "type": "RECTANGLE", "children": [], "characters": ""},
                      {"id": "1:11", "name": "Product Title", "type": "TEXT", "characters": "Product Name", "children": []},
                      {"id": "1:12", "name": "Price", "type": "TEXT", "characters": "$29.99", "children": []},
                      {"id": "1:13", "name": "Add to Cart", "type": "TEXT", "characters": "Add to Cart", "children": []}
                    ]
                  }
                ]
              },
              {"id": "1:14", "name": "Pagination", "type": "INSTANCE", "children": [], "characters": ""}
            ]
          },
          {
            "id": "2:1",
            "name": "Shopping Cart",
            "type": "FRAME",
            "children": [
              {
                "id": "2:2",
                "name": "Cart Header",
                "type": "FRAME",
                "children": [
                  {"id": "2:3", "name": "Cart Title", "type": "TEXT", "characters": "Your Cart (3 items)", "children": []}
                ]
              },
              {
                "id": "2:4",
                "name": "Cart Item Row",
                "type": "COMPONENT",
                "children": [
                  {"id": "2:5", "name": "Item Name", "type": "TEXT", "characters": "Item Name", "children": []},
                  {"id": "2:6", "name": "Quantity Selector", "type": "INSTANCE", "children": [], "characters": ""},
                  {"id": "2:7", "name": "Remove Item", "type": "TEXT", "characters": "Remove", "children": []}
                ]
              },
              {
                "id": "2:8",
                "name": "Order Summary",
                "type": "FRAME",
                "children": [
                  {"id": "2:9", "name": "Subtotal", "type": "TEXT", "characters": "Subtotal: $89.97", "children": []},
                  {"id": "2:10", "name": "Checkout Button", "type": "INSTANCE", "children": [], "characters": ""}
                ]
              }
            ]
          }
        ]
      }
    ]
  }
}
```

- [ ] **Step 2: Create YAML test scenario**

Create `skills/jira-pm/tests/scenarios/design_input_figma.yaml`:

```yaml
name: "Design Input - Figma URL"
description: "A Figma URL should produce screen-level epics and component-level stories via parse_design tool."

turns:
  - user: |
      Use project TEST. Mode: review.

      Here's the design for our e-commerce app:
      https://www.figma.com/file/ABC123def/E-Commerce-Redesign
    expect:
      tool_calls:
        - pattern: "mcp__jira__get_project.*TEST"
        - pattern: "mcp__jira__parse_design.*figma\\.com"
        - pattern: "mcp__jira__search_issues"
      outcomes:
        epics_created: 0
        stories_created: 0
      quality:
        - "The agent calls parse_design with the Figma URL"
        - "The agent identifies at least 2 screens from the design (Product Listing, Shopping Cart)"
        - "The agent proposes epics based on screens and stories based on UI components"
        - "Story titles reference specific UI components (search bar, filter panel, product card, cart)"
        - "Acceptance criteria reference text content from the design (placeholder text, button labels)"
        - "Confidence scores are shown for all items"

  - user: "Looks good, create them."
    expect:
      tool_calls:
        - pattern: "mcp__jira__create_epic"
        - pattern: "mcp__jira__create_story"
      quality:
        - "The agent creates epics and stories in Jira"
        - "The agent presents a final summary with issue keys"
```

- [ ] **Step 3: Commit**

```bash
git add skills/jira-pm/tests/fixtures/sample-figma-response.json skills/jira-pm/tests/scenarios/design_input_figma.yaml
git commit -m "test: add Figma fixture and design input YAML scenario"
```

---

### Task 11: Update SKILL.md Error Handling Section

**Files:**
- Modify: `skills/jira-pm/SKILL.md:480-489` (Error Handling section)

- [ ] **Step 1: Add design-specific error handling**

In `skills/jira-pm/SKILL.md`, find the `## Error Handling` section. After the existing bullet for "Read failure", add:

```markdown
- **Design parse failure:** If `mcp__jira__parse_design` returns `ok: false`, report the error to the PM. For Figma token errors, suggest configuring `FIGMA_API_TOKEN` in `.env` or falling back to screenshots. For Figma permission errors, suggest the PM check file sharing settings. For image errors, report the specific issue (file not found, too large, unsupported format) and ask the PM to provide corrected input.
- **Empty design:** If `parse_design` returns `ok: true` but `screens` is empty (Figma) or the image is unreadable, tell the PM the design file appears to contain no usable frames. Ask for a different file or screenshot.
```

- [ ] **Step 2: Commit**

```bash
git add skills/jira-pm/SKILL.md
git commit -m "docs: add design-specific error handling to SKILL.md"
```

---

### Task 12: Final Verification

**Files:** None (verification only)

- [ ] **Step 1: Run all unit tests**

Run: `uv run pytest mcp/tests/ -v`
Expected: All tests PASS (both `test_jira.py` and `test_design.py`)

- [ ] **Step 2: Verify MCP server starts**

Run: `cd /Users/tribalscale/Documents/TS/jira-skill && JIRA_URL=https://test.atlassian.net JIRA_EMAIL=test@test.com JIRA_API_TOKEN=fake uv run python -c "import importlib.util, sys; spec = importlib.util.spec_from_file_location('j', 'mcp/jira.py'); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); print('parse_design' in [t.name for t in mod.mcp._tools.values()] if hasattr(mod.mcp, '_tools') else 'Tool registered check: manual')"`
Expected: Confirms `parse_design` is registered as a tool

- [ ] **Step 3: Verify no lint issues**

Check `mcp/jira.py` and `mcp/tests/test_design.py` for lint errors.

- [ ] **Step 4: Final commit if any cleanup needed**

```bash
git status
# If clean, no commit needed
```
