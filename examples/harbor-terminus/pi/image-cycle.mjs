// Restrict the comparison to the visible tail. Never parse image claims out of
// tool text, which a workspace file or a shell command could supply.
export function alternatingViews(messages) {
  const hashes = [];
  for (let i = messages.length - 1; i >= 1 && hashes.length < 7; i -= 2) {
    const result = messages[i], turn = messages[i - 1];
    if (result.role !== 'toolResult' || result.toolName !== 'read' || result.isError ||
        turn.role !== 'assistant' || !Array.isArray(turn.content)) break;
    const calls = turn.content.filter(part => part.type === 'toolCall');
    if (calls.length !== 1 || calls[0].name !== 'read' || calls[0].id !== result.toolCallId) break;
    const digest = result.details?.png_sha256;
    if (typeof digest !== 'string' || !/^[a-f0-9]{64}$/.test(digest)) break;
    if (hashes.length === 1 && hashes[0] === digest) break;
    if (hashes.length >= 2 && hashes[hashes.length - 2] !== digest) break;
    hashes.push(digest);
  }
  // Once on the third pair. A seventh matching read means we already passed it.
  return hashes.length === 6;
}

export const comparisonHint = 'The last six reads alternated between the same two images. Only the latest is attached. For comparison, put the relevant crops side by side in one PNG or measure the difference in code. Then act on the result.';
