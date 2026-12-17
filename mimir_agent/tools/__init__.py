from mimir_agent.tools.memory import remember, reset_memory, search_memory
from mimir_agent.tools.projects import list_projects, set_channel_project
from mimir_agent.tools.sources import (
    connect_source,
    disconnect_source,
    installation_status,
    list_sources,
)

# Mimir's own tools. GitHub, web and Figma come from the shared norns-tools
# packs (PACKS); Mimir names them on its Agent rather than serving them.
all_tools = [
    remember,
    search_memory,
    reset_memory,
    connect_source,
    disconnect_source,
    installation_status,
    list_sources,
    list_projects,
    set_channel_project,
]

# Served by the norns-tools worker: github_search, github_file, github_prs,
# github_issues, github_release_notes...; fetch_url; figma_file, figma_node.
PACKS = ["github", "web", "figma"]
