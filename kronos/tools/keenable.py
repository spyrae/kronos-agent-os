"""Optional Keenable web search client, enabled with KAOS_WEB_SEARCH_PROVIDER=keenable.

Docs: https://docs.keenable.ai/api-reference/search
"""

import json
import logging
import os
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

from kronos.security.egress import check_url

log = logging.getLogger("kronos.tools.keenable")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def search(query: str, count: int = 10, freshness: str = "pd") -> list[dict[str, str]]:
    key = os.environ.get("KEENABLE_API_KEY", "").strip()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-Keenable-Title": "Kronos Agent OS",
    }
    if key:
        url = "https://api.keenable.ai/v1/search"
        headers["X-API-Key"] = key
    else:
        url = "https://api.keenable.ai/v1/search/public"

    body: dict = {"query": query, "max_results": max(1, min(count, 50))}
    days = {"pd": 1, "pw": 7, "pm": 30}.get(freshness)
    if days is not None:
        body["published_after"] = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Egress restrictions propagate to the caller, as they do for Brave.
    check_url(url, tool="keenable_search")
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=15) as resp:
            data = json.loads(resp.read())
        results = []
        for item in data.get("results") or []:
            if isinstance(item, dict) and item.get("url"):
                results.append(
                    {
                        "title": item.get("title") or "",
                        "url": item["url"],
                        "description": (item.get("snippet") or "")[:300],
                    }
                )
        return results
    except urllib.error.HTTPError as e:
        log.error("Keenable search failed: HTTP %d", e.code)
        return []
    except Exception as e:
        log.error("Keenable search failed: %s", e)
        return []
