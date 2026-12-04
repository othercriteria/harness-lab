// Use pi's native tool definitions and edit semantics with remote operations.
import http from "node:http";
import {
  createBashToolDefinition, createEditToolDefinition, createReadToolDefinition,
  createWriteToolDefinition,
} from "@earendil-works/pi-coding-agent";

function execute(command, timeout) {
  const body = JSON.stringify({command, timeout});
  return new Promise((resolve, reject) => {
    const request = http.request({
      socketPath: "/bridge.sock", path: "/tool", method: "POST",
      headers: {"Content-Length": Buffer.byteLength(body)},
    }, async (response) => {
      try {
        const chunks = [];
        for await (const chunk of response) chunks.push(chunk);
        const data = JSON.parse(Buffer.concat(chunks));
        if (response.statusCode !== 200 || data.stopped_by)
          throw new Error(data.error ?? data.stopped_by);
        resolve(data);
      } catch (error) { reject(error); }
    });
    request.on("error", reject);
    request.end(body);
  });
}

// Quoting is interpreted only by the unprivileged shell inside the task.
const quote = (s) => "'" + s.replaceAll("'", "'\\''") + "'";
async function checked(command) {
  const result = await execute(command);
  if (result.returncode !== 0) throw new Error(result.stderr || "File operation failed");
  return result.stdout;
}
export default function remoteTools(pi) {
  const cwd = process.cwd();
  const readFile = async (path) => Buffer.from(await checked("python3 -I -S -c " +
    quote("import base64, sys; print(base64.b64encode(open(sys.argv[1], 'rb').read(131073)).decode())") +
    " " + quote(path)), "base64");
  const writeFile = (path, text) => checked("python3 -I -S -c " +
    quote("import base64, sys; open(sys.argv[1], 'wb').write(base64.b64decode(sys.argv[2]))") +
    " " + quote(path) + " " + quote(Buffer.from(text).toString("base64")));
  pi.registerTool(createReadToolDefinition(cwd, {operations: {
    readFile, access: (path) => checked("test -r " + quote(path)), detectImageMimeType: async () => null,
  }}));
  pi.registerTool(createWriteToolDefinition(cwd, {operations: {
    writeFile, mkdir: (dir) => checked("mkdir -p -- " + quote(dir)),
  }}));
  pi.registerTool(createEditToolDefinition(cwd, {operations: {
    readFile, writeFile, access: (path) => checked("test -r " + quote(path) + " && test -w " + quote(path)),
  }}));
  pi.registerTool(createBashToolDefinition(cwd, {operations: {
    exec: async (command, dir, {onData, timeout}) => {
      const result = await execute("cd " + quote(dir) + " && " + command, timeout);
      onData(Buffer.from(result.stdout + result.stderr));
      return {exitCode: result.returncode};
    },
  }}));
}
