import os
from typing import Callable

import requests
from requests.auth import HTTPBasicAuth

JIRA_URL = os.getenv("JIRA_SERVER")
JIRA_EMAIL = os.getenv("JIRA_EMAIL")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")
JIRA_PROJECT = os.getenv("JIRA_PROJECT_KEY")


def _auth():
    return HTTPBasicAuth(JIRA_EMAIL, JIRA_API_TOKEN)


def fetch_all_tickets(org_id: str, on_ticket: Callable[[dict], None] | None = None) -> list[dict]:
    """
    Fetch tickets matching org_id via POST /rest/api/3/search/jql.
    Uses nextPageToken cursor pagination (startAt is not supported on this endpoint).
    """
    jql = f'project = {JIRA_PROJECT} AND description ~ "Organization ID: {org_id}" ORDER BY created DESC'
    url = f"{JIRA_URL}/rest/api/3/search/jql"
    issues = []
    next_token = None

    while True:
        body = {
            "jql": jql,
            "fields": ["summary", "description", "status", "created"],
            "maxResults": 50,
        }
        if next_token:
            body["nextPageToken"] = next_token

        resp = requests.post(url, auth=_auth(), json=body, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        for issue in data.get("issues", []):
            issues.append(issue)
            if on_ticket:
                on_ticket(issue)

        next_token = data.get("nextPageToken")
        if not next_token:
            break

    return issues
