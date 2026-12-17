"""GitHub and Figma calls use the Norns gateway when a stand-in is there."""

import httpx

from mimir_agent import creds, github_api
from mimir_agent.tools import figma


def _stand_ins(monkeypatch, names):
    monkeypatch.setattr(creds, "credential", lambda name: f"nst_{name}" if name in names else None)
    monkeypatch.setattr(creds, "gateway_url", lambda host: f"https://norns.test/gateway/{host}")


def _capture(monkeypatch, body):
    seen = {}

    def fake_get(url, **kwargs):
        seen.update(url=url, headers=kwargs.get("headers", {}), params=kwargs.get("params"))
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get)
    return seen


def test_github_goes_through_the_gateway_with_the_stand_in(monkeypatch):
    _stand_ins(monkeypatch, {"github"})
    monkeypatch.setattr(github_api.config, "GITHUB_TOKEN", "ghp_env")
    seen = _capture(monkeypatch, {"full_name": "a/b"})
    github_api.get("/repos/a/b")
    assert seen["url"] == "https://norns.test/gateway/api.github.com/repos/a/b"
    assert seen["headers"]["Authorization"] == "Bearer nst_github"


def test_github_without_a_credential_uses_the_env_token(monkeypatch):
    _stand_ins(monkeypatch, set())
    monkeypatch.setattr(github_api.config, "GITHUB_TOKEN", "ghp_env")
    seen = _capture(monkeypatch, {})
    github_api.get("/repos/a/b")
    assert seen["url"] == "https://api.github.com/repos/a/b"
    assert seen["headers"]["Authorization"] == "Bearer ghp_env"


def test_github_with_nothing_goes_unauthenticated(monkeypatch):
    _stand_ins(monkeypatch, set())
    monkeypatch.setattr(github_api.config, "GITHUB_TOKEN", "")
    seen = _capture(monkeypatch, {})
    github_api.get("/repos/a/b")
    assert "Authorization" not in seen["headers"]


def test_pages_stop_on_a_short_page(monkeypatch):
    calls = []

    def fake_get(path, params=None):
        calls.append(params["page"])
        return [{"n": i} for i in range(100 if params["page"] == 1 else 3)]

    monkeypatch.setattr(github_api, "get", fake_get)
    assert len(list(github_api.pages("/x"))) == 103
    assert calls == [1, 2]


def test_gateway_refusal_message_surfaces(monkeypatch):
    _stand_ins(monkeypatch, {"github"})

    def fake_get(url, **kwargs):
        return httpx.Response(403, json={"error": {"code": "host_not_allowed", "message": "host not allowed"}},
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get)
    try:
        github_api.get("/repos/a/b")
    except github_api.GitHubError as e:
        assert e.status == 403 and e.message == "host not allowed"
    else:
        raise AssertionError("expected GitHubError")


def test_figma_goes_through_the_gateway(monkeypatch):
    _stand_ins(monkeypatch, {"figma"})
    monkeypatch.setattr(figma.config, "FIGMA_TOKEN", "")
    seen = _capture(monkeypatch, {"name": "F", "document": {"children": []}})
    figma.fetch_file("aBcD1234EFgh5678", depth=0)
    assert seen["url"] == "https://norns.test/gateway/api.figma.com/v1/files/aBcD1234EFgh5678"
    assert seen["headers"]["X-Figma-Token"] == "nst_figma"
