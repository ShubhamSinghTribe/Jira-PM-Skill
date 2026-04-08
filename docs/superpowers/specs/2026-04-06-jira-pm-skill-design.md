# Design Spec: Jira PM Skill — Automated Backlog Generation

**Status**: Draft
**Author**: AI Engineer + Product Manager (Agency Agents) via Brainstorming Skill
**Date**: 2026-04-06
**Submitted by**: [aagarwal@tribalscale.com](mailto:aagarwal@tribalscale.com)
**Category**: Internal Automation

---

## 1. Problem Statement

PMs at TribalScale follow a manual, repetitive workflow: write a PRD or feature description, ask ChatGPT to decompose it into Jira epics and stories, then copy-paste each ticket into Jira field by field. This is slow, error-prone, and produces inconsistent backlogs because there is no enforced template standard across projects or PMs.

**What we're solving:**

- Eliminate manual copy-paste from LLM output into Jira
- Establish a codified Jira template standard (naming, fields, priorities, estimation)
- Produce well-structured backlogs directly from requirements input

**Who experiences this:** The PM team at TribalScale — multiple PMs working across multiple Jira Cloud projects.

**Cost of not solving:** Hours of manual ticket creation per sprint cycle, inconsistent backlog quality, no enforced conventions.

---

## 2. Goals & Success Metrics


| Goal                                  | Metric                                                    | Target                                            |
| ------------------------------------- | --------------------------------------------------------- | ------------------------------------------------- |
| Eliminate manual Jira ticket creation | % of epics/stories created via agent vs. manually         | >80% for participating PMs                        |
| Enforce consistent template standard  | % of agent-created issues passing naming/field validation | 100%                                              |
| Reduce time from PRD to backlog       | Minutes from input to Jira issues created                 | <10 min for a typical feature (1 epic, 5 stories) |
| PM confidence in generated output     | Average confidence score on generated backlogs            | >75% overall                                      |


---

## 3. Non-Goals (MVP)

