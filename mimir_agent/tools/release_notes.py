import logging
from datetime import datetime, timezone

from norns import tool

from mimir_agent import creds, github_api
from mimir_agent.github_api import GitHubError

logger = logging.getLogger(__name__)


@tool(pack="github", credentials=[creds.GITHUB])
def draft_release_notes(repo: str, since: str, until: str = "") -> str:
    """Fetch merged pull requests and releases from any GitHub repo for a date range.
    YOU MUST USE THIS TOOL when a user asks for release notes. This works with any
    public GitHub repo — not just the repos in GITHUB_REPOS config.

    Args:
        repo: Repository in owner/repo format (e.g. "amackera/norns")
        since: Start date in YYYY-MM-DD format
        until: End date in YYYY-MM-DD format (defaults to today)
    """
    try:
        since_dt = datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return f"Invalid date format for 'since': {since}. Use YYYY-MM-DD."

    if until:
        try:
            until_dt = datetime.strptime(until, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return f"Invalid date format for 'until': {until}. Use YYYY-MM-DD."
    else:
        until_dt = datetime.now(timezone.utc)

    def when(stamp):
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None

    try:
        github_api.get(f"/repos/{repo}")
    except GitHubError as e:
        return f"Could not access repo '{repo}': {e.message}"

    # Gather merged PRs. The list is ordered by last update, not by merge
    # date, so an old PR that was commented on recently can come first; only
    # a PR last *updated* before the window means everything after it is
    # out of range too (a PR is always updated at or after its merge).
    pr_lines = []
    release_lines = []
    try:
        pulls = github_api.pages(
            f"/repos/{repo}/pulls", {"state": "closed", "sort": "updated", "direction": "desc"}
        )
        for pr in pulls:
            updated = when(pr.get("updated_at"))
            if updated is not None and updated < since_dt:
                break
            merged = when(pr.get("merged_at"))
            if merged is None or merged < since_dt or merged > until_dt:
                continue
            labels = ", ".join(l["name"] for l in pr.get("labels") or []) or "none"
            author = (pr.get("user") or {}).get("login", "unknown")
            pr_lines.append(
                f"- #{pr['number']}: {pr['title']} (by @{author}, merged {merged.strftime('%Y-%m-%d')}) [labels: {labels}]"
            )
            if len(pr_lines) >= 100:
                break

        # Gather releases, newest first
        for release in github_api.pages(f"/repos/{repo}/releases", max_pages=3):
            pub = when(release.get("published_at"))
            if pub is None:
                continue
            if pub < since_dt:
                break
            if pub > until_dt:
                continue
            body_snippet = (release.get("body") or "")[:500]
            release_lines.append(
                f"- {release['tag_name']}: {release.get('name') or release['tag_name']} ({pub.strftime('%Y-%m-%d')})\n  {body_snippet}"
            )
    except GitHubError as e:
        return f"GitHub error reading '{repo}': {e.message}"

    # Build output
    output = f"## Release Data for {repo} ({since} to {until or 'today'})\n\n"
    output += f"### Merged Pull Requests ({len(pr_lines)})\n"
    output += "\n".join(pr_lines) if pr_lines else "No merged PRs in this period."
    output += f"\n\n### Releases ({len(release_lines)})\n"
    output += "\n".join(release_lines) if release_lines else "No releases in this period."

    return output[:8000]
