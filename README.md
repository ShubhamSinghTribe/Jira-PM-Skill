# Jira PM Skill

An AI agent skill that generates well-structured Jira epics, stories, and subtasks from PRDs, feature descriptions, conversational input, or design files (Figma URLs, screenshots). Built for use with Claude, Cursor, Codex, and Gemini CLI.

## What It Does

- Takes product requirements in any format (text, documents, Figma designs, screenshots)
- Decomposes them into a structured Jira backlog (epics → stories → subtasks)
- Applies consistent templates, naming conventions, and acceptance criteria
- Scores confidence per item and self-improves before presenting to the PM
- Creates issues in Jira Cloud via MCP tools
- Attaches design assets to the created Jira issues

## Repository Structure

```
├── mcp/
│   ├── jira.py                  # FastMCP server: Jira + Figma API tools
│   └── tests/
│       ├── test_jira.py         # Jira tool unit tests
│       └── test_design.py       # Design parsing unit tests
├── skills/
│   └── jira-pm/
│       ├── SKILL.md             # Agent skill definition (8-step agentic loop)
│       ├── assets/
│       │   ├── epic-templates.md
│       │   └── story-templates.md
│       ├── references/
│       │   └── jira-templates.md
│       └── tests/
│           ├── run_test.py      # YAML-driven test harness
│           ├── README.md
│           ├── scenarios/       # Test scenarios
│           └── fixtures/        # Test data (PRDs, Figma responses, screenshots)
├── docs/
│   └── superpowers/
│       ├── specs/               # Design specifications
│       └── plans/               # Implementation plans
├── .mcp.json                    # MCP server config (Cursor / Claude Code)
├── .env.example                 # Environment variable template
└── .gitignore
```

## Prerequisites

| Dependency | Version | Purpose |
|------------|---------|---------|
| **Python** | >= 3.10 | Runtime |
| **uv** | latest | Python package runner (handles inline deps via PEP 723) |
| **Git** | any | Version control |

### Python Packages (auto-installed by `uv run`)

These are declared as inline dependencies in each script via PEP 723 — you do **not** need to install them manually. `uv run` resolves them automatically.

| Package | Used By | Purpose |
|---------|---------|---------|
| `fastmcp` | `mcp/jira.py` | MCP server framework |
| `requests` | `mcp/jira.py` | HTTP client for Jira and Figma APIs |
| `python-dotenv` | `mcp/jira.py` | Auto-loads `.env` file |
| `pytest` | `mcp/tests/*` | Unit test framework |

### External Services

| Service | Required | Purpose |
|---------|----------|---------|
| **Jira Cloud** | Yes | Target for ticket creation |
| **Figma** | Optional | Design file parsing (only needed for Figma URL input) |

### AI Agent Host (one of)

| Host | Config File |
|------|-------------|
| **Cursor** | `.mcp.json` (already included) |
| **Claude Code** | `.mcp.json` (already included) |
| **Codex** | `.codex/config.toml` (already included) |
| **Gemini CLI** | `.gemini/settings.json` (already included) |

## Setup

### 1. Install uv

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# or via Homebrew
brew install uv
```

### 2. Clone and configure

```bash
git clone https://github.com/ShubhamSinghTribe/Jira-PM-Skill.git
cd Jira-PM-Skill

# Copy env template and fill in your credentials
cp .env.example .env
```

### 3. Set environment variables

Edit `.env` with your credentials:

```bash
# Required: Jira Cloud
JIRA_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your-jira-api-token

# Optional: Figma (only needed for Figma URL input)
FIGMA_API_TOKEN=your-figma-api-token
```

**Getting credentials:**

- **Jira API Token:** [https://id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
- **Figma API Token:** [https://www.figma.com/developers/api#access-tokens](https://www.figma.com/developers/api#access-tokens)

### 4. Verify setup

```bash
# Run unit tests (confirms Python + packages work)
uv run pytest mcp/tests/ -v

# Test MCP server starts (Ctrl+C to stop)
uv run mcp/jira.py
```

## Usage

### In Cursor / Claude Code

The MCP server is auto-configured via `.mcp.json`. Open the project and the agent can use the Jira PM skill directly.

**Invoke the skill by telling the agent:**

> "Use the Jira PM skill to create tickets from this PRD"

Or provide input in any of these formats:

- **Text:** Paste requirements directly in the conversation
- **Document:** Provide a file path to a PRD (`.md`, `.txt`)
- **Figma URL:** Share a Figma design link (`figma.com/file/...`, `figma.com/design/...`, `figma.com/board/...`)
- **Screenshots:** Provide paths to design screenshots (`.png`, `.jpg`)
- **Hybrid:** A PRD document with embedded Figma URLs or image references

### Example

```
Use project TEST. Mode: review.

Here's the PRD: skills/jira-pm/tests/fixtures/sample-prd-with-designs.md
```

The agent will:
1. Read the document and detect embedded screenshots
2. Analyze both text requirements and visual design
3. Generate epics, stories, and subtasks with confidence scores
4. Present for your review
5. Create in Jira on approval

## MCP Tools

The server exposes these tools:

| Tool | Description |
|------|-------------|
| `list_projects` | List available Jira projects |
| `get_project` | Get project details |
| `create_epic` | Create an Epic |
| `create_story` | Create a Story linked to an Epic |
| `create_subtask` | Create a Subtask linked to a Story |
| `search_issues` | Search issues via JQL |
| `get_issue` | Get issue details |
| `update_issue` | Update issue fields |
| `delete_issue` | Delete an issue |
| `list_priorities` | Get priority levels |
| `list_components` | Get project components |
| `list_labels` | Get available labels |
| `parse_design` | Parse Figma URL or image into structured UI data |
| `attach_file` | Attach a file to a Jira issue |
| `reset_test_data` | Delete all agent-created issues (test only) |

## Running Tests

```bash
# All unit tests
uv run pytest mcp/tests/ -v

# Just design parsing tests
uv run pytest mcp/tests/test_design.py -v

# Just Jira tool tests
uv run pytest mcp/tests/test_jira.py -v
```

## License

MIT
