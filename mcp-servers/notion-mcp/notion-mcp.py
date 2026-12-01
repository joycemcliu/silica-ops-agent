"""Discover Notion data sources, list their pages, and create follow-up pages."""

import argparse
import fcntl
from inspect import signature
import json
import os
from pathlib import Path
import sys
from typing import Annotated, Any
from uuid import UUID

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field, StringConstraints
from typing_extensions import NotRequired, TypedDict


ROOT = Path(__file__).resolve().parents[2]
PageSize = Annotated[int, Field(ge=1, le=100)]
PageTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
BodyText = Annotated[str, StringConstraints(min_length=1, max_length=100_000)]
BodyBlocks = Annotated[list[dict[str, Any]], Field(min_length=1, max_length=100)]


class NotionMCP(FastMCP):
    async def call_tool(self, name: str, arguments: dict[str, Any]):
        if name == "create_followup_ticket":
            unexpected = arguments.keys() - signature(create_followup_ticket).parameters.keys()
            if unexpected:
                raise ValueError(f"Unsupported arguments: {', '.join(sorted(unexpected))}.")
        return await super().call_tool(name, arguments)


mcp = NotionMCP("notion", stateless_http=True, json_response=True)


class DataSource(TypedDict):
    title: str
    data_source_id: str
    database_id: str | None
    properties: dict[str, str]
    select_options: NotRequired[dict[str, list[str]]]
    property_defaults: NotRequired[dict[str, dict[str, Any]]]


class PageTemplate(TypedDict):
    properties: dict[str, dict[str, Any]]
    select_options: dict[str, list[str]]


class DatabaseListing(TypedDict):
    data_sources: list[DataSource]
    next_cursor: str | None


class PageListing(TypedDict):
    pages: list[dict[str, str]]
    next_cursor: str | None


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


def notion_client(token):
    return httpx.Client(
        base_url="https://api.notion.com/v1/",
        headers={"Authorization": f"Bearer {token}", "Notion-Version": "2025-09-03"},
        timeout=20,
    )


def notion_request(client, method, path, payload):
    try:
        response = client.request(method, path, json=payload)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        raise RuntimeError(f"Notion rejected the {method} request (HTTP {error.response.status_code}).") from None
    except (httpx.RequestError, ValueError):
        raise RuntimeError("No usable response from Notion. If the tool was saving a ticket, check the data source before retrying.") from None


def notion_list(path, filters, page_size, cursor):
    payload = {"page_size": page_size, **filters}
    if cursor is not None:
        payload["start_cursor"] = cursor
    _, token = read_token("NOTION_TOKEN_FILE")
    with notion_client(token) as client:
        return notion_request(client, "POST", path, payload)


def plain_title(rich_text):
    return "".join(part.get("plain_text", "") for part in rich_text)


def configured_database_id() -> UUID:
    try:
        return UUID(os.environ.get("NOTION_DATABASE_ID", ""))
    except ValueError:
        raise ValueError("Set NOTION_DATABASE_ID to the destination database UUID in .env.notion.") from None


def configured_page_template() -> PageTemplate | None:
    configured_path = os.environ.get("NOTION_PAGE_TEMPLATE_FILE")
    if not configured_path:
        return None
    path = ROOT / Path(configured_path).expanduser()
    return json.loads(path.read_text(encoding="utf-8"))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
def list_databases(query: str = "", page_size: PageSize | None = None, cursor: str | None = None) -> DatabaseListing:
    """Discover all Notion data sources visible to the connection through Notion search.

    Omit query to search all titles. Omit page_size to fetch all search result pages.
    To fetch one page at a time, supply page_size and pass next_cursor as cursor
    with the same query to continue. Use the returned data_source_id to list pages.
    The configured destination also reports its property_defaults and select_options.
    """
    filters = {"filter": {"property": "object", "value": "data_source"}}
    if query:
        filters["query"] = query
    try:
        destination = configured_database_id()
    except ValueError:
        destination = None
    sources: list[DataSource] = []
    while True:
        result = notion_list("search", filters, page_size or 100, cursor)
        for source in result["results"]:
            database_id = source.get("parent", {}).get("database_id")
            item: DataSource = {
                "title": plain_title(source.get("title", [])),
                "data_source_id": source["id"],
                "database_id": database_id,
                "properties": {name: prop["type"] for name, prop in source.get("properties", {}).items()},
            }
            if destination is not None and database_id == str(destination):
                page_template = configured_page_template()
                if page_template is not None:
                    item["select_options"] = page_template["select_options"]
                    item["property_defaults"] = page_template["properties"]
            sources.append(item)
        cursor = result.get("next_cursor")
        if page_size is not None or cursor is None:
            return {"data_sources": sources, "next_cursor": cursor}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
