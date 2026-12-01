import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("notion", ROOT / "mcp-servers/notion-mcp/notion-mcp.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)

DATA_SOURCE = "8a6a2345-6124-4f8e-96b3-10c7ce486679"
DATABASE_ID = "0d0e0a9f-d0f2-4671-95cd-bf7a2b7dc6b7"
DATABASE = {"data_sources": [{"id": DATA_SOURCE}]}
PAGE = {"id": "11c1fa24-4979-4677-ae73-a08348a129d9", "url": "https://www.notion.so/example"}
REFERENCE = "issue-42"
DEFAULTS = {
    "Product Domain": {"relation": []},
    "Type": {"select": None},
    "Priority": {"select": {"name": "TBC"}},
    "Status": {"status": {"name": "To Do"}},
    "Assignee": {"people": []},
}


def rich_text(value):
    return [{"type": "text", "text": {"content": value}}]


class NotionTicketTest(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_creates_with_only_title_and_content(self):
        tools = {tool.name: tool for tool in await SERVER.mcp.list_tools()}
        self.assertEqual(SERVER.mcp.name, "notion")
        self.assertEqual(set(tools), {"list_databases", "list_database_pages", "create_followup_ticket"})
        schema = tools["create_followup_ticket"].inputSchema
        self.assertCountEqual(schema["required"], ["page_title", "content"])
        self.assertNotIn("database_id", schema["properties"])
        content = "testing only"
        children = [{"type": "paragraph", "paragraph": {"rich_text": rich_text(content)}}]
        calls = []

        def handle(request):
            if request.method == "GET":
                self.assertEqual(request.url.path, f"/v1/databases/{DATABASE_ID}")
                return httpx.Response(200, json=DATABASE)
            self.assertEqual((request.method, request.url.path), ("POST", "/v1/pages"))
            calls.append(json.loads(request.content))
            return httpx.Response(200, json=PAGE)

        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            real_client = httpx.Client
            transport = httpx.MockTransport(handle)
            with (
                patch.dict(SERVER.os.environ, {
                    "NOTION_TOKEN_FILE": str(token_file), "NOTION_DATABASE_ID": DATABASE_ID,
                }, clear=True),
                patch.object(SERVER.httpx, "Client", side_effect=lambda **kwargs: real_client(transport=transport, **kwargs)),
            ):
                for body in (content, children):
                    _, result = await SERVER.mcp.call_tool("create_followup_ticket", {
                        "page_title": "Test ticket", "content": body,
                    })
                    self.assertEqual(result, {"page_id": PAGE["id"], "url": PAGE["url"], "action": "created"})
        self.assertEqual(calls, [{
            "parent": {"type": "data_source_id", "data_source_id": DATA_SOURCE},
            "properties": {"title": {"title": rich_text("Test ticket")}},
            "children": children,
        }] * 2)
        with self.assertRaisesRegex(ValueError, "Unsupported arguments: database_id"):
            await SERVER.mcp.call_tool("create_followup_ticket", {
                "database_id": DATA_SOURCE, "page_title": "Test ticket", "content": content,
            })
        for blank in (None, "   ", []):
            with self.assertRaisesRegex(ValueError, "requires nonempty content"):
                SERVER.create_followup_ticket("Test title", blank)
        for destination in ("", "invalid"):
            with patch.dict(SERVER.os.environ, {"NOTION_DATABASE_ID": destination}, clear=True):
                with self.assertRaisesRegex(ValueError, "Set NOTION_DATABASE_ID"):
                    SERVER.create_followup_ticket("Test title", content)

    def test_destination_requires_exactly_one_data_source_before_matching_or_writing(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(SERVER.os.environ, {"NOTION_DATABASE_ID": DATABASE_ID}, clear=True),
            patch.object(SERVER, "notion_client"),
            patch.object(SERVER, "notion_request") as request,
        ):
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            with patch.dict(SERVER.os.environ, {"NOTION_TOKEN_FILE": str(token_file)}):
                for sources in ([], DATABASE["data_sources"] * 2):
                    with self.subTest(count=len(sources)):
                        request.reset_mock(return_value=True)
                        request.return_value = {"data_sources": sources}
                        with self.assertRaisesRegex(ValueError, "must have exactly one data source"):
                            SERVER.create_followup_ticket("Test ticket", "Test body", {
                                "Reference": {"rich_text": rich_text(REFERENCE)},
                            }, match_text_property="Reference")
                        self.assertEqual(request.call_count, 1)
                        self.assertEqual(request.call_args.args[1:], ("GET", f"databases/{DATABASE_ID}", None))

    def test_lists_all_search_pages_without_a_ticket_destination(self):
        other_source = "f90d7bee-4dc0-4fde-be22-9d7c13592861"
        other_database = "c33296e3-b6a4-4ce8-8e91-af75bb574a9d"
        pages = [
            {"results": [{"id": DATA_SOURCE, "parent": {"database_id": DATABASE_ID}}], "next_cursor": "more"},
            {"results": [{"id": other_source, "parent": {"database_id": other_database}}], "next_cursor": None},
        ]
        filters = {"filter": {"property": "object", "value": "data_source"}}
        with patch.dict(SERVER.os.environ, {}, clear=True), patch.object(SERVER, "notion_list", side_effect=pages) as search:
            result = SERVER.list_databases()
        self.assertEqual([item["database_id"] for item in result["data_sources"]], [DATABASE_ID, other_database])
        self.assertIsNone(result["next_cursor"])
        self.assertEqual([call.args for call in search.call_args_list], [
            ("search", filters, 100, None),
            ("search", filters, 100, "more"),
        ])

    def test_list_data_sources_and_pages_with_cursors(self):
        def handle(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.headers["Authorization"], "Bearer mock-notion-token")
            body = json.loads(request.content)
            if request.url.path == "/v1/search":
                self.assertEqual(body, {
                    "filter": {"property": "object", "value": "data_source"},
                    "query": "Task Database",
                    "page_size": 1,
                    "start_cursor": "source-cursor",
                })
                return httpx.Response(200, json={"results": [{
                    "id": DATA_SOURCE,
                    "title": [{"plain_text": "Task "}, {"plain_text": "Database"}],
                    "parent": {"database_id": DATABASE_ID},
                    "properties": {"Task name": {"id": "title", "type": "title"}},
                }], "next_cursor": "next-source"})
            self.assertEqual(request.url.path, f"/v1/data_sources/{DATA_SOURCE}/query")
            self.assertEqual(body, {
                "page_size": 1,
                "start_cursor": "page-cursor",
                "sorts": [{"timestamp": "created_time", "direction": "descending"}],
            })
            return httpx.Response(200, json={"results": [{
                **PAGE,
                "object": "page",
                "properties": {"Task name": {"type": "title", "title": [{"plain_text": "Fix the issue"}]}},
            }], "next_cursor": "next-page"})

        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            real_client = httpx.Client
            transport = httpx.MockTransport(handle)
            with patch.dict(SERVER.os.environ, {
                "NOTION_TOKEN_FILE": str(token_file),
                "NOTION_DATABASE_ID": DATABASE_ID,
                "NOTION_PAGE_TEMPLATE_FILE": "mcp-servers/notion-mcp/task-database-template.json",
            }, clear=True), patch.object(SERVER.httpx, "Client", side_effect=lambda **kwargs: real_client(transport=transport, **kwargs)):
                self.assertEqual(SERVER.list_databases("Task Database", 1, "source-cursor"), {
                    "data_sources": [{
                        "title": "Task Database", "data_source_id": DATA_SOURCE, "database_id": DATABASE_ID,
                        "properties": {"Task name": "title"},
                        "select_options": {"Type": ["DOC", "RESEARCH", "FEAT", "BUG", "REFACTOR"]},
                        "property_defaults": DEFAULTS,
                    }],
                    "next_cursor": "next-source",
                })
                self.assertEqual(SERVER.list_database_pages(UUID(DATA_SOURCE), 1, "page-cursor"), {
                    "pages": [{"title": "Fix the issue", "page_id": PAGE["id"], "url": PAGE["url"]}],
                    "next_cursor": "next-page",
                })

    def test_creates_with_defaults_and_allows_explicit_metadata_overrides(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(SERVER.os.environ, {
                "NOTION_DATABASE_ID": DATABASE_ID,
                "NOTION_PAGE_TEMPLATE_FILE": "mcp-servers/notion-mcp/task-database-template.json",
            }),
            patch.object(SERVER, "notion_client"),
            patch.object(SERVER, "notion_request", side_effect=lambda client, method, path, payload: DATABASE if method == "GET" else PAGE) as request,
        ):
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            with patch.dict(SERVER.os.environ, {"NOTION_TOKEN_FILE": str(token_file)}):
                create = SERVER.create_followup_ticket
                title = {"title": {"title": rich_text("Test ticket")}}
                with self.assertRaisesRegex(ValueError, "Supply Type as a select property"):
                    create("Test ticket", "testing only", {"Type": {"select": {"name": "OTHER"}}})
                self.assertEqual(request.call_count, 1)
                self.assertEqual(request.call_args.args[1:], ("GET", f"databases/{DATABASE_ID}", None))
                create("Test ticket", "testing only")
                self.assertEqual(request.call_args.args[-1]["properties"], {**DEFAULTS, **title})
                overrides = {"Type": {"select": {"name": "BUG"}}, "Priority": {"select": {"name": "High"}}}
                create("Test ticket", "testing only", overrides)
                self.assertEqual(request.call_args.args[-1]["properties"], {**DEFAULTS, **title, **overrides})
                with patch.dict(SERVER.os.environ, {"NOTION_PAGE_TEMPLATE_FILE": ""}):
                    create("Test ticket", "testing only")
                self.assertEqual(request.call_args.args[-1]["properties"], title)

    def test_create_reuse_and_revise_the_same_ticket(self):
        stored = []
        writes = []

        def handle(request):
            self.assertEqual(request.headers["Notion-Version"], "2025-09-03")
            if request.method == "GET":
                self.assertEqual(request.url.path, f"/v1/databases/{DATABASE_ID}")
                return httpx.Response(200, json=DATABASE)
            body = json.loads(request.content)
            if request.url.path.endswith("/query"):
                self.assertEqual(request.url.path, f"/v1/data_sources/{DATA_SOURCE}/query")
                self.assertEqual(body["filter"], {
                    "property": "Reference", "rich_text": {"equals": REFERENCE},
                })
                return httpx.Response(200, json={"results": stored})
            writes.append((request.method, request.url.path, body))
            if request.method == "POST":
                stored.append(PAGE)
            return httpx.Response(200, json=PAGE)

        original = {
            "Reference": {"rich_text": rich_text(REFERENCE)},
            "Link": {"url": "https://example.test/reference"},
        }
        revision = {
            "Reference": original["Reference"],
        }
        create = SERVER.create_followup_ticket
        match = {"match_text_property": "Reference"}
        with self.assertRaisesRegex(ValueError, "replace_existing requires match_text_property"):
            create("Revised", None, revision, replace_existing=True)
        with self.assertRaisesRegex(ValueError, "set content to null"):
            create("Revised", "new content", revision, **match, replace_existing=True)
        with self.assertRaisesRegex(ValueError, "must name a supplied rich_text property"):
            create("Revised", "new content", revision, match_text_property="Missing")

        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            real_client = httpx.Client
            transport = httpx.MockTransport(handle)
            with (
                patch.dict(SERVER.os.environ, {
                    "NOTION_TOKEN_FILE": str(token_file), "NOTION_DATABASE_ID": DATABASE_ID,
                }, clear=True),
                patch.object(SERVER.httpx, "Client", side_effect=lambda **kwargs: real_client(transport=transport, **kwargs)),
            ):
                with self.assertRaisesRegex(RuntimeError, "No existing Notion page"):
                    create("Revised", None, revision, **match, replace_existing=True)
                self.assertEqual(create("Initial", "test body", original, **match)["action"], "created")
                self.assertEqual(create("Initial", "test body", original, **match)["action"], "existing")
                self.assertEqual(create("Revised", None, revision, **match, replace_existing=True)["action"], "updated")
                stored.append({**PAGE, "id": DATA_SOURCE})
                with self.assertRaisesRegex(RuntimeError, "Multiple Notion pages"):
                    create("Initial", "test body", original, **match)

        self.assertEqual(writes, [
            ("POST", "/v1/pages", {
                "parent": {"type": "data_source_id", "data_source_id": DATA_SOURCE},
                "properties": {**original, "title": {"title": rich_text("Initial")}},
                "children": [{"type": "paragraph", "paragraph": {"rich_text": rich_text("test body")}}],
            }),
            ("PATCH", f"/v1/pages/{PAGE['id']}", {
                "properties": {**revision, "title": {"title": rich_text("Revised")}},
            }),
        ])
