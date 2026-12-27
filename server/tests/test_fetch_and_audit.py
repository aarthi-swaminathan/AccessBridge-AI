"""The internet tool's safety limits and the accessibility rules."""
import time

import pytest

from a11y_server import fetcher
from a11y_server.audit import TooComplex, analyse
from a11y_server.errors import AppError
from a11y_server.fetcher import fetch_page, is_public_ip


@pytest.mark.parametrize("url", [
    "", "   ", "example.com", "ftp://example.com", "file:///etc/passwd", "javascript:alert(1)", "http://", "http://[::1",
    "http://exa mple.com", "http://a\\b.com", "http://user:pw@example.com", "http://example.com:99999", "http://example.com:0",
    "http://127.0.0.1", "http://localhost:9/", "http://LOCALHOST./", "http://0.0.0.0", "http://10.0.0.1", "http://192.168.1.1",
    "http://172.16.0.1", "http://169.254.169.254/", "http://[::1]/", "http://[fd00::1]/", "http://[::ffff:127.0.0.1]/",
    "http://2130706433/", "http://0x7f.1/", "http://printer.local/", "http://db.internal/", "http://" + "a" * 3000 + ".com",
])
async def test_unsafe_addresses_are_never_fetched(url, site):
    with pytest.raises(AppError) as caught:
        await fetch_page(url)
    assert "Next step: " in str(caught.value)


@pytest.mark.parametrize("ip,public", [("8.8.8.8", True), ("100.64.0.1", False), ("224.0.0.1", False), ("2002:7f00:1::", False),
                                       ("64:ff9b::a00:1", False), ("::ffff:10.0.0.1", False), ("2606:4700::1111", True)])
def test_public_address_rule(ip, public):
    assert is_public_ip(ip) is public


async def test_a_name_that_resolves_to_a_private_address_is_blocked(monkeypatch, site):
    async def fake(self, host, port, **kwargs):
        return [(2, 1, 6, "", ("93.184.216.34", port)), (2, 1, 6, "", ("127.0.0.1", port))]

    import asyncio
    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", fake)
    with pytest.raises(AppError, match="BLOCKED_URL"):
        await fetch_page("http://rebind.example/")


@pytest.mark.parametrize("path,code", [("/pdf", "NOT_HTML"), ("/binary", "NOT_HTML"), ("/empty", "EMPTY_PAGE"), ("/missing", "HTTP_ERROR"),
                                       ("/loop", "TOO_MANY_REDIRECTS"), ("/to-metadata", "BLOCKED_URL"), ("/to-file", "INVALID_URL")])
async def test_bad_responses(site, path, code):
    with pytest.raises(AppError) as caught:
        await fetch_page(site + path)
    assert caught.value.code == code


async def test_slow_site_times_out(site, monkeypatch):
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT", 0.3)
    with pytest.raises(AppError, match="TIMEOUT"):
        await fetch_page(site + "/slow")


async def test_size_limit_and_encodings(site):
    big = await fetch_page(site + "/huge")
    assert big.truncated and len(big.html) <= fetcher.MAX_BYTES
    assert "Café" in (await fetch_page(site + "/latin1")).html
    assert "ok" in (await fetch_page(site + "/bad-charset")).html


def rules(html):
    return {f["rule"]: f["count"] for f in analyse(html)["findings"]}


def test_bad_page_finds_each_problem():
    from conftest import BAD_PAGE

    assert rules(BAD_PAGE.decode()) == {"img-alt": 1, "form-label": 1, "button-name": 1, "link-name": 1, "link-vague": 1,
                                        "html-lang": 1, "heading-skip": 1, "no-main": 1, "zoom-disabled": 1}


def test_good_page_has_no_false_alarms():
    result = analyse("""<!doctype html><html lang="en"><head><title>Good</title>
    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=5"></head><body><main><h1>Hi</h1><h2>There</h2>
    <img src="a" alt=""><img src="b" role="presentation"><img src="c" aria-hidden="true">
    <label for="a">Name</label><input id="a"><label>Age <input></label><input aria-label="Search"><input type="hidden">
    <span id="l">City</span><input aria-labelledby="l"><input type="submit"><button><img src="d" alt="Save"></button>
    <button><svg><title>Close</title></svg></button><a href="/"><img src="e" alt="Home page"></a><a name="top"></a>
    <div hidden><img src="f"><button></button></div><table role="presentation"><tr><td>x</td></tr></table></main></body></html>""")
    assert result["findings"] == [] and result["score"] == 100


@pytest.mark.parametrize("html", ["", "<", "plain text", "<html><body></body></html>", "<div>" * 200, "<h9><h1></h1>",
                                  '<meta name=viewport content="maximum-scale=.">', '<div role=heading aria-level="999999999999">x</div>',
                                  "<input id=x><label for=x></label>", "<title>नमस्ते</title><p>हिन्दी पाठ</p>"])
def test_broken_html_never_crashes(html):
    result = analyse(html)
    assert 0 <= result["score"] <= 100


@pytest.mark.parametrize("html", ["<div>" * 20_000, "<p>x</p>" * 50_000, "<table><tr><td>" * 1500])
def test_pathological_pages_are_refused_quickly(html):
    start = time.monotonic()
    with pytest.raises(TooComplex):
        analyse(html)
    assert time.monotonic() - start < 10


def test_script_built_page_is_flagged_as_incomplete():
    assert analyse('<html lang=en><title>app</title><div id=root></div><script src=a.js></script>')["warnings"]
