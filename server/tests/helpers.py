import json


async def call(client, name, **args):
    """Returns (is_error, parsed result or error text)."""
    result = await client.call_tool_mcp(name, args)
    text = result.content[0].text
    if result.is_error:
        return True, text
    return False, json.loads(text)


async def make_report(client, site, **extra):
    _, audit = await call(client, "audit_webpage", url=site + "/bad")
    error, saved = await call(client, "create_report", audit_id=audit["audit_id"], **extra)
    assert not error, saved
    return saved["report"]["id"]
