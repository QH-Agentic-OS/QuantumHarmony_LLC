'use strict';
// Hosted mode never accepts API keys from request headers. Without the
// Notion sign-in settings it serves no tools at all. Run: npm run test:hosted
const path = require('node:path');

Object.assign(process.env, { RAMBLE_HOSTED: '1', PORT: '8798' });
for (const k of ['RAMBLE_PUBLIC_URL', 'NOTION_OAUTH_CLIENT_ID', 'NOTION_OAUTH_CLIENT_SECRET', 'RAMBLE_TOKEN_KEY']) delete process.env[k];

const { startMcpServer } = require(path.join(__dirname, '..', 'mcp/server.cjs'));
const { readSetting } = require(path.join(__dirname, '..', 'mcp/request-context.cjs'));
const B = 'http://127.0.0.1:8798';
const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) process.exitCode = 1; };
const mcp = (headers) => fetch(`${B}/mcp`, { method: 'POST', headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', ...headers }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }) });

(async () => {
  await startMcpServer();
  let r = await mcp({ 'x-gemini-api-key': 'AIzaFAKE', 'x-notion-api-key': 'ntn_FAKE', 'x-ai-provider': 'gemini' });
  const body = await r.text();
  ok(r.status === 503 && !/ramble\./.test(body), 'no sign-in settings: key headers get 503 and no tools');
  r = await mcp({});
  ok(r.status === 503, 'no sign-in settings: plain request gets 503');
  process.env.GEMINI_API_KEY = 'AIzaFROM_ENV';
  ok(readSetting('GEMINI_API_KEY') === '', 'hosted mode ignores keys in its own environment');
  r = await fetch(`${B}/health`);
  ok(r.status === 200, '/health still answers');
  process.exit();
})().catch((e) => { console.error(e); process.exit(1); });
