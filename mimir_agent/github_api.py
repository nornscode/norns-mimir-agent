"""A small GitHub REST client for the GitHub calls Mimir keeps.

It reads the API page by page with `page=` rather than following `Link`
headers: through the Norns gateway those still point at api.github.com,
where the stand-in token is worthless.
"""

import httpx

from mimir_agent import config, creds


class GitHubError(Exception):
    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def get(path: str, params: dict | None = None):
    base, token = creds.route(creds.GITHUB, creds.GITHUB_HOST, config.GITHUB_TOKEN)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Mimir/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        resp = httpx.get(f"{base}{path}", params=params or {}, headers=headers, timeout=20)
    except httpx.HTTPError as e:
        raise GitHubError(None, f"Could not reach GitHub: {e}") from e
    if resp.status_code >= 400:
        try:
            body = resp.json()
            err = body.get("error") if isinstance(body, dict) else None
            message = (err or {}).get("message") if isinstance(err, dict) else body.get("message")
        except ValueError:
            message = None
        raise GitHubError(resp.status_code, message or resp.text[:200] or f"HTTP {resp.status_code}")
    return resp.json()


def pages(path: str, params: dict | None = None, max_pages: int = 10):
    """Each item of a list endpoint, 100 a page, at most `max_pages` pages."""
    for page in range(1, max_pages + 1):
        batch = get(path, {**(params or {}), "per_page": 100, "page": page})
        if not batch:
            return
        yield from batch
        if len(batch) < 100:
            return
