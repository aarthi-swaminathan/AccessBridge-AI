"""The promises the server makes to any client: tool list, permissions, approvals, errors."""
import asyncio
import json
import time

import httpx
import pytest
from fastmcp import Client

from a11y_server.server import create_server, view_ticket
from a11y_server.store import Store
from helpers import call, make_report

TOOLS = {"audit_webpage", "create_report", "read_reports", "update_report", "delete_report", "show_dashboard"}


def assert_actionable(text, code):
    assert text.startswith(code + ": "), text
    assert "Next step: " in text, text


def owner_client(config, origin=None):
    client = httpx.Client(base_url=config.base_url, follow_redirects=False, trust_env=False)
    response = httpx.get(config.base_url + "/login", params={"key": config.owner}, trust_env=False)
    assert response.status_code == 303 and "httponly" in response.headers["set-cookie"].lower()
    client.cookies.set("a11y_owner", response.cookies["a11y_owner"])
    client.headers.update({"Origin": origin or config.base_url, "X-A11y-Action": "1"})
    return client


def approve(config, approval_id, decision="approve"):
    with owner_client(config) as owner:
        return owner.post(f"/api/approvals/{approval_id}", json={"decision": decision})


# ---- tool list ------------------------------------------------------------
async def test_tool_list_contract(writer):
    async with writer() as c:
        tools = {t.name: t for t in await c.list_tools()}
        assert set(tools) == TOOLS
        assert tools["audit_webpage"].input_schema["required"] == ["url"]
        assert tools["audit_webpage"].annotations.open_world_hint is True
        assert tools["delete_report"].annotations.destructive_hint is True
        assert tools["read_reports"].annotations.read_only_hint is True
        assert not {"approve", "decide"} & set(" ".join(tools).split("_")), "no tool may approve a deletion"
        assert [p.name for p in await c.list_prompts()] == ["audit_and_show"]


