// Loaded by Node inside an empty network namespace. The model shell lives in
// a separate sandbox and cannot see this listener or its private Unix socket.
import http from "node:http";
const server = http.createServer(async (req, res) => {
  if (req.method !== "POST" || req.url !== "/v1/chat/completions") {
    res.writeHead(404).end();
    return;
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const body = Buffer.concat(chunks);
  const outgoing = http.request({
    socketPath: "/bridge.sock", path: req.url, method: "POST",
    headers: {"Content-Length": body.length},
  }, (upstream) => {
    // server.unref() leaves accepted keep-alive sockets alive. Let print
    // mode exit as soon as the streamed response and its cleanup finish.
    res.writeHead(upstream.statusCode, {
      "Connection": "close", "Content-Type": upstream.headers["content-type"],
    });
    upstream.pipe(res);
  });
  outgoing.on("error", () => res.writeHead(502).end());
  res.on("close", () => outgoing.destroy());
  outgoing.end(body);
});
await new Promise((resolve) => server.listen(18888, "127.0.0.1", resolve));
server.unref();
