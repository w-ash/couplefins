"""Couplefins' MCP servers.

The stdio server exposes the chat registry's read and write tools to an
MCP client (Claude Code, Claude Desktop, Cursor) acting as one named person.
It derives tool metadata from the registry and dispatches through
``execute_tool`` and ``execute_confirmed_action``, so it adds no tool logic of
its own and keeps the two-phase confirmation of writes. Agentic tools stay in
the chat's own loop.

It runs in its own process, so a confirmed write cannot broadcast on the web
app's in-memory event bus; the 5-second polling on together-session pages
picks the change up.

The remote endpoint (``remote.py``) serves the tracker tools to agents that
hold a service token.
"""
