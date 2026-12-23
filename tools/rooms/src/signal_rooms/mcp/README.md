# mcp

The `rooms` MCP server (`rooms mcp`) for the user's own agents: main, managers and ordinary
Claude sessions. Room agents and request agents never get it.

Tools: `room_list`, `room_read`, `intent_start`, `intent_end`, `share_file`, `ask_member_agent`,
`wip_peers`. They call the daemon with the CLI token only, and none approves or changes
membership or a setting. Every result and refusal is framed as `untrusted_room_content`.

API: `build_server(client=None)`, `run_stdio_server()`, `SERVER_NAME`. Depends on `daemon`,
`store`, `code.git`, `code.bundle.repo`, `signal_untrusted` and the `mcp` SDK.
