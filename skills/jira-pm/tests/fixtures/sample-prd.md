# PRD: Task Management Dashboard

## Problem Statement

Project managers lack visibility into team task status. They rely on manual status
meetings and spreadsheet updates, leading to delayed issue detection and poor
resource allocation.

## Target Users

- Project managers overseeing 3-5 concurrent projects
- Team leads tracking 5-10 direct reports

## Requirements

### Epic 1: Dashboard Core

Users need a central dashboard showing all active tasks across projects.

- Display task cards with title, assignee, status, and due date
- Group tasks by project with collapsible sections
- Real-time status updates without page refresh
- Search and filter by assignee, project, status, and date range

### Epic 2: Notifications System

Users need proactive alerts when tasks need attention.

- Email notifications for overdue tasks (daily digest)
- In-app notification bell with unread count
- Push notifications for task assignments and status changes
- Configurable notification preferences per user

### Epic 3: Reporting

Managers need weekly progress reports for stakeholder updates.

- Auto-generated weekly summary with task completion rates
- Export reports as PDF
- Burndown chart visualization per project
- Customizable date range for reports

## Technical Constraints

- Must integrate with existing REST API
- Response times under 2 seconds for dashboard load
- Support 100 concurrent users
