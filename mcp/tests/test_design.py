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
_flatten_figma_tree = _mod._flatten_figma_tree
_parse_image = _mod._parse_image
parse_design = _mod.parse_design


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
        assert FigmaClient._extract_file_key("https://www.figma.com/file/ABC123def/My-Design") == "ABC123def"

    def test_extract_file_key_from_design_url(self) -> None:
        assert FigmaClient._extract_file_key("https://www.figma.com/design/XYZ789/App-Screens") == "XYZ789"

    def test_extract_file_key_with_query_params(self) -> None:
        assert FigmaClient._extract_file_key("https://figma.com/file/KEY123/Name?node-id=1:2") == "KEY123"

    def test_extract_file_key_invalid_url_raises(self) -> None:
        with pytest.raises(ValueError, match="Could not extract"):
            FigmaClient._extract_file_key("https://example.com/not-figma")

    def test_extract_node_ids_from_url(self) -> None:
        assert FigmaClient._extract_node_ids("https://figma.com/file/KEY/Name?node-id=1:2&node-id=3:4") == ["1:2", "3:4"]

    def test_extract_node_ids_returns_empty_when_absent(self) -> None:
        assert FigmaClient._extract_node_ids("https://figma.com/file/KEY/Name") == []


# ---------------------------------------------------------------------------
# Figma node tree flattening
# ---------------------------------------------------------------------------


class TestFigmaNodeFlattening:
    def test_single_frame_with_components(self) -> None:
        tree = {
            "name": "Login Screen", "id": "1:2", "type": "FRAME",
            "children": [
                {"name": "Email Input", "id": "1:3", "type": "INSTANCE", "children": [], "characters": ""},
                {"name": "Submit Button", "id": "1:4", "type": "INSTANCE", "children": [], "characters": ""},
                {"name": "Welcome Text", "id": "1:5", "type": "TEXT", "children": [], "characters": "Welcome back"},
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
            "name": "Dashboard", "id": "2:1", "type": "FRAME",
            "children": [
                {"name": "Frame 456", "id": "2:2", "type": "FRAME", "children": [], "characters": ""},
                {"name": "Sidebar Nav", "id": "2:3", "type": "FRAME", "children": [], "characters": ""},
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


# ---------------------------------------------------------------------------
# Image parsing
# ---------------------------------------------------------------------------


class TestImageParsing:
    def test_parse_valid_png(self, tmp_path: Path) -> None:
        img = tmp_path / "test.png"
        img.write_bytes(b"\x89PNG" + b"\x00" * 100)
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


# ---------------------------------------------------------------------------
# parse_design auto-detection
# ---------------------------------------------------------------------------


class TestParseDesignAutoDetection:
    def test_figma_url_routes_to_figma(self) -> None:
        with patch.dict("os.environ", _FIGMA_ENV), patch.object(
            _mod, "FigmaClient"
        ) as MockFigma:
            mock_client = MagicMock()
            MockFigma.return_value = mock_client
            mock_client.get_file.return_value = {
                "name": "Test File",
                "document": {
                    "children": [
                        {
                            "name": "Page 1", "id": "0:1", "type": "CANVAS",
                            "children": [
                                {
                                    "name": "Login Screen", "id": "1:2", "type": "FRAME",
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
        assert "Unsupported" in result["error"]

    def test_figma_url_without_token_returns_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("FIGMA_API_TOKEN", raising=False)
        result = parse_design("https://figma.com/file/ABC123/My-Design")
        assert result["ok"] is False
        assert "FIGMA_API_TOKEN" in result["error"]
