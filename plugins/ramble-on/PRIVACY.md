# Ramble On privacy policy

Last updated: December 7, 2026. Published by Quantum Harmony LLC.

This policy covers the Ramble On plugin and the hosted Ramble On MCP server at `ramble-on-mcp.onrender.com`.

## What the plugin does on its own

The Ramble On skill is instructions that Claude follows inside your conversation. It runs no code on your computer and sends nothing anywhere by itself.

## What the hosted server receives

The plugin holds no API keys and sends none, and the hosted server accepts none. When Claude calls one of the `ramble.*` tools, it sends the hosted server:

- the tool's input, such as a Notion search query, a page ID, or text you ask it to write;
- an access token that Claude holds for you after you sign in with Notion. Inside it, sealed so that only the Ramble On server can read it, is the Notion access that you granted on Notion's own consent screen, limited to the pages you chose there.

## How it is used

The server uses your input and your Notion sign-in only to make the requests that the tool needs, and only to Notion (`api.notion.com`)[^1]: search queries, page IDs, and text you ask it to write. Notion handles that data under its own terms and privacy policy, with your own account.

If you run the server yourself with the `ramble-on-server` plugin, it runs on your computer and sends your own keys only to their own services (Notion, Google Gemini[^2][^3], Anthropic[^4], OpenAI[^5]). Nothing from that setup reaches the hosted server.

## What is stored

Nothing. The server is stateless: it keeps no database, files, or copies of your input, its output, or your Notion sign-in. When you sign in with Notion, your Notion access token and refresh token are encrypted (AES-256-GCM) into the tokens that Claude keeps for you, and the server only holds them in memory while it serves a request. Disconnecting Ramble On in Claude, or removing Ramble On's access in Notion's settings, ends that access. It never writes your input or output to its logs; when a request fails, it logs only the error message returned by the failing service. The only lasting record is anything you ask `kb_write` to write into your own Notion workspace.

The server runs on Render.[^6] Render's platform keeps standard request logs, such as time, path, status code, and IP address, under Render's own privacy policy. There is no analytics or telemetry, and nothing is sold or shared with anyone else.

## Children

Ramble On is not intended for people under 18.

## Changes and contact

Changes to this policy are made in this file and recorded in the repository's history. Questions can be raised as an issue on the [QuantumHarmony_LLC repository](https://github.com/QH-Agentic-OS/QuantumHarmony_LLC).

[^1]: Notion privacy policy: https://www.notion.com/trust/privacy-policy
[^2]: Google privacy policy: https://policies.google.com/privacy
[^3]: Gemini API additional terms of service: https://ai.google.dev/gemini-api/terms
[^4]: Anthropic privacy policy: https://www.anthropic.com/legal/privacy
[^5]: OpenAI privacy policy: https://openai.com/policies/row-privacy-policy/
[^6]: Render privacy policy: https://render.com/privacy
