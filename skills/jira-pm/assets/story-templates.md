# Story & Subtask Description Templates

Use these templates for all story and subtask descriptions. Fill in brackets with specifics.

---

## Story Description Template

### Description
[2-4 sentences: What needs to be built, why, and for whom.
Include technical context if relevant.]

### Acceptance Criteria
- [ ] Given [precondition], when [action], then [expected result]
- [ ] Given [precondition], when [action], then [expected result]
- [ ] Given [edge case], when [action], then [fallback behavior]

### Technical Notes
[Optional: implementation hints, API endpoints involved,
relevant existing code, or architectural considerations.
Only include if genuinely helpful — not boilerplate.]

### Dependencies
[Other stories this depends on, or "None"]

---

## Story Template Rules

- Minimum 2 acceptance criteria per story, maximum 8
- Every AC must be testable — no "works correctly" or "handles errors properly"
- At least one AC should cover an edge case or error scenario
- Use Given/When/Then format consistently

---

## Subtask Description Template

### Description
[1-2 sentences: What specific piece of the parent story this covers.]

### Done Criteria
- [ ] [Specific, testable condition]
- [ ] [Specific, testable condition]

### Parent Context
[Auto-populated: link to parent story and what part of the parent's scope this covers]

---

## Subtask Template Rules

- Subtasks should be 1-3 story points each
- Subtask points should sum to roughly the parent story's original estimate
- Minimum 2 subtasks when splitting, maximum 8
