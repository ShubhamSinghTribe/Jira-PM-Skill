# Jira Template Standard

Single source of truth for Jira conventions used by the jira-pm agent.

---

## Naming Conventions

| Issue Type | Pattern | Example |
| --- | --- | --- |
| Epic | `[Feature Area]: [Concise Objective]` | `User Authentication: Implement SSO Login` |
| Story | `[Action Verb] [what] [context]` | `Add password reset flow via email verification` |
| Subtask | `[Action Verb] [specific piece]` | `Configure OAuth provider settings` |

**Rules:**

- Title case for epics.
- Verb-first for stories and subtasks.
- Maximum 120 characters for titles.
- No unnecessary abbreviations.

---

## Priority Assignment

| Condition | Priority |
| --- | --- |
| Default | Medium |
| Security, data integrity, compliance | High |
| User-facing blocker, core flow breakage | High |
| Performance, tech debt, nice-to-have | Low |
| Infrastructure that blocks other work | High |
| PM explicitly specifies | PM's priority |

---

## Story Point Guidelines

| Points | Meaning |
| --- | --- |
| 1 | Trivial — config change, copy update |
| 2 | Small — single component, well-understood |
| 3 | Medium-small — one component, moderate logic |
| 5 | Medium — multiple components or moderate complexity |
| 8 | Large — cross-cutting, multiple integrations |
| 13 | Too large — flag for split |

---

## Label Conventions

Use these labels where applicable:

`frontend`, `backend`, `fullstack`, `infrastructure`, `design-needed`, `tech-debt`, `spike`

---

## Confidence Thresholds

| Threshold | Value |
| --- | --- |
| Per-item minimum | 70% |
| Overall minimum for auto-create | 80% |
| Retry cap | 3 |

---

## Decomposition Preferences

| Setting | Default |
| --- | --- |
| Max story points before flagging | 13 |
| Preferred split strategy | auto (agent decides) |
| Max subtasks per story | 8 |
| Min subtasks when splitting | 2 |
| Allow subtask story points | yes |
