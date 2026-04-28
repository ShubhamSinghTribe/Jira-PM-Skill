# Design-to-Jira: Generate Jira Tickets from Design Files

**Date:** 2026-04-23
**Status:** Approved
**Branch:** `feat/design-to-jira`

---

## Problem

PMs spend significant time manually translating design mockups into Jira tickets. The design file (Figma, screenshots, exported images) is often the source of truth for what needs to be built, but extracting UI components, screens, and interactions into structured stories is tedious and error-prone. The existing Jira PM skill accepts text/PRD input but has no way to consume visual design artifacts.

## Goal

Extend the Jira PM skill to accept Figma URLs, screenshots, and exported design images as input, automatically extract UI structure, and generate component-level Jira epics and stories — using the same confidence scoring, validation, and PM review pipeline that already exists.

## Success Criteria

- PM can provide a Figma URL and get structured Jira tickets created from the design
- PM can provide screenshot images (PNG/JPG) and get Jira tickets via LLM vision analysis
- PM can provide a spec document with embedded design references and get a merged output combining textual requirements with visual UI structure
- All generated tickets follow existing template standards (naming, ACs, story points)
- Existing confidence scoring and PM review cycle work unchanged

## Non-Goals

- Real-time Figma sync or webhook integration
- Pixel-perfect design-to-code generation
- Figma comment extraction or design review workflows
- Supporting design tools other than Figma (Sketch, Adobe XD) in this iteration

---

## Architecture

### New Components

#### 1. `parse_design` MCP Tool

Added to `mcp/jira.py`. Single tool that accepts either a Figma URL or a local file path and auto-detects the appropriate parsing strategy.

**Signature:**

```python
parse_design(source: str, node_ids: list[str] | None = None) -> dict
```

**Parameters:**


| Parameter  | Type      | Required | Description                                                               |
| ---------- | --------- | -------- | ------------------------------------------------------------------------- |
| `source`   | str       | Yes      | Figma URL or local file path (PNG, JPG, JPEG, GIF, WEBP, PDF)             |
| `node_ids` | list[str] | No       | Figma-only: specific node IDs to parse (defaults to all top-level frames) |


**Auto-detection logic:**

- `source` contains `figma.com/file/` or `figma.com/design/` → Figma API path
- `source` ends in `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.pdf` → Image path
- Otherwise → return error with supported formats

#### 2. `FigmaClient` Class

Lives in `mcp/jira.py` alongside `JiraClient`. Reads `FIGMA_API_TOKEN` from environment. Provides methods for:

- `get_file(file_key)` → GET `/v1/files/{key}` — returns full document tree
- `get_nodes(file_key, node_ids)` → GET `/v1/files/{key}/nodes` — returns specific nodes
- `get_images(file_key, node_ids, format)` → GET `/v1/images/{key}` — returns rendered images

Handles authentication (Bearer token), rate limiting (429 retry with backoff, max 3 retries), and error responses.

### Output Schemas

#### Figma Path Output

```json
{
  "ok": true,
  "source_type": "figma",
  "file_name": "Mobile App v2",
  "screens": [
    {
      "name": "Login Screen",
      "node_id": "1:23",
      "components": [
        {
          "name": "Email Input",
          "type": "TEXT_INPUT",
          "children": [],
          "text_content": ["Email address"]
        },
        {
          "name": "Login Button",
          "type": "BUTTON",
          "children": [],
          "text_content": ["Sign In"]
        }
      ],
      "text_nodes": ["Welcome back", "Sign In", "Forgot password?"]
    }
  ],
  "design_tokens": {
    "colors": ["#1E40AF", "#F8FAFC"],
    "fonts": ["Inter", "Roboto"]
  }
}
```

The Figma document tree is walked recursively with a depth limit of 5 levels. The first level of FRAME nodes under each page are treated as screens. Within each screen, child nodes are classified by Figma type (FRAME, COMPONENT, INSTANCE, TEXT, RECTANGLE, VECTOR, GROUP, etc.) and flattened into a component list. Only nodes with meaningful names (not auto-generated like "Frame 123") or explicit component types are included — decorative/layout-only nodes are skipped. TEXT nodes are extracted separately into `text_nodes` for content analysis.

#### Image Path Output

```json
{
  "ok": true,
  "source_type": "image",
  "file_name": "dashboard-mockup.png",
  "format": "png",
  "base64_data": "<base64-encoded image>",
  "hint": "Use vision to analyze this UI screenshot. Identify screens, components, layout, text, and interactions."
}
```

The image is read from disk, base64-encoded, and returned with metadata. The LLM agent uses its native vision capabilities to analyze the UI structure.

### Modified Components

#### 3. SKILL.md Step 1 (Intake) — New Input Detection

Adds `INPUT_TYPE = "design"` alongside existing `"conversational"` and `"document"`. Also adds a hybrid detection mode for documents with embedded design references.

**Input routing:**


| PM provides                         | INPUT_TYPE         | Action                                                                           |
| ----------------------------------- | ------------------ | -------------------------------------------------------------------------------- |
| Text in chat                        | `"conversational"` | Existing behavior (unchanged)                                                    |
| File path to a PRD/doc              | `"document"`       | Existing behavior + scan for embedded design refs                                |
| Figma URL or image path             | `"design"`         | Call `parse_design(source)`, store result                                        |
| Doc with embedded Figma URLs/images | `"document"`       | Read doc, call `parse_design` on each ref, set `HAS_DESIGN_ASSETS = true`, merge |


