/**
 * mcp/request-context.cjs
 *
 * Per-request settings for the hosted (remote) server.
 *
 * Run locally (stdio, or HTTP on loopback), the server reads its keys and
 * settings from its own environment, which the MCP client sets from the
 * plugin's userConfig.
 *
 * Run hosted (RAMBLE_HOSTED=1), many users share one process and the only
 * credential accepted is a Notion sign-in (an OAuth Bearer token). The
 * server builds each request's settings from that token alone; it never
 * reads API keys from request headers and never uses the process
 * environment for them, so no user's AI provider keys ever reach it.
 */

'use strict';

const { AsyncLocalStorage } = require('node:async_hooks');

const store = new AsyncLocalStorage();

/** @returns {boolean} True when running as the shared hosted server. */
const isHosted = () => process.env.RAMBLE_HOSTED === '1';

/**
 * Runs `fn` with `ctx` as the settings for everything it awaits.
 *
 * @template T
 * @param {Record<string, string>} ctx
 * @param {() => Promise<T>} fn
 * @returns {Promise<T>}
 */
const runWithContext = (ctx, fn) => store.run(ctx, fn);

/**
 * Reads one setting: from the current request in hosted mode, otherwise
 * from the process environment.
 *
 * @param {string} name e.g. "GEMINI_API_KEY"
 * @returns {string} The value, or an empty string when unset.
 */
const readSetting = (name) => {
  if (isHosted()) {
    const ctx = store.getStore();
    return (ctx && ctx[name]) || '';
  }
  return process.env[name] || '';
};

module.exports = {
  isHosted,
  runWithContext,
  readSetting,
};
