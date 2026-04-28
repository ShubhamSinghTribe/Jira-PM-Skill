# PRD: Signal Intelligence Dashboard

## Problem Statement

Sales teams lack a centralized tool to discover and act on market signals. Currently, reps manually research industry trends, identify key contacts, and draft outreach emails — a process that takes hours per prospect and leads to inconsistent messaging.

## Target Users

- Sales development representatives (SDRs) managing 50+ prospects
- Account executives tracking signals across 10-20 target accounts
- Sales managers reviewing team activity and pipeline quality

## Design References

The following screenshots show the current user journey and key screens:

### Signal Generation Flow

![Signal generation screen](screenshot-2-20.png)

### Signal Categorization View

![Signal categorization and buckets](screenshot-2-31.png)

## Requirements

### Epic 1: Signal Generation

Automatically generate market signals from configured preferences.

- Users can configure signal preferences (topics, industries, keywords)
- System automatically generates signals with descriptions and associated companies
- Users can also manually generate signals using their saved preferences
- Signal generation should have configurable limits to control volume
- Each generated signal includes: trend description, key insights, and linked companies

### Epic 2: Signal Organization (Buckets)

Users need to categorize and organize generated signals into predefined buckets.

- Four fixed buckets: Liked, Meh, Uncategorized, Contact Generated
- Users can move signals between buckets
- Users can add signals to a bucket or remove them
- Uncategorized is the default bucket for new signals
- Bucket view shows signal count and allows bulk actions

### Epic 3: Contact Discovery

For each signal and associated company, generate relevant contacts to reach out to.

- Auto-generate contacts for each company linked to a signal
- Contact record includes: name, position, company, and contact ID
- Users can view contacts grouped by company and signal
- V2: Allow users to fine-tune contact generation criteria

### Epic 4: Email Outreach

Generate personalized outreach emails for discovered contacts.

- Auto-generate email drafts for each contact based on the signal context
- Users can edit generated email drafts before sending
- View generated emails vs. saved/finalized emails separately
- V2: Send emails directly from the platform

## Data Model

Based on the board's data tables:

| Entity | Fields |
|--------|--------|
| Trend | trendID (STR), userID (STR), trend (STR), key insights, keyContactId |
| Key Contact | keyContactID, name, position, company |
| Company | companyID, name, link |
| Bucket | bucketID, bucketName, trendID |

## Technical Constraints

- API-first architecture with REST endpoints
- Signal generation powered by LLM (configurable provider)
- Contact data sourced from third-party enrichment APIs
- Email generation must support templates and personalization tokens