**Hybrid mode detection:**

When `INPUT_TYPE = "document"`, the agent scans the document for:

- Figma URLs matching `figma.com/file/` or `figma.com/design/`
- Image references (markdown `![](path)` or bare file paths ending in image extensions)

Each detected reference triggers a `parse_design` call. Results are stored in `DESIGN_SOURCES` and merged with the textual content.

**Updated intake prompt:**

> "Please paste your requirements, provide a file path to a PRD, share a Figma URL, or provide a path to design screenshots."

#### 4. SKILL.md Step 2 (Analyze & Decompose) — Design-Aware Decomposition

When `INPUT_TYPE = "design"` or `HAS_DESIGN_ASSETS = true`:

- Each **screen/frame** maps to an **epic** (e.g., "Login Screen: Implement User Authentication UI")
- Each **component** within a screen maps to a **story** (e.g., "Build email input field with validation")
- **Text content** from the design informs acceptance criteria (placeholder text, button labels, error messages become testable ACs)
- In hybrid mode: **spec text drives the "why" and business logic**; **design drives the "what" and UI structure**

**New internal state variables:**


| Variable            | Initial | Description                                               |
| ------------------- | ------- | --------------------------------------------------------- |
| `HAS_DESIGN_ASSETS` | false   | Whether design files were found alongside text input      |
| `DESIGN_SOURCES`    | []      | List of parsed design outputs (from `parse_design` calls) |


### Unchanged Components

Steps 2.5 through 8 (confidence scoring, validation, PM review, Jira creation, post-creation confirmation, close) require no changes. The output of Step 2 is the same shape (epics, stories, subtasks) regardless of input type.

---

## Error Handling


| Scenario                                | Behavior                                                                                                                                                                           |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Figma URL but `FIGMA_API_TOKEN` not set | Return `{"ok": false, "error": "FIGMA_API_TOKEN not configured. Set it in .env to use Figma integration."}`. Agent tells PM to configure the token or provide screenshots instead. |
| Figma API 403 (no access)               | Return error. Agent suggests PM check file sharing permissions or export screenshots.                                                                                              |
| Figma API 404 (file not found)          | Return error. Agent asks PM to verify the URL.                                                                                                                                     |
| Figma API 429 (rate limit)              | Retry with backoff, max 3 retries. Same pattern as `JiraClient`.                                                                                                                   |
| Image file not found                    | Return `{"ok": false, "error": "File not found: <path>"}`. Agent asks PM to verify path.                                                                                           |
| Unsupported file format                 | Return `{"ok": false, "error": "Unsupported format: .<ext>. Supported: png, jpg, jpeg, gif, webp, pdf"}`                                                                           |
| Image file too large (>10MB)            | Return error suggesting PM resize or crop.                                                                                                                                         |
| Figma file has no frames                | Return `{"ok": true, "screens": []}` with warning. Agent tells PM the file appears empty.                                                                                          |
| Hybrid doc scan finds broken image refs | Log which refs failed, continue with working ones, report gaps to PM.                                                                                                              |


---

## Configuration

`**.env.example` addition:**

```
# Optional: Figma API token for design file parsing
# Get yours at https://www.figma.com/developers/api#access-tokens
FIGMA_API_TOKEN=
```

The token is optional. Without it, Figma URL input returns an error directing the PM to configure the token or fall back to screenshots. Screenshot/image input works without any additional configuration.

---

## Testing

### Unit Tests

Added to `mcp/tests/` (new file `test_design.py` or appended to `test_jira.py`):

1. **FigmaClient tests** (mocked HTTP):
  - URL parsing: extract file key from `figma.com/file/ABC123/...`, `figma.com/design/ABC123/...`, URLs with node query params
  - Node tree flattening: nested Figma document → flat screen/component list
  - Error cases: missing token, 403, 404, 429 retry behavior
2. **Image handling tests**:
  - Base64 encoding of a small test image
  - Metadata extraction (dimensions, format)
  - File-not-found error
  - Unsupported format error
  - File size limit enforcement
3. **Auto-detection tests**:
  - Figma URL correctly routes to FigmaClient
  - Image path correctly routes to image handler
  - Unknown input returns helpful error

### YAML Test Scenario

New scenario `design_input_figma.yaml` in `skills/jira-pm/tests/scenarios/`:

- Exercises full design-to-Jira flow
- Uses mocked Figma API response
- Asserts `parse_design` tool is called
- Asserts epics/stories are generated from design structure

### Fixture Files

- `skills/jira-pm/tests/fixtures/sample-figma-response.json` — representative Figma API response with 2-3 screens and multiple components

---

## File Changes Summary


| File                                                       | Change                                                                                                                        |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `mcp/jira.py`                                              | Add `FigmaClient` class, `parse_design` MCP tool, image reading helper                                                        |
| `skills/jira-pm/SKILL.md`                                  | Add `"design"` input type, hybrid mode, `HAS_DESIGN_ASSETS`/`DESIGN_SOURCES` state vars, design-aware decomposition in Step 2 |
| `.env.example`                                             | Add `FIGMA_API_TOKEN`                                                                                                         |
| `mcp/tests/test_design.py`                                 | Unit tests for FigmaClient, image handling, auto-detection                                                                    |
| `skills/jira-pm/tests/scenarios/design_input_figma.yaml`   | YAML test scenario for design-to-Jira flow                                                                                    |
| `skills/jira-pm/tests/fixtures/sample-figma-response.json` | Figma API mock fixture                                                                                                        |


