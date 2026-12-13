"""Mimir's Slack through a Norns connection (MIMIR_SLACK_CONNECTION)."""

import asyncio
from unittest.mock import MagicMock

from norns.connectors import Inbound, Sender

from mimir_agent import slack_connection, steward_bridge, worker


def test_channels_route_the_connection_to_mimir(monkeypatch):
    monkeypatch.setenv("MIMIR_SLACK_CONNECTION", "deeptree-slack")
    assert worker.realm_channels() == [{"name": "slack", "connection": "deeptree-slack", "subagent": "mimir-agent"}]
    assert [c.name for c in worker.connectors()] == ["slack"]


def test_without_the_connection_mimir_keeps_its_own_bot(monkeypatch):
    monkeypatch.delenv("MIMIR_SLACK_CONNECTION", raising=False)
    assert worker.realm_channels() == {"slack": ["mimir-agent"]}
    assert worker.connectors() == []


def _inbound(text="what changed?"):
    return Inbound(id="C1:2.2", chat="C1", thread="2.2", text=text, mentioned=True, sender=Sender(id="U1", name="Anson"))


def test_transform_names_the_channel_and_project(monkeypatch):
    connector = slack_connection.MimirSlack()
    connector.sync_client = MagicMock()
    monkeypatch.setattr(steward_bridge, "_bridge", None)
    monkeypatch.setattr("mimir_agent.slack_bot._resolve_project", lambda channel: "norns")

    out = asyncio.run(connector.transform(None, {"channel": "C1", "ts": "2.2"}, _inbound()))
    assert out.text == "[channel_id=C1, project=norns] what changed?"


def test_a_reply_to_the_steward_goes_to_its_run_not_to_mimir(monkeypatch):
    connector = slack_connection.MimirSlack()
    connector.sync_client = MagicMock()
    steward = MagicMock()
    steward.answer.return_value = 42
    monkeypatch.setattr(steward_bridge, "_bridge", steward)

    out = asyncio.run(connector.transform(None, {"channel": "C1", "ts": "3.3", "thread_ts": "2.2"}, _inbound("approve")))
    assert out is None
    steward.answer.assert_called_once_with("C1", "2.2", "approve")
