"""Where Mimir's GitHub and Figma calls go, and with which secret.

In Norns Cloud the tokens live in Norns as credentials (`github`, `figma`),
not in Mimir's env. Inside a tool call `credential(name)` gives a stand-in
for the token and the request goes to the Norns gateway, which swaps the
real token in on the way to the API. Mimir never holds it.

Self-hosted without credentials, the env token (GITHUB_TOKEN, FIGMA_TOKEN)
is used directly, and GitHub works unauthenticated for public repos.
"""

from norns import credential, gateway_url

GITHUB = "github"
FIGMA = "figma"
GITHUB_HOST = "api.github.com"
FIGMA_HOST = "api.figma.com"


def route(name: str, host: str, env_secret: str) -> tuple[str, str]:
    """The base URL for `host` and the secret (or stand-in) to send there.
    The secret is "" when there is none."""
    stand_in = credential(name)
    if stand_in:
        return gateway_url(host), stand_in
    return f"https://{host}", env_secret or ""
