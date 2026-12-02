"""Registry parsers against canned public-API documents."""

import httpx
from pheme.http import HttpClient
from pheme.registries import Registry


def _client(handler) -> HttpClient:
    return HttpClient(transport=httpx.MockTransport(handler), min_interval=0, max_retries=0)


def test_pypi_and_npm_metadata_ignore_maintainer_fields():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/pypi/langchain/json"):
            return httpx.Response(
                200,
                json={
                    "info": {
                        "version": "0.3.0",
                        "author": "Should Not Appear",
                        "maintainer": "Also Hidden",
                    },
                    "releases": {
                        "0.0.1": [{"upload_time_iso_8601": "2023-01-02T00:00:00Z"}],
                        "0.3.0": [{"upload_time_iso_8601": "2024-05-01T00:00:00Z"}],
                    },
                },
            )
        if "pypistats.org" in url:
            return httpx.Response(200, json={"data": {"last_month": 10}, "package": "langchain"})
        if "registry.npmjs.org" in url:
            return httpx.Response(
                200,
                json={
                    "name": "@langchain/core",
                    "author": "Should Not Appear",
                    "dist-tags": {"latest": "0.2.0"},
                    "time": {"created": "2024-02-03T00:00:00.000Z"},
                },
            )
        if "api.npmjs.org" in url:
            return httpx.Response(200, json={"downloads": 4, "package": "@langchain/core"})
        return httpx.Response(404, json={"message": "Not Found"})

    registry = Registry(_client(handler))
    pypi = registry.lookup("pypi", "LangChain")
    assert pypi.exists is True
    assert pypi.version == "0.3.0"
    assert pypi.created is not None
    assert pypi.created.year == 2023
    assert pypi.downloads_last_month == 10
    npm = registry.lookup("npm", "@LangChain/Core")
    assert npm.exists is True
    assert npm.version == "0.2.0"
    assert npm.downloads_last_month == 4
    missing = registry.lookup("pypi", "not-a-real-package-name")
    assert missing.exists is False


def test_missing_download_endpoint_is_unknown_not_a_crash():
    def handler(request: httpx.Request) -> httpx.Response:
        if "pypistats.org" in str(request.url):
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(
            200,
            json={"info": {"version": "1"}, "releases": {"1": [{"upload_time_iso_8601": "2024-01-01T00:00:00Z"}]}},
        )

    record = Registry(_client(handler)).lookup("pypi", "somewhere")
    assert record.exists is True
    assert record.downloads_known is False


def test_feeds_match_the_public_document_shapes():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>bambu-status added to PyPI</title>
        <link>https://pypi.org/project/bambu-status/</link>
      </item>
    </channel></rss>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/rss/packages.xml"):
            return httpx.Response(200, text=xml)
        if "replicate.npmjs.com" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"seq": 1, "id": "@korial29/tiny-fps", "changes": [{"rev": "1"}]},
                        {"id": "_design/app"},
                    ]
                },
            )
        return httpx.Response(404)

    registry = Registry(_client(handler))
    assert registry.recent_names("pypi") == ["bambu-status"]
    assert registry.recent_names("npm") == ["@korial29/tiny-fps"]
