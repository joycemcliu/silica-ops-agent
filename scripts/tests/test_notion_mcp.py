import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("notion_rca", ROOT / "mcp-servers/notion-mcp/notion-mcp.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)

DATA_SOURCE = "8a6a2345-6124-4f8e-96b3-10c7ce486679"
PAGE = {"id": "11c1fa24-4979-4677-ae73-a08348a129d9", "url": "https://www.notion.so/example"}
THREAD = "1234567890.123456"
DOC = "https://docs.google.com/document/d/sample-doc/edit"


class NotionTicketTest(unittest.TestCase):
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
                    "parent": {"database_id": "parent-database-id"},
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
                "RCA_NOTION_TOKEN_FILE": str(token_file),
            }, clear=True), patch.object(SERVER.httpx, "Client", side_effect=lambda **kwargs: real_client(transport=transport, **kwargs)):
                self.assertEqual(SERVER.list_databases("Task Database", 1, "source-cursor"), {
                    "data_sources": [{
                        "title": "Task Database", "data_source_id": DATA_SOURCE, "database_id": "parent-database-id",
                    }],
                    "next_cursor": "next-source",
                })
                with patch.dict(SERVER.os.environ, {"RCA_NOTION_DATA_SOURCE_ID": DATA_SOURCE}):
                    self.assertEqual(SERVER.list_database_pages(1, "page-cursor"), {
                        "pages": [{"title": "Fix the issue", "page_id": PAGE["id"], "url": PAGE["url"]}],
                        "next_cursor": "next-page",
                    })

    def test_create_reuse_and_revise_the_same_ticket(self):
        stored = []
        writes = []

        def handle(request):
            self.assertEqual(request.headers["Notion-Version"], "2025-09-03")
            body = json.loads(request.content)
            if request.url.path.endswith("/query"):
                self.assertEqual(request.url.path, f"/v1/data_sources/{DATA_SOURCE}/query")
                self.assertEqual(body["filter"], {
                    "property": "Slack Thread ID", "rich_text": {"equals": THREAD},
                })
                return httpx.Response(200, json={"results": stored})
            writes.append((request.method, request.url.path, body))
            if request.method == "POST":
                stored.append(PAGE)
            return httpx.Response(200, json=PAGE)

        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "token"
            token_file.write_text("mock-notion-token")
            real_client = httpx.Client
            transport = httpx.MockTransport(handle)
            with patch.dict(SERVER.os.environ, {
                "RCA_NOTION_DATA_SOURCE_ID": DATA_SOURCE,
                "RCA_NOTION_TOKEN_FILE": str(token_file),
            }), patch.object(SERVER.httpx, "Client", side_effect=lambda **kwargs: real_client(transport=transport, **kwargs)):
                create = SERVER.create_followup_ticket
                with self.assertRaisesRegex(RuntimeError, "No existing Notion ticket"):
                    create(THREAD, "Initial", "Fix the issue", DOC, replace_existing=True)
                self.assertEqual(create(THREAD, "Initial", "Fix the issue", DOC), {
                    "action": "created", "page_id": PAGE["id"], "url": PAGE["url"],
                })
                self.assertEqual(create(THREAD, "Retry", "Fix the issue", DOC)["action"], "existing")
                self.assertEqual(create(THREAD, "Revised", "Fix the cause", DOC, replace_existing=True)["action"], "updated")
                stored.append({**PAGE, "id": DATA_SOURCE})
                with self.assertRaisesRegex(RuntimeError, "Multiple Notion tickets"):
                    create(THREAD, "Duplicate", "Fix the issue", DOC)

        self.assertEqual([(method, path) for method, path, _ in writes], [
            ("POST", "/v1/pages"), ("PATCH", f"/v1/pages/{PAGE['id']}"),
        ])
        self.assertEqual(writes[0][2]["parent"]["data_source_id"], DATA_SOURCE)
        self.assertEqual(writes[0][2]["properties"]["Slack Thread ID"]["rich_text"][0]["text"]["content"], THREAD)
        self.assertEqual(writes[0][2]["properties"]["RCA Document"], {"url": DOC})
        self.assertEqual(writes[1][2], {"properties": {
            "title": {"title": [{"type": "text", "text": {"content": "Revised"}}]},
            "Follow-up": {"rich_text": [{"type": "text", "text": {"content": "Fix the cause"}}]},
            "RCA Document": {"url": DOC},
        }})
