# Changelog

## 2.1.0
- **Runs as a Codex plugin too.** Hook commands are plain strings
  (`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/prove_hook.py" <event>`): Codex
  reads only `command`, so the old `command` + `args` form ran a bare
  `python3`. The hooks recognize Codex and Gemini payloads by themselves, so
  each agent is captured under its own name without extra flags.
- **A stale session receipt no longer halts ATP.** If this folder's receipt
  names a root the running Prove doesn't have (a session that never ended
  cleanly, or an older ledger), `prove_log.py begin` says so, drops the
  receipt and mints a new root instead of failing with `404 parent root not
  found`.
- **Skill** no longer assumes Claude Code: pass your own `--agent`, and find
  the scripts through `$PLUGIN` when `CLAUDE_PLUGIN_ROOT` isn't set.
- **Codex CLI and Gemini CLI capture.** Prove parses Codex rollout files and
  Gemini CLI session files into steps, like Claude Code transcripts. Their
  hooks call `prove_hook.py <event> --agent codex|gemini`;
  `prove_local.py hooks codex|gemini` prints the settings to paste. Options
  come from `PROVE_<SETTING>` environment variables outside Claude Code.
- **`lock_capture` setting** (off by default): lock each new session so
  Prove refuses anything the agent posts to `/log` itself.
- **Session end captures the last records** written after the final Stop.
- Stop hooks never exit 2 in strict mode (exit 2 tells the agent to keep
  going); warnings are printed as one JSON object.
- Synced from QH-Agentic-OS/prove#17.

## 2.0.0
- **Plugin, not just a skill.** Bundles the Prove provenance service, the ATP
  Mission Control dashboard and capture hooks alongside the skill.
- **Harness step capture.** Hooks for SessionStart, UserPromptSubmit,
  PostToolUse, Stop and SubagentStop forward the session transcript to
  `POST /ingest/trajectory`; Prove records each step as a hash-chained child.
- **Three modes.** `standalone` (default, local service started by the hooks),
  `offline` (loopback only, nothing leaves the machine) and `hosted` (your own
  deployment over https with a token), set in the plugin settings.
- **Network-free dashboard.** React 18.3.1 vendored; no CDN. Adds
  `ui/prove-offline.html`, a single file that opens from disk.
- **Skill updated** to the current contract: one root per session (minted by
  the hooks), ATP prompt and response as markers under it, `prove_log.py`
  helper, `self_reported` entries. Without a captured session the helper binds
  and mints its own root.
- **Local service is same-origin only.** No CORS grant; requests from another
  origin, a `null` origin or a non-loopback Host are refused, so a web page
  cannot read or change the local ledger.
- **Strict mode** refuses a prompt when Prove is unreachable, rejects the
  token, the endpoint setting is invalid, or capture fails.
- **Fixes made in Prove first** (QH-Agentic-OS/prove#12) and synced here:
  `/verify` catches deleted final steps; a transcript record over 1 MiB is
  recorded as its digest instead of stalling capture; loopback traffic skips
  environment proxies.
- Adds `PRIVACY.md`, plugin tests, and `server/SOURCE.md` sync notes.

## 1.0.0
- Initial ATP provenance-logging skill packaged as a plugin.

## 1.1.0

- **ATP Integration:** Added ATP provenance-logging skill to ATP provenance-logging plugin, creating a functional bridge between ATP and provenance logging for standardized communication.
- **Cloud Code Compatibility:** Enhanced compatibility with Claude Code IDE (added `CLAUDE.md` and `GEMINI.md`), ensuring proper plugin loading and user-facing documentation in the IDE.
- **Plugin Metadata:** Refined `plugin.json` and `README.md` for clarity, versioning, and marketplace presentation.

### Changes
- Modified `plugin.json` to include new dependencies and metadata.
- Updated `README.md` with compatibility information and project overview.
- Created `CHANGELOG.md` for version tracking.`