# ---- permissions ------------------------------------------------------------
@pytest.mark.parametrize("key", [None, "wrong-key-wrong-key", "owner"])
def test_no_key_wrong_key_and_owner_key_are_rejected(live, key):
    headers = {"Accept": "application/json, text/event-stream"}
    if key:
        headers["Authorization"] = "Bearer " + (live.owner if key == "owner" else key)
    r = httpx.post(live.base_url + "/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, trust_env=False)
    assert r.status_code == 401


async def test_reader_is_refused_every_write_and_nothing_changes(live, writer, reader, site):
    async with writer() as c:
        report = await make_report(c, site)
    before = live.data_file.read_bytes()
    async with reader() as c:
        for name, args in [("create_report", {"audit_id": "aud_x"}), ("update_report", {"report_id": report, "status": "fixed"}), ("delete_report", {"report_id": report})]:
            error, text = await call(c, name, **args)
            assert error
            assert_actionable(text, "PERMISSION_DENIED")
        error, audit = await call(c, "audit_webpage", url=site + "/bad")
        assert not error and "audit_id" not in audit
        assert not (await call(c, "read_reports"))[0]
        assert not (await call(c, "show_dashboard"))[0]
    assert live.data_file.read_bytes() == before


async def test_stdio_is_read_only_unless_asked(config):
    async with Client(create_server(config, stdio_role="reader")) as c:
        error, text = await call(c, "delete_report", report_id="R-0001")
    assert error
    assert_actionable(text, "PERMISSION_DENIED")


# ---- approval ---------------------------------------------------------------
async def test_delete_waits_for_the_owner(live, writer, site):
    async with writer() as c:
        report = await make_report(c, site)
        _, ask = await call(c, "delete_report", report_id=report)
        _, again = await call(c, "delete_report", report_id=report)
        assert ask["status"] == "approval_required" and ask["deleted"] is False
        assert again["approval_id"] == ask["approval_id"], "asking twice must not queue two approvals"
        assert not (await call(c, "read_reports", report_id=report))[0], "still there"

        url = f"{live.base_url}/api/approvals/{ask['approval_id']}"
        # The agent's own key cannot approve, nor can another website using the owner's cookie.
        agent = httpx.post(url, json={"decision": "approve"}, headers={"Authorization": f"Bearer {live.writer}", "Origin": live.base_url, "X-A11y-Action": "1"}, trust_env=False)
        assert agent.status_code == 403
        with owner_client(live, origin="http://127.0.0.1:9999") as other:
            assert other.post(url, json={"decision": "approve"}).status_code == 403
        with owner_client(live) as owner:
            del owner.headers["X-A11y-Action"]
            assert owner.post(url, json={"decision": "approve"}).status_code == 403
        assert not (await call(c, "read_reports", report_id=report))[0]

        assert approve(live, ask["approval_id"]).json()["status"] == "approved"
        error, text = await call(c, "read_reports", report_id=report)
        assert error
        assert_actionable(text, "REPORT_NOT_FOUND")
        assert approve(live, ask["approval_id"]).status_code == 409, "an approval works once"


async def test_denied_changed_and_expired_approvals_delete_nothing(live, writer, site):
    async with writer() as c:
        report = await make_report(c, site)
        _, ask = await call(c, "delete_report", report_id=report)
        assert approve(live, ask["approval_id"], "deny").json()["status"] == "denied"

        _, ask = await call(c, "delete_report", report_id=report)
        await call(c, "update_report", report_id=report, note="changed after the request")
        assert approve(live, ask["approval_id"]).json()["status"] == "stale"

        _, ask = await call(c, "delete_report", report_id=report)
        data = json.loads(live.data_file.read_text(encoding="utf-8"))
        data["approvals"][ask["approval_id"]]["expires"] = time.time() - 1
        live.data_file.write_text(json.dumps(data), encoding="utf-8")
        assert approve(live, ask["approval_id"]).status_code == 409
        assert not (await call(c, "read_reports", report_id=report))[0]


# ---- CRUD and errors ----------------------------------------------------
async def test_crud_round_trip(writer, site):
    async with writer() as c:
        report = await make_report(c, site, note="first")
        _, one = await call(c, "read_reports", report_id=report.lower())
        assert one["report"]["note"] == "first" and one["report"]["score"] < 60
        _, updated = await call(c, "update_report", report_id=report, status="fixed", title="Renamed", expected_version=1)
        assert updated["report"] == {**updated["report"], "status": "fixed", "title": "Renamed", "version": 2}
        _, listed = await call(c, "read_reports", status="fixed", search="RENAM")
        assert [r["id"] for r in listed["reports"]] == [report]
        assert (await call(c, "read_reports", search="nothing-like-this"))[1]["total"] == 0


@pytest.mark.parametrize("name,args,code", [
    ("create_report", {"audit_id": "aud_missing"}, "AUDIT_NOT_FOUND"),
    ("read_reports", {"report_id": "R-9999"}, "REPORT_NOT_FOUND"),
    ("read_reports", {"report_id": "../../etc/passwd"}, "REPORT_NOT_FOUND"),
    ("read_reports", {"status": "done"}, "INVALID_STATUS"),
    ("read_reports", {"report_id": 5}, "INVALID_ARGUMENTS"),
    ("update_report", {"report_id": "R-0001"}, "NOTHING_TO_UPDATE"),
    ("update_report", {"report_id": "R-0001", "status": "done"}, "INVALID_STATUS"),
    ("update_report", {"report_id": "R-0001", "title": "   "}, "INVALID_TITLE"),
    ("update_report", {"report_id": "R-0001", "surprise": 1}, "INVALID_ARGUMENTS"),
    ("delete_report", {}, "INVALID_ARGUMENTS"),
    ("delete_report", {"report_id": "R-9999"}, "REPORT_NOT_FOUND"),
    ("show_dashboard", {"report_id": "R-9999"}, "REPORT_NOT_FOUND"),
    ("audit_webpage", {"url": "ftp://example.com"}, "INVALID_URL"),
    ("drop_database", {}, "UNKNOWN_TOOL"),
])
async def test_every_failure_says_what_to_do_next(writer, name, args, code):
    async with writer() as c:
        error, text = await call(c, name, **args)
    assert error
    assert_actionable(text, code)


async def test_duplicate_and_version_conflict(writer, site):
    async with writer() as c:
        _, audit = await call(c, "audit_webpage", url=site + "/bad")
        await call(c, "create_report", audit_id=audit["audit_id"])
        assert_actionable((await call(c, "create_report", audit_id=audit["audit_id"]))[1], "DUPLICATE_REPORT")
        assert_actionable((await call(c, "update_report", report_id="R-0001", note="n", expected_version=7))[1], "VERSION_CONFLICT")


@pytest.mark.parametrize("content", [b"{not json", b"[]", b'{"schema": 9}', b"\xff\xfe\x00",
                                     b'{"schema":1,"next_report":1,"audits":{},"reports":{"R-1":{}},"approvals":{}}'])
async def test_damaged_file_is_reported_and_never_overwritten(live, writer, site, content):
    live.data_file.write_bytes(content)
    async with writer() as c:
        for name, args in [("read_reports", {}), ("audit_webpage", {"url": site + "/bad"}), ("show_dashboard", {})]:
            error, text = await call(c, name, **args)
            assert error
            assert_actionable(text, "STORAGE_CORRUPT")
    assert live.data_file.read_bytes() == content


def test_parallel_writers_never_lose_a_report(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "r.json"
    audit = {"url": "u", "page_title": "t", "score": 1, "counts": {}, "findings": [], "readability": None, "warnings": []}
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda _: Store(path).create(Store(path).add_audit(audit))["id"], range(25)))
    assert len(set(ids)) == 25 == len(Store(path).all())


