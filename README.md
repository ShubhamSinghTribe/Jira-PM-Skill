# Jira PM Skill

An AI agent skill that turns product requirements into a well-structured Jira backlog — automatically. Feed it a PRD, paste a feature description, share a Figma URL, or drop in design screenshots, and it will generate epics, stories, and subtasks with consistent templates, acceptance criteria, and confidence scoring.

Built for Product Managers who want to spend less time writing tickets and more time on product outcomes.

---

## Table of Contents

- [What It Does](#what-it-does)
- [How It Works](#how-it-works)
- [Supported Input Formats](#supported-input-formats)
- [Prerequisites](#prerequisites)
- [Step-by-Step Setup](#step-by-step-setup)
- [Usage Guide](#usage-guide)
- [MCP Tools Reference](#mcp-tools-reference)
- [Project Structure](#project-structure)
- [Running Tests](#running-tests)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

---

## What It Does

| Capability | Description |
|---|---|
| **Multi-format input** | Accepts PRDs, feature descriptions, Figma URLs, screenshots, or any combination |
| **Structured decomposition** | Breaks requirements into epics, stories, and subtasks following your team's conventions |
| **Confidence scoring** | Rates every generated item (0–100%) across 19 quality factors and self-improves before showing you the result |
| **Template compliance** | Enforces naming conventions, Given/When/Then acceptance criteria, story point guidelines, and field validation |
| **Duplicate detection** | Searches existing Jira issues for overlap before creating new ones |
| **Review and auto-create modes** | Choose to review everything before creation, or let the agent create automatically when confidence is high |
| **Design-to-Jira** | Parses Figma files into screens and components, maps them to epics and stories, and attaches design assets to created issues |
| **Hybrid mode** | Merges textual requirements with embedded design references in the same document |

---

## How It Works

The skill runs an 8-step agentic loop:

```
STEP 1  Intake          → Identify project, input format, and mode
STEP 2  Decompose       → Break input into epics / stories / subtasks
STEP 2.5 Self-Review    → Score confidence, retry low items (up to 3x)
STEP 3  Validate        → Check template compliance, auto-correct issues
STEP 4  Present         → Show the backlog with confidence scores
STEP 5  PM Review       → Incorporate feedback, iterate until approved
STEP 6  Create in Jira  → Push to Jira in dependency order, attach design files
STEP 7  Confirm         → Present created issue keys, handle corrections
STEP 8  Close           → Final summary with Jira URLs and next steps
```

The agent follows these steps in order. It never skips steps, never invents steps, and always presents its best work before asking you to review.

---

## Supported Input Formats

| Format | How to provide it | Example |
|---|---|---|
| **Conversational** | Paste requirements directly in chat | *"Build a user authentication system with SSO, password reset, and MFA"* |
| **Document** | Provide a file path to a PRD | *"Here's the PRD: `docs/prd-auth.md`"* |
| **Figma URL** | Share any Figma link | *"Parse this design: `https://figma.com/file/ABC123/App-Redesign`"* |
| **Screenshot / Image** | Provide a path to a local image | *"Here's the mockup: `designs/dashboard.png`"* |
| **Hybrid** | A document with embedded Figma URLs or images | A PRD `.md` file containing `![](screenshot.png)` references |

Supported Figma URL patterns: `figma.com/file/...`, `figma.com/design/...`, `figma.com/board/...`

Supported image formats: `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`

---

## Prerequisites

Before you begin, make sure you have:

| # | Requirement | Version | Check command |
|---|---|---|---|
| 1 | **Python** | 3.10 or higher | `python3 --version` |
| 2 | **uv** (Python package runner) | latest | `uv --version` |
| 3 | **Git** | any | `git --version` |
| 4 | **Jira Cloud account** | — | You need a project with API access |
| 5 | **AI agent host** (one of below) | — | See [Supported Hosts](#supported-ai-agent-hosts) |

### Supported AI Agent Hosts

This skill works with any of the following. Pick whichever you already use — config files are included for each:

| Host | Config file (included) | Install link |
|---|---|---|
| **Cursor** | `.mcp.json` | [cursor.com](https://cursor.com) |
| **Claude Code (CLI)** | `.mcp.json` | [claude.ai/code](https://claude.ai/code) |
| **Codex** | `.codex/config.toml` | [openai.com/codex](https://openai.com/codex) |
| **Gemini CLI** | `.gemini/settings.json` | [github.com/google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli) |

---

## Step-by-Step Setup

### Step 1 — Install uv

`uv` is a fast Python package runner. It handles all dependencies automatically — you never need to run `pip install` manually.

**macOS / Linux:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Homebrew:**

```bash
brew install uv
```

**Windows:**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Verify the installation:

```bash
uv --version
```

### Step 2 — Clone the repository

```bash
git clone https://github.com/ShubhamSinghTribe/Jira-PM-Skill.git
cd Jira-PM-Skill
```

### Step 3 — Create your environment file

```bash
cp .env.example .env
```

Now open `.env` in your editor and fill in your credentials:

```bash
# ─── Required: Jira Cloud ────────────────────────────────────────────
JIRA_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your-jira-api-token

# ─── Optional: Figma (only needed for Figma URL input) ───────────────
FIGMA_API_TOKEN=your-figma-api-token
```

### Step 4 — Get your API tokens

#### Jira API Token (required)

1. Go to [https://id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Click **Create API token**
3. Give it a label (e.g. "Jira PM Skill")
4. Copy the token and paste it as `JIRA_API_TOKEN` in your `.env`
5. Set `JIRA_URL` to your Atlassian domain (e.g. `https://mycompany.atlassian.net`)
6. Set `JIRA_EMAIL` to the email address associated with your Atlassian account

#### Figma API Token (optional — only for Figma URL input)

1. Go to [https://www.figma.com/developers/api#access-tokens](https://www.figma.com/developers/api#access-tokens)
2. Click **Get personal access token**
3. Copy the token and paste it as `FIGMA_API_TOKEN` in your `.env`

> **Note:** If you skip the Figma token, you can still use screenshots and images. The Figma token is only needed when you provide a `figma.com/...` URL as input.

### Step 5 — Verify the installation

Run the unit tests to confirm everything works:

```bash
uv run pytest mcp/tests/ -v
```

Expected output:

```
mcp/tests/test_design.py   ... 23 passed
mcp/tests/test_jira.py     ... 12 passed
================================ 35 passed ================================
```

Optionally, verify the MCP server starts:

```bash
uv run mcp/jira.py
```

You should see the FastMCP server start up. Press `Ctrl+C` to stop it.

### Step 6 — Open in your AI agent host

**Cursor:** Open the `Jira-PM-Skill` folder in Cursor. The `.mcp.json` file is auto-detected — no additional configuration needed.

**Claude Code:** Navigate to the project directory and start Claude Code. It reads `.mcp.json` automatically.

```bash
cd Jira-PM-Skill
claude
```

**Codex:** The `.codex/config.toml` file is included. Open the project in Codex.

**Gemini CLI:** The `.gemini/settings.json` file is included. Navigate to the project and start Gemini CLI.

That's it — the skill is ready to use.

---

## Usage Guide

### Basic workflow

Tell the agent what you want and which Jira project to target:

```
Use project MYPROJ. Mode: review.

Build a user authentication system with:
- Email/password login
- Password reset via email
- SSO integration for enterprise accounts
- Multi-factor authentication
```

The agent will:
1. Fetch your project metadata from Jira
2. Decompose the requirements into epics, stories, and subtasks
3. Score each item's confidence (0–100%)
4. Self-improve any low-scoring items (up to 3 retries)
5. Present the full backlog for your review
6. Create everything in Jira once you approve

### Input examples

#### From a PRD document

```
Use project MYPROJ. Mode: review.

Here's the PRD: docs/product-requirements.md
```

The agent reads the file, extracts requirements, and scans for any embedded design references.

#### From a Figma design

```
Use project MYPROJ. Mode: review.

Here's the design for our e-commerce app:
https://www.figma.com/file/ABC123def/E-Commerce-Redesign
```

The agent calls the Figma API, extracts screens and components, and maps them to epics and stories.

#### From screenshots

```
Use project MYPROJ. Mode: review.

Here are the mockups:
- designs/homepage.png
- designs/checkout-flow.png
```

The agent reads and base64-encodes the images, uses its vision capabilities to identify UI components, and generates stories from them.

#### Hybrid mode (document + designs)

```
Use project MYPROJ. Mode: review.

Here's the full spec with embedded designs: docs/prd-with-mockups.md
```

If the document contains Markdown image references (`![](screenshot.png)`) or Figma URLs, the agent automatically detects them and merges textual requirements with visual design data.

### Modes

| Mode | Behavior |
|---|---|
| `review` (default) | Agent presents the full backlog with confidence scores. You review, request changes, and approve before anything is created in Jira. |
| `auto-create` | If overall confidence is 80%+, the agent asks for a quick confirmation and creates. If below 80%, it falls back to review mode. |

### Reviewing the output

The agent presents results in a tree format with confidence scores:

```
Overall Confidence: 87%

Epic 1: User Authentication  [confidence: 91%]
  ├── Story 1.1: Add login flow with email/password .......... 93%  3 pts
  ├── Story 1.2: Add password reset via email ................ 88%  5 pts
  └── Story 1.3: Integrate SSO for enterprise accounts ....... 84%  8 pts
       Retries: 2 | Fixed: AC specificity, description
       Split into subtasks:
       ├── Subtask 1.3.1: Configure OAuth provider ........... 2 pts
       ├── Subtask 1.3.2: Implement callback handler ......... 3 pts
       └── Subtask 1.3.3: Write integration tests ............ 2 pts
```

Items marked `⚠ Needs PM input` include specific questions for you to answer.

### After creation

Once the agent creates issues in Jira, it presents a summary:

```
Created in MYPROJ:

Epic: MYPROJ-101 — User Authentication: Implement SSO Login
  ├── MYPROJ-102 — Add login flow with email and password ........ 3 pts
  ├── MYPROJ-103 — Add password reset flow via email ............. 5 pts
  └── MYPROJ-104 — Integrate SSO for enterprise accounts ......... 8 pts
       ├── MYPROJ-105 — Configure OAuth provider settings ........ 2 pts
       ├── MYPROJ-106 — Implement callback handler ............... 3 pts
       └── MYPROJ-107 — Write integration tests .................. 2 pts
```

You can then ask the agent to update fields, delete issues, or add more.

---

## MCP Tools Reference

These are the tools the MCP server exposes. The AI agent calls them automatically — you don't need to invoke them manually.

### Jira Tools

| Tool | Parameters | Description |
|---|---|---|
| `list_projects` | — | List all accessible Jira projects |
| `get_project` | `project_key` | Get project details (issue types, components) |
| `create_epic` | `project_key`, `summary`, `description`, `priority?`, `labels?`, `components?` | Create an Epic |
| `create_story` | `project_key`, `summary`, `description`, `epic_key`, `priority?`, `labels?`, `components?`, `story_points?` | Create a Story linked to an Epic |
| `create_subtask` | `parent_key`, `summary`, `description`, `priority?`, `story_points?` | Create a Subtask linked to a Story |
| `search_issues` | `jql` | Search issues via JQL |
| `get_issue` | `issue_key` | Get full issue details |
| `update_issue` | `issue_key`, `fields` | Update fields on an existing issue |
| `delete_issue` | `issue_key` | Delete an issue |
| `list_priorities` | — | Get available priority levels |
| `list_components` | `project_key` | Get components for a project |
| `list_labels` | — | Get all existing labels |
| `attach_file` | `issue_key`, `file_path` | Attach a local file to a Jira issue |
| `reset_test_data` | `project_key` | Delete all agent-created issues (testing only) |

### Design Tools

| Tool | Parameters | Description |
|---|---|---|
| `parse_design` | `source`, `node_ids?` | Parse a Figma URL or local image into structured UI data |

`parse_design` auto-detects the input type:
- **Figma URL** → calls the Figma API, extracts screens, components, and text nodes
- **Image path** → reads the file, base64-encodes it, returns metadata for LLM vision analysis

---

## Project Structure

```
Jira-PM-Skill/
├── mcp/
│   ├── jira.py                     # FastMCP server: all Jira + Figma + design tools
│   └── tests/
│       ├── test_jira.py            # Unit tests for Jira tools (12 tests)
│       └── test_design.py          # Unit tests for design parsing (23 tests)
│
├── skills/
│   └── jira-pm/
│       ├── SKILL.md                # The skill definition (8-step agentic loop)
│       ├── assets/
│       │   ├── epic-templates.md   # Epic description template
│       │   └── story-templates.md  # Story and subtask description templates
│       ├── references/
│       │   └── jira-templates.md   # Naming conventions, point scales, label sets
│       └── tests/
│           ├── run_test.py         # YAML-driven integration test harness
│           ├── README.md           # Test harness documentation
│           ├── scenarios/          # 6 YAML test scenarios
│           │   ├── simple_feature_happy.yaml
│           │   ├── prd_full_review.yaml
│           │   ├── low_confidence_retry.yaml
│           │   ├── subtask_decomposition.yaml
│           │   ├── auto_create_override.yaml
│           │   └── design_input_figma.yaml
│           └── fixtures/           # Test data
│               ├── sample-prd.md
│               ├── sample-prd-with-designs.md
│               ├── sample-figma-response.json
│               ├── screenshot-2-20.png
│               └── screenshot-2-31.png
│
├── docs/
│   └── superpowers/
│       ├── specs/                  # Design specification documents
│       └── plans/                  # Implementation plan documents
│
├── .mcp.json                       # MCP config for Cursor / Claude Code
├── .codex/config.toml              # MCP config for Codex
├── .gemini/settings.json           # MCP config for Gemini CLI
├── .env.example                    # Environment variable template
├── .gitignore
└── README.md
```

### Key files explained

| File | What it does |
|---|---|
| `mcp/jira.py` | The MCP server. A single Python script that exposes all 15 tools. Uses PEP 723 inline dependencies — `uv run` handles installation automatically. |
| `skills/jira-pm/SKILL.md` | The skill definition the AI agent follows. Contains the 8-step loop, confidence model, templates, and behavioral guidelines. |
| `skills/jira-pm/references/jira-templates.md` | Naming conventions, priority rules, story point scales, label sets, and decomposition preferences. Edit this to customize for your team. |
| `skills/jira-pm/assets/epic-templates.md` | Template for epic descriptions. Edit to match your team's format. |
| `skills/jira-pm/assets/story-templates.md` | Templates for story and subtask descriptions. Edit to match your team's format. |

---

## Running Tests

### Unit tests

```bash
uv run pytest mcp/tests/ -v
```

This runs all 35 unit tests covering Jira tools and design parsing, with no external API calls (everything is mocked).

To run subsets:

```bash
# Design parsing tests only
uv run pytest mcp/tests/test_design.py -v

# Jira tool tests only
uv run pytest mcp/tests/test_jira.py -v
```

### Integration tests (YAML-driven)

These require a live Jira instance, a configured `TEST` project, and Claude CLI installed:

```bash
# Run all scenarios
uv run skills/jira-pm/tests/run_test.py skills/jira-pm/tests/scenarios/

# Run a single scenario
uv run skills/jira-pm/tests/run_test.py skills/jira-pm/tests/scenarios/simple_feature_happy.yaml

# Verbose output (full transcripts)
uv run skills/jira-pm/tests/run_test.py --verbose skills/jira-pm/tests/scenarios/

# JSON report
uv run skills/jira-pm/tests/run_test.py --json-report skills/jira-pm/tests/scenarios/
```

### Test scenarios

| Scenario | What it validates |
|---|---|
| `simple_feature_happy.yaml` | Basic feature → epic + stories, happy path |
| `prd_full_review.yaml` | Full PRD document → review mode with PM feedback |
| `low_confidence_retry.yaml` | Agent self-improves low-confidence items |
| `subtask_decomposition.yaml` | Large stories get split into subtasks |
| `auto_create_override.yaml` | Auto-create mode falls back to review when confidence is low |
| `design_input_figma.yaml` | Figma URL → design-aware epic and story generation |

---

## Troubleshooting

### "FIGMA_API_TOKEN not configured"

You provided a Figma URL but haven't set the token. Either:
- Add `FIGMA_API_TOKEN` to your `.env` file (see [Step 4](#step-4--get-your-api-tokens))
- Or use screenshots instead of Figma URLs — take screenshots of your designs and provide file paths

### "Jira API returned 401"

Your Jira credentials are invalid. Verify:
- `JIRA_URL` matches your Atlassian domain exactly (e.g. `https://mycompany.atlassian.net`)
- `JIRA_EMAIL` is the email tied to your Atlassian account
- `JIRA_API_TOKEN` is a valid, non-expired API token

### "Project not found"

The project key you specified doesn't exist or your account doesn't have access. Run the skill with `list_projects` to see available projects, or ask the agent: *"What Jira projects are available?"*

### Tests fail with `ModuleNotFoundError`

Make sure you're running tests with `uv run`, not bare `pytest`:

```bash
# Correct
uv run pytest mcp/tests/ -v

# Incorrect (won't resolve inline dependencies)
pytest mcp/tests/ -v
```

### MCP server not detected by Cursor / Claude Code

Ensure you opened the project **root folder** (the one containing `.mcp.json`) in your editor. The MCP config won't be found if you open a subfolder.

### Figma URL returns empty screens

- Make sure the Figma file is shared (at least "can view" access for the token owner)
- FigJam boards may have different node structures — try providing specific `node_ids` in the URL
- If the file uses heavily nested auto-layout, some component names may be auto-generated and filtered out

### Image too large

The maximum supported image size is 10 MB. Resize or compress the image before providing it.

---

## Customization

### Changing templates

Edit these files to match your team's conventions:

- `skills/jira-pm/references/jira-templates.md` — naming patterns, priorities, point scales, labels
- `skills/jira-pm/assets/epic-templates.md` — epic description format
- `skills/jira-pm/assets/story-templates.md` — story and subtask description format

### Changing confidence thresholds

In `skills/jira-pm/references/jira-templates.md`, adjust:

```
Per-item minimum:              70%   (items below this trigger retry)
Overall minimum for auto-create: 80%  (below this, auto-create falls back to review)
Retry cap:                     3     (max self-improvement attempts per item)
```

### Adding labels or components

Labels and components are pulled live from your Jira project. Add them in Jira, and the agent will pick them up automatically.

---

## Dependencies Summary

Everything is managed automatically by `uv`. There are no manual install steps.

### Runtime

| Package | Version | Purpose |
|---|---|---|
| `fastmcp` | latest | MCP server framework |
| `requests` | latest | HTTP client for Jira and Figma REST APIs |
| `python-dotenv` | latest | Loads `.env` file automatically |

### Testing

| Package | Version | Purpose |
|---|---|---|
| `pytest` | latest | Unit test framework |

### External services

| Service | Required | Credentials needed |
|---|---|---|
| Jira Cloud | Yes | URL + email + API token |
| Figma | Optional | Personal access token |

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/my-feature`)
3. Make your changes
4. Run tests (`uv run pytest mcp/tests/ -v`)
5. Commit and push
6. Open a pull request

---

## License

MIT
