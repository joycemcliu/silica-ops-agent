"""Create and revise RCA follow-up tickets in a configured Notion data source."""

import argparse
import fcntl
import os
from pathlib import Path
import sys
from typing import Annotated
from uuid import UUID

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import StringConstraints


ROOT = Path(__file__).resolve().parents[2]
THREAD_PROPERTY = "Slack Thread ID"
ThreadID = Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]{6}$", max_length=32)]
TicketText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
RcaDocURL = Annotated[str, StringConstraints(
    pattern=r"^https://docs\.google\.com/document/(?:u/[0-9]+/)?d/[A-Za-z0-9_-]+(?:[/?#][^\s]*)?$",
    max_length=2000,
)]
mcp = FastMCP("notion_rca", stateless_http=True, json_response=True)


def read_token(setting):
    configured_path = os.environ.get(setting)
    if not configured_path:
        raise RuntimeError(f"Set {setting} to a token file path.")
    path = ROOT / Path(configured_path).expanduser()
    try:
        token = path.read_text().strip()
    except (OSError, UnicodeError):
        raise RuntimeError(f"Unable to read {setting}.") from None
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise RuntimeError(f"{setting} must contain a single bearer token.")
    return path, token


def notion_settings():
    try:
        data_source_id = str(UUID(os.environ.get("RCA_NOTION_DATA_SOURCE_ID", "")))
    except ValueError:
        raise RuntimeError("Set RCA_NOTION_DATA_SOURCE_ID to the Notion data source UUID.") from None
    path, token = read_token("RCA_NOTION_TOKEN_FILE")
    return data_source_id, path, token


def notion_request(client, method, path, payload):
    try:
        response = client.request(method, path, json=payload)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        raise RuntimeError(f"Notion rejected the {method} request (HTTP {error.response.status_code}).") from None
    except (httpx.RequestError, ValueError):
        raise RuntimeError("No usable response from Notion. Check the data source before retrying a write.") from None


def ticket_result(page, action):
    if not page.get("id") or not page.get("url"):
        raise RuntimeError("Notion did not return a ticket ID and URL. Check the data source before retrying.")
    return {"page_id": page["id"], "url": page["url"], "action": action}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True))
def create_followup_ticket(
    slack_thread_id: ThreadID,
    title: TicketText,
    description: TicketText,
    rca_doc_url: RcaDocURL,
    replace_existing: bool = False,
) -> dict[str, str]:
    """Save an approved RCA follow-up ticket with its Google Doc link.

    Use the original escalation's root Slack timestamp. A matching ticket is returned
    unchanged by default. Use replace_existing for an approved revision of a matching
    ticket's title, follow-up description, and RCA link. Returns the Notion page URL.
    """
    data_source_id, credential_path, token = notion_settings()
    # Share the query/write lock across stdio and HTTP processes using this token file.
    with credential_path.open() as lock, httpx.Client(
        base_url="https://api.notion.com/v1/",
        headers={"Authorization": f"Bearer {token}", "Notion-Version": "2025-09-03"},
        timeout=20,
    ) as client:
        fcntl.flock(lock, fcntl.LOCK_EX)
        matches = notion_request(client, "POST", f"data_sources/{data_source_id}/query", {
            "filter": {"property": THREAD_PROPERTY, "rich_text": {"equals": slack_thread_id}},
            "page_size": 2,
        })
        pages = matches["results"]
        if len(pages) > 1 or matches.get("has_more"):
            raise RuntimeError("Multiple Notion tickets match this Slack thread. Resolve the duplicate before retrying.")
        if pages and not replace_existing:
            return ticket_result(pages[0], "existing")
        if replace_existing and not pages:
            raise RuntimeError("No existing Notion ticket matches this Slack thread.")

        properties = {
            "title": {"title": [{"type": "text", "text": {"content": title}}]},
            "Follow-up": {"rich_text": [{"type": "text", "text": {"content": description}}]},
            "RCA Document": {"url": rca_doc_url},
        }
        if pages:
            page = notion_request(client, "PATCH", f"pages/{UUID(pages[0]['id'])}", {"properties": properties})
            return ticket_result(page, "updated")
        properties[THREAD_PROPERTY] = {"rich_text": [{"type": "text", "text": {"content": slack_thread_id}}]}
        page = notion_request(client, "POST", "pages", {
            "parent": {"type": "data_source_id", "data_source_id": data_source_id},
            "properties": properties,
        })
        return ticket_result(page, "created")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP at /mcp instead of stdio")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=60012)
    args = parser.parse_args()
    if args.http:
        try:
            notion_settings()
            _, http_token = read_token("RCA_NOTION_MCP_HTTP_TOKEN_FILE")
        except RuntimeError as error:
            sys.exit(str(error))
        sys.path.insert(0, str(ROOT / "mcp-servers"))
        from mcp_http import serve_http

        serve_http(mcp, args.host, args.port, http_token)
    else:
        mcp.run()
