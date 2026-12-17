"""The one GitHub call Mimir still makes itself: checking a repo exists when
it is connected as a source. Everything else is the shared `github` pack."""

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

