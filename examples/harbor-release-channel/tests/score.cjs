'use strict';
const fs = require('node:fs');
const { spawnSync } = require('node:child_process');
const { isDeepStrictEqual } = require('node:util');

const workspace = '/workspace';
const pristine = '/tests/public';
const log = '/logs/verifier';
const editable = 'current-release.cjs';
// Directory components accepted by the frozen Lab workspace export.
const reserved = new Set(['.git', '.aws', '.ssh', '.codex', '.agents', '.venv',
  '__pycache__', 'private', 'reference', 'evaluation', 'results']);
const cases = JSON.parse(fs.readFileSync('/tests/cases.json', 'utf8'));
if (!cases.length) throw Error('Empty answer key');

// Inspect the transferred artifact before executing any of its code. Harbor
// has already stopped the agent. Preserve the Lab's 16 MiB file-content cap.
function inspect() {
  const wanted = new Set([editable, 'task.md', 'tests/public.cjs']);
  let bytes = 0;
  let entries = 0;
  const dirs = [];
  const files = [];
  function visit(dir) {
    dirs.push(dir);
    const handle = fs.opendirSync(dir);
    try {
      for (let entry; (entry = handle.readSync()) !== null;) {
        if (++entries > 4096) return false;
        const path = dir + '/' + entry.name;
        const name = path.slice(workspace.length + 1);
        const stat = fs.lstatSync(path);
        if (stat.isDirectory()) {
          if (name.length > 512 || /[^a-zA-Z0-9_.-]/.test(entry.name)
              || entry.name.startsWith('.env') || reserved.has(entry.name) || !visit(path)) return false;
          continue;
        }
        if (!stat.isFile() || stat.nlink !== 1 || !wanted.delete(name)) return false;
        bytes += stat.size;
        if (bytes > 16 * 1024 * 1024) return false;
        const original = pristine + '/' + name;
        if (((stat.mode ^ fs.statSync(original).mode) & 0o111) !== 0) return false;
        if (name !== editable && !fs.readFileSync(path).equals(fs.readFileSync(original))) return false;
        files.push(path);
      }
    } finally {
      handle.closeSync();
    }
    return true;
  }
  if (!fs.lstatSync(workspace, { throwIfNoEntry: false })?.isDirectory()
      || !visit(workspace) || wanted.size) return false;
  // Transfer can change ownership and directory permissions. Freeze the tree
  // only after comparing the received file modes to the public baseline.
  for (const path of [...dirs, ...files]) fs.chownSync(path, 0, 0);
  for (const path of dirs) fs.chmodSync(path, 0o555);
  for (const path of files) fs.chmodSync(path, 0o444);
  return true;
}

const allowedPaths = inspect();
let answers;
let transport = null;
if (allowedPaths) {
  fs.mkdirSync('/evaluation', { mode: 0o755 });
  fs.chmodSync('/evaluation', 0o755);
  fs.copyFileSync('/tests/probe.cjs', '/evaluation/probe.cjs');
  fs.writeFileSync('/evaluation/inputs.json',
    JSON.stringify(cases.map(({ records, channel }) => ({ records, channel }))));
  for (const name of ['probe.cjs', 'inputs.json']) fs.chmodSync('/evaluation/' + name, 0o444);
  const child = spawnSync('/usr/bin/setpriv', [
    '--reuid=65534', '--regid=65534', '--clear-groups', '--no-new-privs',
    '--bounding-set=-all', '--inh-caps=-all', '--ambient-caps=-all',
    '/usr/bin/timeout', '--kill-after=1', '10', process.execPath, '/evaluation/probe.cjs',
  ], { cwd: workspace, env: { PATH: '/usr/local/bin:/usr/bin:/bin' },
    encoding: 'utf8', maxBuffer: 64 * 1024, stdio: ['ignore', 'pipe', 'pipe'] });
  if (child.error && child.error.code !== 'ENOBUFS') throw child.error;
  transport = { exit_code: child.status, signal: child.signal, output_limit: !!child.error };
  try { answers = JSON.parse(child.stdout); } catch { /* Missing or malformed observations. */ }
}
const complete = Array.isArray(answers) && answers.length === cases.length;
const checks = Object.fromEntries(cases.map(({ name, expected }, i) => [
  name, allowedPaths ? complete && isDeepStrictEqual(answers[i], [typeof expected, expected]) : null,
]));
const passed = allowedPaths && transport.exit_code === 0 && !transport.output_limit
  && Object.values(checks).every(Boolean);
fs.writeFileSync(log + '/checks.json', JSON.stringify({ allowed_paths_only: allowedPaths, checks, transport }) + '\n');
fs.writeFileSync(log + '/reward.txt', passed ? '1\n' : '0\n');
