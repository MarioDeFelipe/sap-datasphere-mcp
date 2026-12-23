"""Every advertised tool must tell the client whether it only reads.

Clients decide from these labels when to ask the user first, so the dangerous
mistake is a tool that changes something and says it does not. The handler
check below derives the changing tools from the code instead of a list, so it
also catches a new tool, or an old one that starts writing.

Run with:  pytest tests/test_tool_annotations.py -v
"""

import asyncio
import importlib.metadata as md
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("USE_MOCK_DATA", "true")

pytestmark = pytest.mark.skipif(
    int(md.version("mcp").split(".")[0]) < 2,
    reason="SDK v2 surface; not present on the 1.x line",
)

WRITE_TOOLS = {
    "run_task_chain",
    "create_database_user",
    "update_database_user",
    "reset_database_user_password",
    "delete_database_user",
}
DESTRUCTIVE_TOOLS = WRITE_TOOLS - {"create_database_user"}


def _list(monkeypatch, mode, full):
    from mcp import Client
    import sap_datasphere_mcp_server as srv

    monkeypatch.setenv("DATASPHERE_TOOL_PROFILE", "full" if full else "lean")
    monkeypatch.setenv("DATASPHERE_EXPOSE_DIAGNOSTICS", "true" if full else "false")

    async def go():
        async with Client(srv.server, mode=mode) as client:
            return (await client.list_tools()).tools

    return asyncio.run(go())


@pytest.mark.parametrize("mode", ["legacy", "auto"])
@pytest.mark.parametrize("full,count", [(False, 39), (True, 49)])
def test_every_tool_is_labelled(monkeypatch, mode, full, count):
    tools = _list(monkeypatch, mode, full)
    assert len(tools) == count
    for tool in tools:
        a = tool.annotations
        assert a is not None, tool.name
        assert a.title and tool.title == a.title, tool.name
        assert a.read_only_hint is not None, tool.name
        assert a.destructive_hint is not None, tool.name


def test_labels_match_what_the_tools_do(monkeypatch):
    tools = {t.name: t.annotations for t in _list(monkeypatch, "auto", True)}
    assert {n for n, a in tools.items() if not a.read_only_hint} == WRITE_TOOLS
    assert {n for n, a in tools.items() if a.destructive_hint} == DESTRUCTIVE_TOOLS


def test_labels_use_protocol_names_on_the_wire(monkeypatch):
    tool = next(t for t in _list(monkeypatch, "auto", False)
                if t.name == "delete_database_user")
    wire = tool.model_dump(by_alias=True, exclude_none=True)["annotations"]
    assert wire == {
        "title": "Delete database user",
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
    }


def _handlers():
    """Tool name -> source of its branch in ``_execute_tool``."""
    src = (ROOT / "sap_datasphere_mcp_server.py").read_text(encoding="utf-8")
    parts = re.split(r'\n    (?:el)?if name == "([a-z0-9_]+)":\n', src)
    return dict(zip(parts[1::2], parts[2::2]))


def _connector_methods_that_change_something():
    """Connector helpers that send anything but a GET."""
    src = (ROOT / "auth" / "datasphere_auth_connector.py").read_text(encoding="utf-8")
    parts = re.split(r"\n    async def (\w+)\(", src)
    return {
        name for name, body in zip(parts[1::2], parts[2::2])
        if name != "_make_request"
        and re.search(r"_make_request\(\s*['\"](POST|PUT|PATCH|DELETE)['\"]", body)
    }


def _changes_something(body):
    # Adjacent string literals: "datasphere", "dbusers", "password", "reset"
    cli = re.findall(r'"datasphere",\s*"dbusers",\s*"([a-z]+)"', body)
    helpers = "|".join(sorted(_connector_methods_that_change_something()))
    http = re.search(rf"datasphere_connector\.({helpers})\(", body)
    return bool(http) or any(cmd != "list" for cmd in cli)


def test_handlers_that_change_something_are_not_labelled_read_only():
    from tool_descriptions import READ_ONLY_TOOL_TITLES

    handlers = _handlers()
    missing = set(READ_ONLY_TOOL_TITLES) | WRITE_TOOLS
    missing -= set(handlers)
    assert not missing, f"no handler found for {sorted(missing)}"
    assert {n for n, b in handlers.items() if _changes_something(b)} == WRITE_TOOLS


def test_unknown_tool_is_treated_as_destructive():
    from tool_descriptions import get_tool_annotations

    a = get_tool_annotations("brand_new_tool")
    assert a["read_only_hint"] is False
    assert a["destructive_hint"] is True
