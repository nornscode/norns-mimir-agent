"""Mimir declares its agents as the realm's definition when NORNS_REALM is set."""

from mimir_agent import config, worker


class _Norns:
    def __init__(self):
        self.ensured = []

    def _ensure_agent(self, agent):
        self.ensured.append(agent.name)


def test_without_a_realm_each_agent_is_upserted(monkeypatch):
    monkeypatch.delenv("NORNS_REALM", raising=False)
    norns = _Norns()
    worker.declare(norns, worker.build_agents())
    assert norns.ensured == ["mimir-agent", config.STEWARD_AGENT]


def test_with_a_realm_the_agents_go_up_as_one_definition(monkeypatch):
    monkeypatch.setenv("NORNS_REALM", "mimir")
    pushed = {}

    def define(self, realm, agents, *, channels=None, name=None):
        pushed.update(realm=realm, names=[a.name for a in agents], channels=channels)
        return {"version": 1, "summary": ""}

    monkeypatch.setattr(worker.NornsClient, "define", define)
    norns = _Norns()
    worker.declare(norns, worker.build_agents())

    assert norns.ensured == []
    assert pushed == {"realm": "mimir", "names": ["mimir-agent", config.STEWARD_AGENT],
                      "channels": {"slack": ["mimir-agent"]}}


def test_github_web_and_figma_come_from_the_shared_packs():
    agent = worker.build_mimir()
    assert agent.packs == ["github", "web", "figma"]
    assert agent.credentials == ["github", "figma"]
    own = set(agent.allowed_tools)
    assert not any(n.startswith(("github_", "read_github", "search_github", "list_github")) for n in own)
    assert "read_url" not in own and "fetch_url" not in own
