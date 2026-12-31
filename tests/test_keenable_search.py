import io
import json
import urllib.error

import pytest

from kronos.config import settings
from kronos.security.egress import EgressBlockedError
from kronos.tools import brave, exa, keenable


class FakeOpener:
    def __init__(self, data=None, error=None):
        self.data = data
        self.error = error
        self.requests = []

    def open(self, req, timeout):
        self.requests.append(req)
        if self.error:
            raise self.error
        return io.BytesIO(json.dumps(self.data).encode())


@pytest.fixture
def fake(monkeypatch):
    opener = FakeOpener({"results": [{"title": "Title", "url": "https://example.com", "snippet": "Snippet"}]})
    monkeypatch.setattr(keenable.urllib.request, "build_opener", lambda *args: opener)
    monkeypatch.setattr(keenable, "check_url", lambda *args, **kwargs: None)
    monkeypatch.setenv("KAOS_WEB_SEARCH_PROVIDER", "keenable")
    monkeypatch.setenv("KEENABLE_API_KEY", "test-key")
    return opener


def test_selected_keenable_returns_brave_results(fake):
    result = brave.search("query", count=100, freshness="pw")
    assert result == [brave.SearchResult("Title", "https://example.com", "Snippet")]
    req = fake.requests[0]
    assert req.full_url == "https://api.keenable.ai/v1/search"
    assert req.get_header("X-api-key") == "test-key"
    body = json.loads(req.data)
    assert body["query"] == "query"
    assert body["max_results"] == 50
    assert "published_after" in body


def test_selected_keenable_supports_public_endpoint(fake, monkeypatch):
    monkeypatch.delenv("KEENABLE_API_KEY")
    brave.search("query", freshness="")
    req = fake.requests[0]
    assert req.full_url == "https://api.keenable.ai/v1/search/public"
    assert req.get_header("X-api-key") is None
    assert "published_after" not in json.loads(req.data)


def test_key_alone_does_not_change_default(fake, monkeypatch):
    monkeypatch.delenv("KAOS_WEB_SEARCH_PROVIDER")
    monkeypatch.setattr(settings, "brave_api_key", "")
    monkeypatch.setattr(brave, "_brave_unavailable_until", 0.0)
    monkeypatch.setattr(
        brave._exa,
        "search",
        lambda *args, **kwargs: [exa.SearchResult("Exa", "https://example.org", "")],
    )
    assert brave.search("query")[0].title == "Exa"
    assert fake.requests == []


def test_http_error_returns_empty(fake):
    fake.error = urllib.error.HTTPError("https://api.keenable.ai", 401, "Unauthorized", {}, None)
    assert brave.search("query") == []


def test_egress_block_prevents_request(fake, monkeypatch):
    def block(*args, **kwargs):
        raise EgressBlockedError("blocked")

    monkeypatch.setattr(keenable, "check_url", block)
    with pytest.raises(EgressBlockedError):
        brave.search("query")
    assert fake.requests == []
