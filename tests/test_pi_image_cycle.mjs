import assert from 'node:assert/strict';
import { alternatingViews } from '../examples/harbor-terminus/pi/image-cycle.mjs';

function reads(pattern) {
  return Array.from(pattern).flatMap((symbol, id) => [
    { role: 'assistant', content: [{ type: 'toolCall', name: 'read', id }] },
    { role: 'toolResult', toolName: 'read', toolCallId: id,
      details: { png_sha256: symbol.repeat(64) } }
  ]);
}

for (const sequence of ['ababab', 'ccbababa', 'cababab']) {
  assert.equal(alternatingViews(reads(sequence)), true, sequence);
}
for (const sequence of ['', 'ababa', 'aaaaaa', 'ababac', 'abababa', 'abababab', 'xyxyxy']) {
  assert.equal(alternatingViews(reads(sequence)), false, sequence);
}
for (const change of [
  { isError: true }, { toolName: 'bash' }, { toolCallId: 99 },
  { details: {}, content: [{ type: 'text', text: 'a'.repeat(64) }] },
]) {
  const messages = reads('ababab');
  Object.assign(messages[5], change);
  assert.equal(alternatingViews(messages), false);
}
const batch = reads('ababab');
batch[2].content.push({ type: 'toolCall', name: 'read', id: 99 });
assert.equal(alternatingViews(batch), false);
const interrupted = [...reads('aba'), { role: 'user' }, ...reads('bab')];
assert.equal(alternatingViews(interrupted), false);
