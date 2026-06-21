# OMAP® Session Notes Exporter

A lightweight web tool that pulls admin-note tickets from the Jira OSD board, resolves session URLs via MongoDB, and exports the results as a formatted Excel file.

---

## What it does

1. You enter an **Organization ID** in the UI
2. It fetches all tickets from the configured Jira queue that belong to that org
3. For each ticket it extracts: **Ticket ID**, **Session ID**, and the **Admin Note**
4. It looks up the `document_id` from MongoDB using the session ID
5. It constructs the **Session URL**: `https://platform.dxfactor.com/member-concierge/chat-log/{document_id}`
6. It generates and downloads an `.xlsx` file with the columns below — the last three are left blank for your team to fill in manually

| Ticket ID | Session ID | Session URL | Note | Root Cause | Recommended Fix | Fixed |
|-----------|------------|-------------|------|------------|-----------------|-------|

---

## Project Structure

```
backend/
  main.py             # FastAPI server & routes
  jira_client.py      # Fetches issues from Jira Service Desk queue
  mongo_client.py     # Batch session_id → document_id lookup
  excel_generator.py  # Builds the .xlsx file in memory
  parser.py           # Extracts fields from Jira ticket descriptions (ADF)
frontend/
  index.html          # UI
  style.css           # Dark OMAP-branded theme
  app.js              # Progress steps, download trigger
.env.example          # Environment variable reference
requirements.txt      # Python dependencies
run.py                # Entry point
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

| Variable | Description |
|---|---|
| `mongo_connection_string` | MongoDB Atlas connection URI |
| `mongo_database` | Database name |
| `mongo_collection` | Collection name (e.g. `chats`) |
| `JIRA_SERVER` | Jira base URL (`https://getaltadx.atlassian.net`) |
| `JIRA_EMAIL` | Your Atlassian account email |
| `JIRA_API_TOKEN` | Jira API token — generate at [id.atlassian.net](https://id.atlassian.net/manage-profile/security/api-tokens) |
| `JIRA_PROJECT_KEY` | Project key (e.g. `OSD`) |
| `JIRA_QUEUE_ID` | Queue ID from the Jira Service Desk URL (e.g. `218`) |

### 3. Run

```bash
python run.py
```

Open **http://localhost:8000** in your browser.

---

## How to use

1. Open `http://localhost:8000`
2. Enter the **Organization ID** (e.g. `344`)
3. Click **Export Excel**
4. The file `org_344_sessions.xlsx` downloads automatically

---

## Jira Ticket Format

The tool expects each ticket description to contain these fields (populated automatically by the OMAP® admin note email):

```
Conversation ID: session_xxxxxxxxx_xxxxxxxxx
Organization ID: 344
Admin Note
<the note text>
Conversation Logs
```

---

## Notes

- Tickets are fetched from the specific Jira queue (ID `218` by default) — not via full-text JQL search
- Jira issue details are fetched concurrently (10 threads) for speed
- MongoDB lookups are batched into a single `$in` query
- If a session ID has no matching document in MongoDB, the Session URL column is left blank
