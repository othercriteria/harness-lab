// Use pi's native tool definitions and edit semantics with remote operations.
import http from "node:http";
import { alternatingViews, comparisonHint } from "./image-cycle.mjs";
import {
  createBashToolDefinition, createEditToolDefinition, createReadToolDefinition,
  createWriteToolDefinition,
} from "@earendil-works/pi-coding-agent";

function execute(command, timeout) {
  return send({command, timeout});
}

function send(payload, bash = false) {
  const body = JSON.stringify(payload);
  return new Promise((resolve, reject) => {
    const request = http.request({
      socketPath: "/bridge.sock", path: "/tool", method: "POST",
      headers: {"Content-Length": Buffer.byteLength(body)},
    }, async (response) => {
      try {
        const chunks = [];
        for await (const chunk of response) chunks.push(chunk);
        const data = JSON.parse(Buffer.concat(chunks));
        if (response.statusCode !== 200 || (!bash && data.stopped_by) || data.error)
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
  const vision = process.env.LAB_PI_VISION === "1";
  const readFile = async (path) => {
    const bytes = Buffer.from(await checked("python3 -I -S -c " +
      quote("import base64, sys; print(base64.b64encode(open(sys.argv[1], 'rb').read(131073)).decode())") +
      " " + quote(path)), "base64");
    // Raw binary decoded as text can consume a full context in one read.
    if (bytes.includes(0)) {
      throw new Error(vision
        ? "Binary file. For an image, convert it to a workspace PNG with bash and read the PNG."
        : "Binary file. Use bash to inspect it or extract text.");
    }
    return bytes;
  };
  const writeFile = (path, text) => checked("python3 -I -S -c " +
    quote("import base64, sys; open(sys.argv[1], 'wb').write(base64.b64decode(sys.argv[2]))") +
    " " + quote(path) + " " + quote(Buffer.from(text).toString("base64")));
  const read = createReadToolDefinition(cwd, {operations: {
    readFile, access: (path) => checked("test -r " + quote(path)), detectImageMimeType: async () => null,
  }});
  // The native description advertises attachments even with MIME detection off.
  const capability = vision
    ? "Read text or view a workspace .png file, including one you create. Read only one PNG per turn. PNG limits are 16 MiB and 8 megapixels. The latest successful view is attached at up to 768 x 768 while in context."
    : "Read a text file. This remote adapter cannot attach images.";
  let latest;
  pi.registerTool({
    ...read,
    description: capability + " Text output is limited to 2000 lines or 50 KiB. Use offset and limit for line ranges. For large files use bash to extract a bounded section.",
    async execute(id, args, ...rest) {
      if (!vision || !/\.png$/i.test(args.path)) return read.execute(id, args, ...rest);
      const result = await send({image_path: args.path, call_id: id});
      const text = JSON.stringify(result.visible);
      latest = {id, text, data: result.data};
      return {content: [{type: "text", text}], details: result.visible.image};
    },
  });
  // Keep sessions and ATIF text-only. Inject pixels via pi's native image block
  // only for the surviving tool result, never by interpreting a printed marker.
  if (vision) pi.on("context", ({messages}) => {
    if (!latest) return;
    const match = messages.findLast(m => m.role === "toolResult" && m.toolName === "read"
      && m.toolCallId === latest.id && m.content[0]?.text === latest.text);
    if (match) {
      if (process.env.LAB_PI_IMAGE_HINT === "1" && match === messages.at(-1) && alternatingViews(messages)) {
        match.content.push({type: "text", text: comparisonHint});
      }
      match.content.push({type: "image", mimeType: "image/png", data: latest.data});
    }
    return {messages};
  });
  pi.registerTool(createWriteToolDefinition(cwd, {operations: {
    writeFile, mkdir: (dir) => checked("mkdir -p -- " + quote(dir)),
  }}));
  pi.registerTool(createEditToolDefinition(cwd, {operations: {
    readFile, writeFile, access: (path) => checked("test -r " + quote(path) + " && test -w " + quote(path)),
  }}));
  const cap = Number(process.env.LAB_PI_TOOL_SECONDS);
  if (!Number.isFinite(cap) || cap <= 0) throw new Error("Invalid shell time limit");
  const preview = process.env.LAB_PI_BASH_PREVIEW === "1";
  const makeBash = receipt => createBashToolDefinition(cwd, {
    exposeSessionEnvironment: false,
    operations: {
      exec: async (command, dir, {onData, timeout}) => {
        if (timeout !== undefined && (!Number.isFinite(timeout) || timeout <= 0))
          throw new Error("Use a positive timeout in seconds.");
        const result = await send({command: "cd " + quote(dir) + " && " + command, timeout, preview}, true);
        const count = result.quiescence?.reaped_descendants;
        if (result.quiescence?.verified === true && Number.isSafeInteger(count) && count > 0)
          receipt.reaped = count;
        if (result.stopped_by) {
          const elapsed = result.wall_seconds.toFixed(2);
          const limit = result.effective_seconds;
          const partial = result.stdout + result.stderr;
          const tail = partial.includes("\0") ? "[binary output omitted]" : partial.slice(-2048);
          throw new Error(`${result.stopped_by} after ${elapsed} s (effective timeout ${limit} s). Command stopped and descendants cleaned up.` +
            (tail ? "\nPartial output (tail):\n" + tail : ""));
        }
        if (result.preview !== undefined) receipt.path = result.capture_path;
        onData(Buffer.from(result.preview ?? (result.stdout + result.stderr)));
        return {exitCode: result.returncode};
      },
    },
  });
  // pi's local temporary output files and session environment are outside the task.
  const budget = `Positive seconds. Default and maximum ${cap} s, shortened by the remaining trial time.`;
  const bash = makeBash({});
  const properties = bash.parameters.properties;
  const output = preview
    ? "At most 8 KiB or 2000 lines. Large results show the start and end. Use grep, sed or cut on the reported task file for omitted text without rerunning the command."
    : "Returns the last 2000 lines or 50 KiB of combined output at most. Redirect large output to a workspace file.";
  pi.registerTool({
    ...bash,
    description: `Run Bash in the task. Each call starts a fresh shell. Files persist, but background processes cannot continue after the call. ${output} Timeout: ${budget}`,
    async execute(...args) {
      // Each call gets independent metadata even when pi batches tools.
      const receipt = {};
      const result = await makeBash(receipt).execute(...args);
      const {path, reaped} = receipt;
      if (reaped) {
        // Keep supervisor feedback outside the output capture and pi's own exit status.
        result.content.push({type: "text", text: `[Lab reaped ${reaped} descendant process${reaped === 1 ? "" : "es"}. No background job from this call is running.]`});
        result.details = {...result.details, reaped_descendants: reaped};
      }
      if (path !== undefined) {
        const saved = path ? {full_output_path: path} : {full_output_error: "Task capture unavailable"};
        Object.assign(result.structuredContent, {truncated: true}, saved);
        result.details = {...result.details, bash_preview: saved};
      }
      return result;
    },
    parameters: {...bash.parameters, properties: {
      ...properties, timeout: {...properties.timeout, description: budget},
    }},
  });
}
