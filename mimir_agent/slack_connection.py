"""Mimir's Slack through a Norns connection.

With MIMIR_SLACK_CONNECTION set (the connection's name in Norns, e.g.
"deeptree-slack"), Mimir stops running its own Slack bot. Norns holds the
Slack app's tokens as a connection; this process serves it as a gateway
(the SDK's SlackConnector), and the mimir realm's definition routes the
connection's mentions, DMs and thread replies to mimir-agent. Norns starts
the runs and posts the replies, questions and failures back in the thread.

What stays Mimir's own is what it adds to a message before the agent sees
it, in `MimirSlack.transform`: a reply that answers a parked steward run
goes to that run instead, message and file links are expanded, attached
files are read, a thread joined midway brings its earlier messages, and
the channel's project is named. The steward bridge keeps posting its
questions with a plain Slack Web client.

Without MIMIR_SLACK_CONNECTION, slack_bot.py runs as before.
"""

from __future__ import annotations

import asyncio
import logging

from norns.connectors import Connection, Inbound
from norns.connectors.slack import SlackConnector

from mimir_agent import config, slack_bot, steward_bridge

logger = logging.getLogger("mimir_agent.slack_connection")


def connection_name() -> str | None:
    import os

    return os.environ.get("MIMIR_SLACK_CONNECTION", "").strip() or None


def channels(name: str) -> list[dict]:
    """The realm's ways in when Slack comes through the connection: every
    message the connector hands in (mentions, DMs, replies in threads Mimir
    is in) goes to mimir-agent."""
    return [{"name": "slack", "connection": name, "subagent": "mimir-agent"}]


class MimirSlack(SlackConnector):
    def __init__(self):
        super().__init__()
        self.sync_client = None

    async def listen(self, conn: Connection) -> None:
        from slack_sdk import WebClient

        token = conn.secrets.get("bot_token") or ""
        # The link and file helpers in slack_bot read the token from config.
        config.SLACK_BOT_TOKEN = token
        self.sync_client = WebClient(token=token)
        if steward_bridge.bridge() is None:
            steward_bridge.start(self.sync_client)
        await super().listen(conn)

    async def to_inbound(self, conn, state, event):
        slack_bot._bot_user_id = state.bot_user_id
        return await super().to_inbound(conn, state, event)

    async def transform(self, conn: Connection, event: dict, inbound: Inbound) -> Inbound | None:
        return await asyncio.to_thread(self._transform, event, inbound)

    def _transform(self, event: dict, inbound: Inbound) -> Inbound | None:
        client = self.sync_client
        channel = inbound.chat
        text = inbound.text

        # A reply in a thread the steward asked in answers its parked run.
        steward = steward_bridge.bridge()
        if steward is not None and event.get("thread_ts"):
            try:
                if steward.answer(channel, event["thread_ts"], text) is not None:
                    return None
            except Exception as e:
                logger.error(f"steward routing failed, handling as a normal message: {e}")

        text = slack_bot._resolve_slack_links(text, client)
        text = slack_bot._resolve_slack_file_links(text, client)
        files = slack_bot._download_slack_files(event, config.SLACK_BOT_TOKEN, client=client)
        if files:
            text = text + files
        if not text:
            return None

        if event.get("thread_ts") and event["thread_ts"] != event.get("ts"):
            context = slack_bot._fetch_thread_context(channel, event["thread_ts"], event["ts"], client, slack_bot._bot_user_id)
            if context:
                text = f"{context}\n\n[Your task / the latest message]\n{text}"

        project = slack_bot._resolve_project(channel)
        prefix = f"[channel_id={channel}, project={project}]" if project else f"[channel_id={channel}]"
        inbound.text = f"{prefix} {text}"
        return inbound