def list_database_pages(data_source_id: UUID, page_size: PageSize = 20, cursor: str | None = None) -> PageListing:
    """List page titles, IDs, and URLs in the selected Notion data source.

    Pass next_cursor as cursor to continue. Results are newest-created first.
    """
    result = notion_list(f"data_sources/{data_source_id}/query", {
        "sorts": [{"timestamp": "created_time", "direction": "descending"}],
    }, page_size, cursor)
    pages = []
    for page in result["results"]:
        if page["object"] != "page":
            continue
        title = next((prop["title"] for prop in page["properties"].values() if prop["type"] == "title"), [])
        pages.append({"title": plain_title(title), "page_id": page["id"], "url": page["url"]})
    return {"pages": pages, "next_cursor": result.get("next_cursor")}


def ticket_result(page, action):
    if not page.get("id") or not page.get("url"):
        raise RuntimeError("Notion did not return a ticket ID and URL. Check the data source before retrying.")
    return {"page_id": page["id"], "url": page["url"], "action": action}


def text_match_filter(properties, name):
    try:
        segments = properties[name]["rich_text"]
        if not isinstance(segments, list):
            raise TypeError
        value = "".join(segment["text"]["content"] for segment in segments)
    except (KeyError, TypeError):
        value = ""
    if not value.strip():
        raise ValueError("match_text_property must name a supplied rich_text property containing text.")
    return {"property": name, "rich_text": {"equals": value}}


def text_runs(value: str) -> list[dict[str, Any]]:
    return [
        {"type": "text", "text": {"content": value[start:start + 1000]}}
        for start in range(0, len(value), 1000)
    ]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True))
def create_followup_ticket(
    page_title: PageTitle,
    content: BodyText | BodyBlocks | None,
    properties: dict[str, dict[str, Any]] | None = None,
    match_text_property: str | None = None,
    replace_existing: bool = False,
) -> dict[str, str]:
    """Create an approved Notion page in the configured database's only data source.

    For a new page, content must be nonempty plain text or a list of Notion blocks.
    Optional properties override the configured metadata defaults.
    Pass match_text_property to reuse a page by an exact rich_text property value.
    For a property-only revision, pass replace_existing=true and content=null.
    """
    if replace_existing and match_text_property is None:
        raise ValueError("replace_existing requires match_text_property.")
    if replace_existing and content is not None:
        raise ValueError("For a property-only revision, set content to null.")
    if not replace_existing and (not content or isinstance(content, str) and not content.strip()):
        raise ValueError("A new page requires nonempty content.")
    properties = properties or {}
    if "title" in properties or any("title" in prop for prop in properties.values()):
        raise ValueError("Use page_title to set the title.")
    properties = {**properties, "title": {"title": text_runs(page_title)}}
    match_filter = text_match_filter(properties, match_text_property) if match_text_property is not None else None
    database_id = configured_database_id()
    credential_path, token = read_token("NOTION_TOKEN_FILE")
    # Share the query/write lock across stdio and HTTP processes using this token file.
    with credential_path.open() as lock, notion_client(token) as client:
        fcntl.flock(lock, fcntl.LOCK_EX)
        database = notion_request(client, "GET", f"databases/{database_id}", None)
        data_sources = database.get("data_sources", [])
        if len(data_sources) != 1:
            raise ValueError(f"The database configured by NOTION_DATABASE_ID must have exactly one data source. Found {len(data_sources)}.")
        data_source_id = UUID(data_sources[0]["id"])
        if match_filter is not None:
            matches = notion_request(client, "POST", f"data_sources/{data_source_id}/query", {
                "filter": match_filter,
                "page_size": 2,
            })
            pages = matches["results"]
            if len(pages) > 1 or matches.get("has_more"):
                raise RuntimeError("Multiple Notion pages match this property. Resolve the duplicate before retrying.")
            if pages:
                if not replace_existing:
                    return ticket_result(pages[0], "existing")
                page = notion_request(client, "PATCH", f"pages/{UUID(pages[0]['id'])}", {"properties": properties})
                return ticket_result(page, "updated")
            if replace_existing:
                raise RuntimeError("No existing Notion page matches this property.")

        page_template = configured_page_template()
        if page_template is not None:
            properties = {**page_template["properties"], **properties}
            for name, options in page_template["select_options"].items():
                if name not in properties:
                    continue
                selected = properties[name].get("select", {})
                if selected is not None and (not isinstance(selected, dict) or selected.get("name") not in options):
                    raise ValueError(f"Supply {name} as a select property using one of: {', '.join(options)}.")
        children = [{"type": "paragraph", "paragraph": {"rich_text": text_runs(content)}}] if isinstance(content, str) else content
        page = notion_request(client, "POST", "pages", {
            "parent": {"type": "data_source_id", "data_source_id": str(data_source_id)},
            "properties": properties,
            "children": children,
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
            read_token("NOTION_TOKEN_FILE")
            _, http_token = read_token("NOTION_MCP_HTTP_TOKEN_FILE")
        except RuntimeError as error:
            sys.exit(str(error))
        sys.path.insert(0, str(ROOT / "mcp-servers"))
        from mcp_http import serve_http

        serve_http(mcp, args.host, args.port, http_token)
    else:
        mcp.run()