- Sprint creation and backlog organization (roadmap)
- Cross-session memory for long-running projects (roadmap)
- Velocity-based sprint assembly (roadmap)
- Web-based chat UI (roadmap — LangGraph upgrade path)
- PRD generation (roadmap — the agent consumes PRDs, it doesn't write them in v1)
- Custom Jira field support beyond the standard set
- Jira Data Center / Server support (Cloud only)

---

## 4. Architecture

### Pattern

Pure Agent Skill — mirrors the `agent-skills-customer-service` reference implementation. The "graph" is a markdown-defined agentic loop, not hand-wired Python code.

### System Diagram

```
PM ↔ Claude CLI (or Codex / Gemini) ↔ SKILL.md ↔ MCP Server (jira.py) ↔ Jira Cloud API
                                          │
                                          ├── references/jira-templates.md
                                          ├── assets/epic-templates.md
                                          └── assets/story-templates.md
```

### Upgrade Path (Roadmap)

When cross-session memory or web UI is needed:

```
PM ↔ Agent Chat UI ↔ LangGraph Server ↔ Deep Agent
                          │                    │
                          │                    ├── SKILL.md (unchanged)
                          │                    ├── MCP jira.py (unchanged)
                          │                    └── MemoryMiddleware (new)
                          │
                          └── langgraph/graph.py
```

No changes to the skill, MCP server, templates, or tests when upgrading.

---

## 5. Project Structure

```
jira-skill/
├── .mcp.json                              # Claude Code MCP config
├── .codex/config.toml                     # Codex MCP config
├── .gemini/settings.json                  # Gemini MCP config
├── .claude/skills -> ../skills            # Skill discovery symlink
├── .env.example                           # Credentials template
├── .gitignore
├── mcp/
│   └── jira.py                            # Jira Cloud REST API MCP server
├── skills/jira-pm/
│   ├── SKILL.md                           # 8-step agentic loop
│   ├── references/
│   │   └── jira-templates.md              # Field mappings, naming, priorities, thresholds
│   ├── assets/
│   │   ├── epic-templates.md              # Epic description template
│   │   └── story-templates.md             # Story + subtask description + AC templates
│   └── tests/
│       ├── README.md
│       ├── run_test.py                    # YAML-driven test runner
│       ├── fixtures/
│       │   └── sample-prd.md              # Test PRD fixture
│       └── scenarios/
│           ├── simple_feature_happy.yaml
│           ├── prd_full_review.yaml
│           ├── low_confidence_retry.yaml
│           ├── subtask_decomposition.yaml
│           └── auto_create_override.yaml
└── langgraph/                             # Future (roadmap)
    ├── graph.py
    └── langgraph.json
```

---

## 6. MCP Server: `mcp/jira.py`

### Authentication

Environment variables (never hardcoded, gitignored via `.env`):

- `JIRA_URL` — e.g., `https://tribalscale.atlassian.net`
- `JIRA_EMAIL` — service account email
- `JIRA_API_TOKEN` — Atlassian API token

### Tools


| Tool                                                                                                        | Purpose                                                       | Jira API Endpoint                          |
| ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------ |
| `list_projects()`                                                                                           | List available Jira projects                                  | `GET /rest/api/3/project`                  |
| `get_project(project_key)`                                                                                  | Get project details (issue types, components, labels)         | `GET /rest/api/3/project/{key}`            |
| `create_epic(project_key, summary, description, priority?, labels?, components?)`                           | Create an Epic                                                | `POST /rest/api/3/issue`                   |
| `create_story(project_key, summary, description, epic_key, priority?, labels?, components?, story_points?)` | Create a Story linked to an Epic                              | `POST /rest/api/3/issue`                   |
| `create_subtask(parent_key, summary, description, priority?, story_points?)`                                | Create a Subtask linked to a parent Story                     | `POST /rest/api/3/issue`                   |
| `search_issues(jql)`                                                                                        | Search for existing issues (duplicate detection)              | `POST /rest/api/3/search`                  |
| `get_issue(issue_key)`                                                                                      | Get full details of an issue                                  | `GET /rest/api/3/issue/{key}`              |
| `update_issue(issue_key, fields)`                                                                           | Update fields on an issue                                     | `PUT /rest/api/3/issue/{key}`              |
| `delete_issue(issue_key)`                                                                                   | Delete an issue (undo/cleanup)                                | `DELETE /rest/api/3/issue/{key}`           |
| `list_priorities()`                                                                                         | Get available priority levels                                 | `GET /rest/api/3/priority`                 |
| `list_components(project_key)`                                                                              | Get available components for a project                        | `GET /rest/api/3/project/{key}/components` |
| `list_labels()`                                                                                             | Get existing labels                                           | `GET /rest/api/3/label`                    |
| `reset_test_data(project_key)`                                                                              | Delete all agent-created issues in a project (test isolation) | Bulk delete via JQL                        |


### Design Decisions

- **No mock server.** The value proposition requires real Jira interaction. Test isolation is achieved via `reset_test_data` on a dedicated test project.
- **Stateless server.** Jira Cloud is the persistence layer. No local state files needed.
- **Rate limiting.** Retry-with-backoff for Jira API rate limits (~100 requests/minute).
- **Error convention.** All tools return `{"ok": true/false, ...}` — matching the customer service pattern.

---

## 7. Agentic Skill: `skills/jira-pm/SKILL.md`

### Frontmatter

```yaml
---
name: jira-pm
description: >
  Generate well-structured Jira epics and stories from PRDs, feature descriptions,
  or conversational input. Applies project-specific templates, naming conventions,
  and field mappings. Supports full review or auto-create modes.
license: MIT
compatibility: Requires MCP server (jira) configured in .mcp.json.
metadata:
  author: tribalscale
  version: "1.0"
  category: internal-automation
  loop-type: agentic
allowed-tools: mcp__jira__* Read
---
```

### Internal State


| Variable           | Initial Value | Description                                            |
| ------------------ | ------------- | ------------------------------------------------------ |
| `PROJECT`          | null          | Jira project record from `get_project`                 |
| `INPUT_TYPE`       | null          | `conversational` or `document`                         |
| `INPUT_CONTENT`    | null          | Raw PRD/feature description text                       |
| `EPIC_LIST`        | []            | Generated epics (validated)                            |
| `STORY_MAP`        | {}            | Stories grouped by epic: `{epic_index: [stories]}`     |
| `SUBTASK_MAP`      | {}            | Subtasks grouped by story: `{story_index: [subtasks]}` |
| `MODE`             | null          | `review` or `auto-create`                              |
| `CONFIDENCE`       | null          | Overall confidence score (0-100%)                      |
| `CREATED_ISSUES`   | []            | Jira issue keys created in this session                |
| `RETRY_COUNT`      | 0             | PM revision cycles                                     |
| `GENERATION_RETRY` | 0             | Self-improvement retry attempts                        |


### Agentic Loop

#### STEP 1 — INTAKE

**Goal:** Identify the target Jira project, input method, and control mode.

1. Ask the PM which Jira project. If they provide a key, call `get_project(project_key)`. If unsure, call `list_projects()` and present options.
2. Store result in `PROJECT`.
3. Determine input method:
  - Text pasted directly → `INPUT_TYPE = conversational`, store in `INPUT_CONTENT`
  - File path referenced → call `Read` to load, `INPUT_TYPE = document`, store in `INPUT_CONTENT`
4. Ask which mode: `review` or `auto-create`. Store in `MODE`.
5. Read template conventions from `references/jira-templates.md`.

**GOTO → STEP 2**

#### STEP 2 — ANALYZE & DECOMPOSE

**Goal:** Break input into a structured epic/story/subtask hierarchy.

1. Analyze `INPUT_CONTENT` for scope. Identify major feature areas.
2. Decompose into epics. For each:
  - Summary following naming conventions from `references/jira-templates.md`
  - Description using template from `assets/epic-templates.md`
  - Priority per priority rules
  - Labels and Components from `PROJECT` metadata
3. For each epic, decompose into stories. For each:
  - Summary following naming conventions
  - Description with acceptance criteria from `assets/story-templates.md`
  - Story points per estimation guidelines
  - Priority, Labels, Components
4. For any story estimated at 13+ points, evaluate decomposition:
  - Sub-pieces independently deliverable → peer split into sibling stories
  - Sub-pieces are implementation phases → parent-subtask split
  - Legitimately large atomic work → flag, don't split
5. Store results in `EPIC_LIST`, `STORY_MAP`, `SUBTASK_MAP`.
6. Call `search_issues(jql)` to check for duplicates. Flag conflicts.

**GOTO → STEP 2.5**

#### STEP 2.5 — SELF-REVIEW GATE

**Goal:** Evaluate confidence and self-improve before presenting to PM.

1. Score every item using the three-tier confidence model (see Section 8).
2. Identify items scoring below 70%.
3. IF all items >= 70% → **GOTO STEP 3**
4. IF any items < 70% AND `GENERATION_RETRY < 3`:
  - For each low-scoring item, identify the weakest factor
  - Apply the factor-specific retry strategy (see Section 8)
  - Regenerate only the low-scoring items
  - Increment `GENERATION_RETRY`
  - Re-score and loop back to top of Step 2.5
5. IF any items still < 70% AND `GENERATION_RETRY >= 3`:
  - Mark those items with "Needs PM input"
  - Attach the specific reason and the questions that would resolve it
  - **GOTO STEP 3**

#### STEP 3 — VALIDATE

**Goal:** Ensure all items conform to the template standard.

1. For each epic, story, and subtask, validate against `references/jira-templates.md`:
  - Naming convention compliance
  - Required fields populated
  - Story points within allowed range (1-8 for stories, 1-3 for subtasks)
  - Acceptance criteria present on every story (minimum 2, maximum 8)
  - At least one AC covers an edge case
  - Labels and components are valid for the project
2. Auto-correct validation failures and note corrections.
3. Flag duplicates with recommendation (skip, update, or create anyway).

**GOTO → STEP 4**

#### STEP 4 — PRESENT FOR REVIEW (or skip)

**Goal:** Route based on mode and confidence.

1. IF `MODE == review` → present full backlog with per-item confidence scores. **GOTO → STEP 5**
2. IF `MODE == auto-create` AND overall `CONFIDENCE >= 80%` → present brief summary, ask to confirm. On confirm → **GOTO → STEP 6**. On decline → switch to review, **GOTO → STEP 4** top.
3. IF `MODE == auto-create` AND overall `CONFIDENCE < 80%` → override to review. Explain why with specific low-scoring factors. **GOTO → STEP 5**

#### STEP 5 — PM REVIEW CYCLE

**Goal:** Incorporate PM feedback and iterate.

1. Wait for PM response.
2. IF PM approves → **GOTO → STEP 6**
3. IF PM requests edits → apply changes, re-validate, re-score, present updated structure. Increment `RETRY_COUNT`.
4. IF PM asks to regenerate → ask what to change, **GOTO → STEP 2**
5. IF `RETRY_COUNT >= 5` → suggest proceeding with current version and refining in Jira.
6. Loop within Step 5 until PM approves.

**GOTO → STEP 6**

#### STEP 6 — CREATE IN JIRA

**Goal:** Push approved backlog to Jira.

1. Create epics first. For each: call `create_epic(...)`. Store returned key in `CREATED_ISSUES`. On failure, report error.
2. Create stories linked to epics. For each: call `create_story(...)`. Store key. On failure, report error.
3. Create subtasks linked to stories. For each: call `create_subtask(...)`. Store key. On failure, report error.
4. Present creation summary with all Jira keys and URLs.

**GOTO → STEP 7**

#### STEP 7 — POST-CREATION CONFIRMATION

**Goal:** Confirm success and handle corrections.

1. Present full list of created issues with Jira links.
2. Ask if PM wants changes.
3. IF changes requested → call `update_issue` or `delete_issue`, update `CREATED_ISSUES`.
4. IF PM confirms → **GOTO → STEP 8**

#### STEP 8 — CLOSE

**Goal:** Wrap up.

1. Present final summary: total epics, stories, subtasks created; total story points; project; all issue keys with URLs.
2. Suggest next steps: refine priorities in Jira, assign to sprints, run again for new requirements.
3. **END**

---

## 8. Three-Tier Confidence Model

Confidence is a numerical score (0-100%) evaluated at three levels with 19 factors total (16 core + 3 subtask). Per-factor scores drive targeted retries.

### Tier 1: Input-Level (assessed once, applies to whole backlog)


| #   | Factor             | What It Measures                                | Retry Strategy When Low                 |
| --- | ------------------ | ----------------------------------------------- | --------------------------------------- |
| I-1 | Input specificity  | Actionable requirements vs. abstract statements | Extract assumptions, state explicitly   |
| I-2 | Input completeness | Presence of who, what, why, constraints         | Infer missing elements, flag for PM     |
| I-3 | Input consistency  | Contradictions in the input                     | Identify conflicts, pick one, note it   |
| I-4 | Scope parsability  | Clean decomposition into feature areas          | Propose boundaries, ask PM if ambiguous |


### Tier 2: Epic-Level (assessed per epic)


| #   | Factor              | What It Measures                         | Retry Strategy When Low                  |
| --- | ------------------- | ---------------------------------------- | ---------------------------------------- |
| E-1 | Scope coherence     | Single distinct deliverable per epic     | Reorganize stories between epics         |
| E-2 | Naming compliance   | Matches conventions                      | Reformat title                           |
| E-3 | Description quality | Actionable, contextual, follows template | Enrich using template structure          |
| E-4 | Story coverage      | Stories fully cover the epic's scope     | Generate additional stories for gaps     |
| E-5 | Duplication risk    | Overlap with existing Jira issues        | Differentiate scope or recommend linking |


### Tier 3: Story-Level (assessed per story)


| #   | Factor                    | What It Measures                           | Retry Strategy When Low                  |
| --- | ------------------------- | ------------------------------------------ | ---------------------------------------- |
| S-1 | AC specificity            | Testable Given/When/Then criteria          | Rewrite with specific conditions         |
| S-2 | Scope sizing              | Right-sized for a sprint (1-8 points)      | Split (peer or subtask)                  |
| S-3 | Field completeness        | All standard fields populated and valid    | Infer from context, flag unknowns        |
| S-4 | Description actionability | Developer could start working from this    | Add context, edge cases, technical notes |
| S-5 | Naming compliance         | Matches conventions                        | Reformat title                           |
| S-6 | Dependency clarity        | Implicit dependencies surfaced             | Analyze relationships, add notes         |
| S-7 | Consistency               | Similar granularity and points as siblings | Re-estimate or re-scope                  |


### Subtask-Level (assessed per subtask, when applicable)


| #   | Factor               | What It Measures                            | Retry Strategy When Low                |
| --- | -------------------- | ------------------------------------------- | -------------------------------------- |
| T-1 | Subtask granularity  | Meaningful unit, not too trivial            | Merge trivial subtasks or expand scope |
| T-2 | Coverage of parent   | Subtasks together cover parent's scope      | Generate additional subtasks for gaps  |
| T-3 | Subtask independence | Can be worked in parallel or sequence noted | Add dependency notes                   |


### Score Rollup

```
Subtask Confidence = average(T-1 through T-3)
Story Confidence   = IF story has subtasks:
                       weighted(S-1:S-7 at 70%, average of its subtasks at 30%)
                     ELSE:
                       average(S-1 through S-7)
Epic Confidence    = weighted(E-1:E-5 at 60%, average of its stories at 40%)
Overall Confidence = weighted(Tier 1 at 20%, average of all epics at 80%)
```

When a story has subtasks, the subtask scores contribute 30% to the parent story's confidence. This ensures that poorly-defined subtasks pull down the parent story's score, triggering review or retry.

### Retry Mechanism

- Per-item threshold: 70%
- Overall threshold for auto-create: 80%
- Maximum retries: 3 per item
- Each retry targets the single weakest factor on that item
- Items that can't reach 70% after 3 retries are marked "Needs PM input" with the specific question

### PM-Facing Confidence Display

```
Overall Confidence: 83%

Epic 1: User Authentication  [confidence: 91%]
  ├── Story 1.1: Login flow ..................... 93%
  ├── Story 1.2: Password reset ................. 88%
  └── Story 1.3: SSO integration ................ 84%  (improved from 61%)
       Retries: 2 | Fixed: AC specificity, description
       Split into subtasks:
       ├── Subtask 1.3.1: Configure OAuth provider ....... 2 pts
       ├── Subtask 1.3.2: Implement callback handler ...... 2 pts
       └── Subtask 1.3.3: Write integration tests ......... 2 pts

Epic 2: Dashboard MVP  [confidence: 76%]
  ├── Story 2.1: Data visualization ............. 90%
  ├── Story 2.2: Filter controls ................ 84%
  └── Story 2.3: Real-time updates .............. 55%  ⚠ NEEDS PM INPUT
       Retries: 3 (exhausted) | Weakest: S-1 AC specificity (35%)
       → What update frequency is needed?
       → Which panels refresh and which are static?
```

---

## 9. Decomposition: Epic → Story → Subtask

Three-level Jira hierarchy. When the agent detects a story is too large (13+ points or S-2 < 70%):


| Decision      | Condition                                              | Result                               |
| ------------- | ------------------------------------------------------ | ------------------------------------ |
| Peer split    | Sub-pieces are independently deliverable               | Separate stories under the same epic |
| Subtask split | Sub-pieces are implementation phases of one capability | Subtasks under the parent story      |
| No split      | Work is legitimately large and atomic                  | Flag for PM, don't split             |


Configurable in `references/jira-templates.md`:


| Setting                          | Default              |
| -------------------------------- | -------------------- |
| Max story points before flagging | 13                   |
| Preferred split strategy         | auto (agent decides) |
| Max subtasks per story           | 8                    |
| Min subtasks when splitting      | 2                    |
| Allow subtask story points       | yes                  |


---

## 10. Template Standard (`references/jira-templates.md`)

### Naming Conventions


| Issue Type | Pattern                               | Example                                          |
| ---------- | ------------------------------------- | ------------------------------------------------ |
| Epic       | `[Feature Area]: [Concise Objective]` | `User Authentication: Implement SSO Login`       |
| Story      | `[Action Verb] [what] [context]`      | `Add password reset flow via email verification` |
| Subtask    | `[Action Verb] [specific piece]`      | `Configure OAuth provider settings`              |


Rules: title case for epics, verb-first for stories/subtasks, max 120 chars, no unnecessary abbreviations.

### Priority Assignment


| Condition                               | Priority      |
| --------------------------------------- | ------------- |
| Default                                 | Medium        |
| Security, data integrity, compliance    | High          |
| User-facing blocker, core flow breakage | High          |
| Performance, tech debt, nice-to-have    | Low           |
| Infrastructure that blocks other work   | High          |
| PM explicitly specifies                 | PM's priority |


### Story Point Guidelines


| Points | Meaning                                             |
| ------ | --------------------------------------------------- |
| 1      | Trivial — config change, copy update                |
| 2      | Small — single component, well-understood           |
| 3      | Medium-small — one component, moderate logic        |
| 5      | Medium — multiple components or moderate complexity |
| 8      | Large — cross-cutting, multiple integrations        |
| 13     | Too large — flag for split                          |


### Label Conventions

`frontend`, `backend`, `fullstack`, `infrastructure`, `design-needed`, `tech-debt`, `spike`

### Confidence Thresholds


| Threshold                       | Value |
| ------------------------------- | ----- |
| Per-item minimum                | 70%   |
| Overall minimum for auto-create | 80%   |
| Retry cap                       | 3     |


---

## 11. Test Harness

### Approach

Dedicated Jira test project + cleanup. Before each test: `reset_test_data(project_key)` deletes all agent-created issues. Same YAML-driven, three-layer assertion pattern as the customer service demo.

### Three Assertion Layers


| Layer              | Mechanism                              | Example                                                |
| ------------------ | -------------------------------------- | ------------------------------------------------------ |
| Tool-call patterns | Regex on MCP tool invocations          | `mcp__jira__create_epic.*project_key=TEST`             |
| Outcome checks     | Domain-specific logic on tool commands | `epics_created: 2`, `retries_triggered: true`          |
| Quality checks     | LLM-as-judge on transcript             | "All stories have Given/When/Then acceptance criteria" |


### Domain-Specific Outcome Checks


| Key                 | Type     | What It Checks                     |
| ------------------- | -------- | ---------------------------------- |
| `epics_created`     | int      | Count of `create_epic` calls       |
| `stories_created`   | int      | Count of `create_story` calls      |
| `subtasks_created`  | int/bool | Count of `create_subtask` calls    |
| `confidence_above`  | float    | Overall confidence above threshold |
| `retries_triggered` | bool     | Self-improvement loop activated    |
| `mode_override`     | bool     | Auto-create overridden to review   |
| `naming_compliant`  | bool     | All titles match conventions       |
| `no_duplicates`     | bool     | No duplicate issues created        |


### Test Scenarios


| Scenario                     | What It Tests                                          |
| ---------------------------- | ------------------------------------------------------ |
| `simple_feature_happy.yaml`  | Clear input, auto-create, 1 epic + 3-4 stories         |
| `prd_full_review.yaml`       | Document ingestion, review mode, PM edits, then create |
| `low_confidence_retry.yaml`  | Vague input, retry mechanism, PM clarification         |
| `subtask_decomposition.yaml` | Large story triggers subtask split                     |
| `auto_create_override.yaml`  | Low confidence overrides auto-create to review         |


### Requirements

- Dedicated `TEST` project in Jira Cloud with service account permissions
- `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` in `.env`
- `claude` CLI authenticated

---

## 12. Platform Configuration

### MCP Server Config

Three platform configs, all pointing at `mcp/jira.py`:

- `.mcp.json` (Claude Code)
- `.codex/config.toml` (Codex)
- `.gemini/settings.json` (Gemini)

### Dependencies

No `requirements.txt`. PEP 723 inline script metadata:

- `mcp/jira.py`: `fastmcp`, `requests`
- `tests/run_test.py`: `pyyaml`

`uv run` resolves automatically.

### Credentials

`.env.example` provides the template. `.env` is gitignored. Required:

- `JIRA_URL`
- `JIRA_EMAIL`
- `JIRA_API_TOKEN`

---

## 13. Roadmap (Post-MVP)


| Item                           | What It Adds                                | Architecture Impact                                |
| ------------------------------ | ------------------------------------------- | -------------------------------------------------- |
| PRD generation                 | Agent writes PRDs, not just consumes them   | New skill or extended SKILL.md                     |
| Sprint creation & organization | `create_sprint`, `move_to_sprint` MCP tools | New MCP tools, extended skill                      |
| Long-running project memory    | Cross-session context persistence           | LangGraph upgrade: `graph.py` + `MemoryMiddleware` |
| Velocity-based sprint assembly | Query Jira history, compute capacity        | Analytical MCP tools + skill logic                 |
| Web chat UI                    | Non-CLI access for PMs                      | LangGraph Platform API + Agent Chat                |


All roadmap items build on the MVP architecture. The upgrade to LangGraph requires no changes to SKILL.md, MCP server, templates, or tests.

---

## 14. Key Design Decisions & Rationale


| Decision                                       | Rationale                                                                                                     |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Pure Agent Skill over LangGraph for MVP        | Fastest to ship, proven pattern, CLI-first matches user request. LangGraph upgrade path exists when needed.   |
| Single MCP server (not mock + real)            | Real Jira integration is the core value. Test isolation via dedicated project + cleanup.                      |
| Confidence as numerical score, not binary      | Gives PM actionable information about where to focus review effort. Drives targeted retries.                  |
| Three-tier confidence (19 factors)             | Per-factor scoring enables precise retry targeting — agent fixes the weakest aspect, not random regeneration. |
| Self-improvement retries before PM review      | PM only sees the agent's best work. Reduces review burden. Cap at 3 prevents infinite loops.                  |
| Three-level hierarchy (Epic → Story → Subtask) | Matches real Jira usage. Agent decides split strategy based on whether sub-pieces are independent.            |
| Template standard in editable markdown         | PMs own conventions without code changes. Edit a markdown file, agent follows new rules next run.             |
| Configurable review/auto-create mode           | Different PMs have different trust levels. Low confidence overrides auto-create as a safety rail.             |


