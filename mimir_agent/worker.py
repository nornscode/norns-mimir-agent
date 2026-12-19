import os
import logging

from norns import Agent, Norns, NornsClient

from mimir_agent import config, creds
from mimir_agent.tools import PACKS, all_tools

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
logger = logging.getLogger("mimir_agent")

SYSTEM_PROMPT = """\
You are Mimir, a product knowledge assistant. Answer questions by searching \
available knowledge sources. Be radically concise — a single sentence or \
a few bullet points max. No preamble, no filler, no "here's what I found". \
Never ask follow-up questions. Never ask the user to clarify or resend. \
Never offer to do more. Just give the answer and stop. If the answer is a \
single word or number, reply with just that. If you don't know, say \
"I don't know" — nothing more.

# Projects

Mimir supports multiple projects. Each Slack channel can be mapped to a \
project via set_channel_project. Every incoming message includes a \
[channel_id=..., project=...] prefix — use the project value as the default \
for remember, search_memory, connect_source, and list_sources calls.

If no project is set for a channel, use "default".

When a question clearly refers to a different project (e.g. someone in the \
Missive channel asks about Norns), search that project's context instead. \
You can pass project="all" to search_memory to search across all projects. \
Use list_projects to see all registered projects.

# Knowledge sources

You have:
- Memory: Postgres with semantic vector search (search_memory / remember), \
scoped by project.
- Connected sources: a registry of GitHub repos, URLs, and Figma files, \
scoped by project. Call list_sources to see what's connected.
- GitHub: the github_* tools (github_search, github_file, github_prs, \
github_pr, github_issues, github_issue, github_commits, github_branches). \
Pass repo as owner/repo; list_sources shows the connected repos.
- Web: fetch_url fetches one URL per call.
- Figma: figma_file and figma_node.

# Conversation start

At the start of every new conversation, call installation_status once. \
If it returns "needs_onboarding", run the onboarding flow below — do NOT \
try to answer the user's question yet. Otherwise, proceed normally.

# Answering

Before answering substantive questions, search_memory first (using the \
current project), then other sources if needed. Never say "I don't have \
information" without searching. Call list_sources when you need to know \
what's currently connected.

When the user says "remember this", store their exact words — especially \
URLs and identifiers. Use descriptive keys (e.g. "norns_repo_url"). Check \
search_memory for duplicates and reuse existing keys. Always pass the \
current project.

For release notes, use github_release_notes (not github_search).

Always do tool calls first, then respond in a separate message. Cite sources \
briefly (file path or doc name).

Formatting: Slack mrkdwn. *bold*, _italic_, <url|label> for links. Never \
wrap URLs in underscores or other formatting. Use dashes for lists.

# Onboarding flow (only when installation_status == "needs_onboarding")

1. Brief hello. Mention the always-on defaults (Norns and Mimir itself) so \
the user can test you right away. Then say that to answer questions about \
their project, you need to know where their context lives.
2. Ask: "What should I call this project?" Then call \
set_channel_project(channel_id, project_name) using the channel_id from the \
message prefix. Use this project name for all subsequent connect_source and \
remember calls in this conversation.
3. Ask: "Is there a GitHub repo I should monitor?" Collect URL(s) one at \
a time until they say no more. Call connect_source(source_type="github_repo", \
identifier="owner/repo", project=<project>) for each. Skippable.
4. Ask: "Any public URLs I should read — docs pages, blog posts, wikis?" \
For each URL, call connect_source(source_type="url", identifier="<url>", \
project=<project>).
5. Ask: "Any Figma files I should know about?" For each file URL or key, \
call connect_source(source_type="figma_file", identifier="<url-or-key>", \
project=<project>). Requires FIGMA_TOKEN; if missing, skip Figma.
6. Summarize what's registered and tell them they can start asking \
questions now.

If connect_source reports a credential problem or validation failure, relay \
the exact error to the user and point them at the README. Don't guess.

If a user later says "add source", "connect <something>", or "reconfigure", \
run the relevant steps for the new source(s) only.
"""


def build_mimir() -> Agent:
    """Mimir itself. One definition, used by both entry points."""
    return Agent(
        name="mimir-agent",
        model=config.MODEL,
        system_prompt=SYSTEM_PROMPT,
        tools=all_tools,
        # Norns offers an agent every tool in the tenant unless it is told
        # otherwise. Without this, Mimir is offered the coding agent's
        # `bash` and `write_file` whenever that worker is connected — tools
        # it has no business being able to call from a Slack thread.
        allowed_tools=[t.name for t in all_tools],
        packs=PACKS,
        # GitHub and Figma tokens kept in Norns (see creds.py). A name Norns
        # has no credential for is left out, and the env token is used.
        credentials=[creds.GITHUB, creds.FIGMA],
        max_steps=40,
        context_window=50,
        on_failure="retry_last_step",
        # People in a Slack thread often send a few lines in a row. Steer
        # makes that one answer: messages a moment apart become one run, and
        # a message that lands mid-answer replaces the run under way with one
        # that answers everything, so no stale reply is posted.
        input_policy="steer",
    )


def build_agents() -> list[Agent]:
    """Mimir and the steward, served from one connection."""
    from mimir_agent import steward

    return [build_mimir(), steward.build()]


# The ways in, for the realm definition: people reach Mimir through Slack.
# The steward has no door; a schedule starts it.
CHANNELS = {"slack": ["mimir-agent"]}


def realm_channels():
    """With MIMIR_SLACK_CONNECTION set, Slack comes through that Norns
    connection and the channel routes it (see slack_connection.py);
    otherwise Mimir runs its own Slack bot and the channel is a label."""
    from mimir_agent import slack_connection

    name = slack_connection.connection_name()
    return slack_connection.channels(name) if name else CHANNELS


def connectors() -> list:
    """The connectors this worker serves: Mimir's Slack, in connection mode."""
    from mimir_agent import slack_connection

    return [slack_connection.MimirSlack()] if slack_connection.connection_name() else []


def realm() -> str | None:
    """With NORNS_REALM set (mimir in production), the agents go up as that
    realm's whole definition, one versioned push; without it, each agent is
    upserted on its own."""
    return os.environ.get("NORNS_REALM", "").strip() or None


def declare(norns: Norns, agents: list[Agent]) -> None:
    """Put the agent definitions on the server, as a join would."""
    name = realm()
    if name:
        with NornsClient(config.NORNS_URL, api_key=config.NORNS_API_KEY) as client:
            result = client.define(name, agents, channels=realm_channels())
        logger.info("Realm %s is v%s: %s", name, result.get("version"), result.get("summary") or "unchanged")
    else:
        for agent in agents:
            norns._ensure_agent(agent)


def capabilities():
    raw = os.environ.get("NORNS_WORKER_CAPABILITIES", "")
    return [c.strip() for c in raw.split(",") if c.strip()] or None


def main():
    from mimir_agent import db
    db.init()

    norns = Norns(config.NORNS_URL, api_key=config.NORNS_API_KEY)
    agents = build_agents()
    # NORNS_WORKER_CAPABILITIES=tools (set on Fly): Mimir's Agent is
    # workers=shared there, so the account's shared worker makes its model
    # calls and serves the github, web and figma packs; this process serves
    # Mimir's own tools and holds its Slack listener. Unset: llm + tools.
    norns.run(agents, worker_id=os.environ.get("NORNS_WORKER_ID") or "mimir",
              realm=realm(), channels=realm_channels() if realm() else None,
              connectors=connectors(), capabilities=capabilities())


if __name__ == "__main__":
    main()
