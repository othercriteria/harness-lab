// For disposable print-mode sessions only. A subsequent interactive prompt
// may need the summary. Never cancel pre-prompt compaction or overflow retry.
export default function oneShot(pi) {
  let answer;
  pi.on("agent_end", ({ messages }) => {
    const last = messages.at(-1);
    answer = last?.role === "assistant" && last.stopReason === "stop" &&
      last.content.some(part => part.type === "text" && part.text.trim()) &&
      !last.content.some(part => part.type === "toolCall") ? last : undefined;
  });
  pi.on("session_before_compact", (event, ctx) => {
    const last = event.branchEntries.at(-1);
    if (answer && event.reason === "threshold" && event.willRetry === false &&
        !ctx.hasPendingMessages() && last?.type === "message" && last.message === answer) {
      return { cancel: true };
    }
  });
}
