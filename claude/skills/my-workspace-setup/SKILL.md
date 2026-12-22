---
name: my-workspace-setup
description: Set up or audit a Claude account or workspace so the workflow works and startup context stays small. Use on a new machine or account, when a tool or connector seems missing, or when asked what to trim.
---

# Workspace setup

A desktop session starts at roughly 88k tokens, mostly the app's own prompt. What Casper
controls: each connector costs its tool names (roughly 15 tokens each) plus its
instructions; each account skill costs its description line every session; CLAUDE.md
files and the memory index load in full.

## Needed and Off

Which connectors, MCP servers, account skills and plugins a workspace needs (Needed) or should
drop (Off) is listed per workspace in a private place, not in dotfiles. If you don't know where
it is, ask Casper for it. A Needed entry names the server and, for a Claude Code MCP server,
its URL. On an account where a Needed server is missing and not wanted, skip it; do not ask to
add it.

For every workspace:

- **Dotfiles** installed with `install.sh` (settings.json, CLAUDE.md, skills, agents, mods).
- The built-in browser of the desktop app needs no setup.
- Plugins superpowers, mattpocock-skills, chrome-devtools-mcp: off via `settings.json`.
- `my-scout` has `omitClaudeMd: true` (no CLAUDE.md in its context); its prompt carries the gate command.
- `CLAUDE_CODE_DISABLE_CLAUDE_API_SKILL=1` in `settings.json` env drops the bundled claude-api skill.

## Steps

`ENABLE_TOOL_SEARCH` is set to `true` in `settings.json`, so MCP tools stay deferred. The agent
guard (`claude/scripts/agent-guard.py`) blocks the built-in agent types `general-purpose`,
`claude`, `Explore` and `Plan`; use `my-scout`, `my-implementer` or `my-reviewer`.

1. Check the `~/.claude` links (settings.json, CLAUDE.md, skills) point into dotfiles.
   If not, run `install.sh`.
2. In the desktop app, call `mcp__ccd_connectors__session_connectors_status` (ToolSearch
   if deferred). Turn off the claude.ai connectors from Off with
   `mcp__ccd_connectors__set_session_connector_enabled`. Outside the desktop app, tell
   Casper to do it in claude.ai connector settings.
3. Check `~/.claude.json` `mcpServers` (global and per project) has the Claude Code MCP
   servers in Needed. If one is missing, tell Casper and give the `claude mcp add` command
   with its URL from the list. Never print other contents of that file; it can hold secrets.
4. Give Casper the manual list: the claude.ai account skills in Off. Only he can switch these
   off, in claude.ai settings, under skills.
5. Optional: run `python3 -I claude/scripts/tool-usage.py` (`--days N`). claude.ai
   connectors appear under a per-account UUID server name, not by their name. Map each UUID
   to a name with the connector status tool; never hardcode one. A connector unused for
   30 days moves to Off; one called often moves to Needed. Update the lists where they
   live, not in dotfiles.
