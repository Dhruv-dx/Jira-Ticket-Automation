import re


def extract_text_from_adf(node) -> str:
    """Recursively extract plain text from Atlassian Document Format (ADF)."""
    if isinstance(node, str):
        return node
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "text":
        return node.get("text", "")
    parts = [extract_text_from_adf(child) for child in node.get("content", [])]
    separator = "\n" if node.get("type") in ("paragraph", "heading", "bulletList", "listItem") else ""
    return separator.join(p for p in parts if p)


def parse_description(raw) -> dict:
    """
    Parse a Jira ticket description (ADF dict or plain string) and return:
      session_id, org_id, note
    """
    text = extract_text_from_adf(raw) if isinstance(raw, dict) else (raw or "")

    session_id = _extract(r"Conversation ID:\s*(\S+)", text)
    org_id = _extract(r"Organization ID:\s*(\d+)", text)

    note_match = re.search(
        r"Admin Note\s*\n+(.*?)\n*(?:Conversation Logs|$)", text, re.DOTALL | re.IGNORECASE
    )
    note = note_match.group(1).strip() if note_match else ""

    return {"session_id": session_id, "org_id": org_id, "note": note}


def _extract(pattern: str, text: str) -> str:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else ""