async def test_long_and_hostile_text_is_bounded_and_cleaned(writer, site):
    async with writer() as c:
        report = await make_report(c, site, title="A\x00\u202eB" + "x" * 500, note="n" * 9000)
        _, one = await call(c, "read_reports", report_id=report)
    assert len(one["report"]["title"]) == 120 and "\x00" not in one["report"]["title"] and "\u202e" not in one["report"]["title"]
    assert len(one["report"]["note"]) == 2000


# ---- the UI ---------------------------------------------------------------
async def test_dashboard_is_prefab_and_neutralises_templates(writer, site):
    async with writer() as c:
        result = await c.call_tool_mcp("show_dashboard", {})
        assert "$prefab" in result.structured_content and "No reports yet" in json.dumps(result.structured_content)
        await make_report(c, site, title="{{ fix_0 }}", note="{{{{ 1+1 }}}} </script><script>alert(1)</script>")
        result = await c.call_tool_mcp("show_dashboard", {"report_id": "R-0001"})
    wire = json.dumps(result.structured_content)
    assert "{{ fix_0 }}" not in wire and "{{ 1+1 }}" not in wire
    info = json.loads(result.content[0].text)
    page = httpx.get(info["dashboard_url"], trust_env=False)
    assert page.status_code == 200 and "<script>alert(1)</script>" not in page.text
    assert page.headers["x-frame-options"] == "DENY"


async def test_dashboard_link_needs_a_valid_ticket(live):
    async with httpx.AsyncClient(base_url=live.base_url, trust_env=False) as web:
        assert (await web.get("/dashboard")).status_code == 401
        for ticket in ["", "abc", "9999999999.bad", "9999999999.é", view_ticket(live, -5)]:
            assert (await web.get("/dashboard", params={"ticket": ticket})).status_code == 401, ticket
        good = await web.get("/dashboard", params={"ticket": view_ticket(live)})
        assert good.status_code == 200 and "Approve delete" not in good.text
        assert (await web.get("/login", params={"key": "é" * 30})).status_code == 403


# ---- the web edge -----------------------------------------------------------
def test_other_websites_and_rebound_names_are_refused(live):
    for headers in [{"Host": "evil.example"}, {"Origin": "https://evil.example"}, {"Origin": "null"}]:
        r = httpx.get(live.base_url + "/dashboard", headers=headers, trust_env=False)
        assert r.status_code == 403, headers
    extension = httpx.get(live.base_url + "/dashboard", headers={"Origin": "chrome-extension://abcdef"}, trust_env=False)
    assert extension.status_code == 401
    assert httpx.post(live.base_url + "/mcp", content=b"x" * 200_000, trust_env=False).status_code == 413
