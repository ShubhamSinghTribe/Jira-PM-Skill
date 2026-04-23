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
