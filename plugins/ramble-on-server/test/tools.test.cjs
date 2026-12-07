/**
 * test/tools.test.cjs
 *
 * Guards the tool list. The Claude plugin directory refuses a plugin whose
 * tool generates media with an AI model and hands it back as its own file
 * or link, so no registered tool may generate video, audio or images.
 */

'use strict';

const assert = require('node:assert');
const { ALL_TOOLS } = require('../mcp/tools/index.cjs');
const ai = require('../mcp/clients/ai-client.cjs');

let passed = 0;
const ok = (cond, label) => {
  assert.ok(cond, label);
  passed += 1;
  console.log(`ok - ${label}`);
};

const names = ALL_TOOLS.map((t) => t.name).sort();
ok(
  JSON.stringify(names) ===
    JSON.stringify([
      'ramble.generate_text',
      'ramble.get_voice_model',
      'ramble.kb_search',
      'ramble.kb_write',
      'ramble.to_atp',
      'ramble.to_platform_post',
      'ramble.transcribe_audio',
      'ramble.translate',
    ]),
  `registered tools are exactly the 8 text tools (got ${names.join(', ')})`,
);

const MEDIA = /(video|veo|image|imagen|dall-?e|speech|tts|audio_gen|generate_audio|music)/i;
for (const tool of ALL_TOOLS) {
  if (tool.name === 'ramble.transcribe_audio') continue; // audio in, text out
  ok(!MEDIA.test(`${tool.name} ${tool.title || ''}`), `${tool.name} is not a media-generation tool`);
}

ok(typeof ai.generateVideo === 'undefined', 'ai-client exports no generateVideo');
ok(
  JSON.stringify(Object.keys(ai).sort()) === JSON.stringify(['generateText', 'transcribeAudio']),
  'ai-client exports only generateText and transcribeAudio',
);

console.log(`\n${passed} passed`);
